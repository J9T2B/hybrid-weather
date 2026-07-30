"""Abruf und Nachbearbeitung der externen Vorhersage."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

from homeassistant.components.weather import (
    DOMAIN as WEATHER_DOMAIN,
    SERVICE_GET_FORECASTS,
    WeatherEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BIAS_HOURS,
    CONF_BIAS_MAX,
    CONF_FORECAST_SOURCE,
    CONF_MIDCAST_HOURS,
    CONF_MIDCAST_SENSOR,
    CONF_NOWCAST_HOURS,
    CONF_NOWCAST_SENSOR,
    CONF_TEMP_BIAS,
    CONF_TEMPERATURE,
    CONF_UPDATE_INTERVAL,
    DEFAULT_BIAS_HOURS,
    DEFAULT_BIAS_MAX,
    DEFAULT_MIDCAST_HOURS,
    DEFAULT_NOWCAST_HOURS,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
)
from .helpers import convert, read_temperature
from .nowcast import map_forecast_text

_LOGGER = logging.getLogger(__name__)

FORECAST_TYPES = ("hourly", "daily", "twice_daily")

_FEATURE_BY_TYPE = {
    "hourly": WeatherEntityFeature.FORECAST_HOURLY,
    "daily": WeatherEntityFeature.FORECAST_DAILY,
    "twice_daily": WeatherEntityFeature.FORECAST_TWICE_DAILY,
}


@dataclass(slots=True)
class ForecastData:
    """Aufbereitete Vorhersagen je Typ."""

    forecasts: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    supported: set[str] = field(default_factory=set)
    bias: float | None = None


class HybridWeatherCoordinator(DataUpdateCoordinator[ForecastData]):
    """Holt die Vorhersage der Quell-Entität und korrigiert sie lokal."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Coordinator aufsetzen."""
        self.entry = entry
        interval = entry.options.get(
            CONF_UPDATE_INTERVAL,
            entry.data.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL),
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=max(1, int(interval))),
        )

    @property
    def config(self) -> dict[str, Any]:
        """Zusammengeführte Konfiguration, Optionen haben Vorrang."""
        return {**self.entry.data, **self.entry.options}

    @property
    def source_entity(self) -> str | None:
        """Entity-ID der externen Vorhersagequelle."""
        return self.config.get(CONF_FORECAST_SOURCE) or None

    def _supported_types(self, source: str) -> set[str]:
        """Ermitteln, welche Vorhersagetypen die Quelle anbietet."""
        state = self.hass.states.get(source)
        if state is None:
            return set()
        try:
            features = int(state.attributes.get("supported_features") or 0)
        except (TypeError, ValueError):
            return set()
        return {name for name, flag in _FEATURE_BY_TYPE.items() if features & flag}

    async def _fetch(self, source: str, forecast_type: str) -> list[dict[str, Any]]:
        """Einen Vorhersagetyp von der Quelle abrufen."""
        try:
            response = await self.hass.services.async_call(
                WEATHER_DOMAIN,
                SERVICE_GET_FORECASTS,
                {"entity_id": source, "type": forecast_type},
                blocking=True,
                return_response=True,
            )
        except Exception as err:  # noqa: BLE001 - Quelle darf uns nicht lahmlegen
            _LOGGER.debug("Vorhersage %s von %s nicht abrufbar: %s", forecast_type, source, err)
            return []

        if not response:
            return []
        entry = response.get(source) or {}
        forecast = entry.get("forecast") or []
        return self._normalise(source, [dict(item) for item in forecast])

    def _normalise(self, source: str, forecast: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Werte aus den Anzeigeeinheiten der Quelle in Basiseinheiten bringen."""
        state = self.hass.states.get(source)
        if state is None:
            return forecast

        attrs = state.attributes
        units = {
            "temperature": attrs.get("temperature_unit"),
            "pressure": attrs.get("pressure_unit"),
            "speed": attrs.get("wind_speed_unit"),
            "precipitation": attrs.get("precipitation_unit"),
            "distance": attrs.get("visibility_unit"),
        }

        fields = (
            ("temperature", "temperature"),
            ("templow", "temperature"),
            ("apparent_temperature", "temperature"),
            ("dew_point", "temperature"),
            ("pressure", "pressure"),
            ("wind_speed", "speed"),
            ("wind_gust_speed", "speed"),
            ("precipitation", "precipitation"),
        )

        for item in forecast:
            for key, kind in fields:
                if key in item:
                    item[key] = convert(item[key], units.get(kind), kind)
        return forecast

    def _compute_bias(self, forecast: list[dict[str, Any]]) -> float | None:
        """Abweichung zwischen lokaler Messung und Modellwert der ersten Stunde."""
        cfg = self.config
        if not cfg.get(CONF_TEMP_BIAS, True):
            return None

        local = read_temperature(self.hass, cfg.get(CONF_TEMPERATURE))
        if local is None or not forecast:
            return None

        model = forecast[0].get("temperature")
        if model is None:
            return None

        try:
            bias = local - float(model)
        except (TypeError, ValueError):
            return None

        limit = float(cfg.get(CONF_BIAS_MAX, DEFAULT_BIAS_MAX))
        return max(-limit, min(limit, bias))

    def _hours_ahead(self, item: dict[str, Any], now: Any) -> float | None:
        """Abstand eines Vorhersageeintrags zur aktuellen Zeit in Stunden."""
        raw = item.get("datetime")
        if not raw:
            return None
        moment = dt_util.parse_datetime(raw) if isinstance(raw, str) else raw
        if moment is None:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=dt_util.UTC)
        return (moment - now).total_seconds() / 3600.0

    def _apply_corrections(
        self, forecast: list[dict[str, Any]], bias: float | None
    ) -> list[dict[str, Any]]:
        """Temperaturkorrektur und lokale Kurzfristprognose einarbeiten."""
        cfg = self.config
        now = dt_util.utcnow()

        bias_hours = float(cfg.get(CONF_BIAS_HOURS, DEFAULT_BIAS_HOURS))
        nowcast = map_forecast_text(
            self._sensor_state(cfg.get(CONF_NOWCAST_SENSOR))
        )
        nowcast_hours = float(cfg.get(CONF_NOWCAST_HOURS, DEFAULT_NOWCAST_HOURS))
        midcast = map_forecast_text(
            self._sensor_state(cfg.get(CONF_MIDCAST_SENSOR))
        )
        midcast_hours = float(cfg.get(CONF_MIDCAST_HOURS, DEFAULT_MIDCAST_HOURS))

        result: list[dict[str, Any]] = []
        for item in forecast:
            new = dict(item)
            ahead = self._hours_ahead(item, now)

            # Der erste Eintrag beginnt meist zur angebrochenen Stunde und liegt
            # damit knapp in der Vergangenheit. Er zählt trotzdem als "jetzt".
            if ahead is not None and -1.5 <= ahead < 0:
                ahead = 0.0

            if ahead is None or ahead < 0:
                result.append(new)
                continue

            if bias and ahead < bias_hours:
                temperature = new.get("temperature")
                if temperature is not None:
                    # Korrektur klingt über das Zeitfenster linear aus
                    weight = 1.0 - (ahead / bias_hours)
                    try:
                        new["temperature"] = round(float(temperature) + bias * weight, 1)
                    except (TypeError, ValueError):
                        pass

            if nowcast and ahead < nowcast_hours:
                new["condition"] = nowcast
            elif midcast and nowcast_hours <= ahead < midcast_hours:
                new["condition"] = midcast

            result.append(new)

        return result

    def _sensor_state(self, entity_id: str | None) -> str | None:
        """Rohzustand eines Prognosesensors lesen."""
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        return None if state is None else state.state

    async def _async_update_data(self) -> ForecastData:
        """Vorhersagen abrufen und aufbereiten."""
        source = self.source_entity
        if not source:
            return ForecastData()

        supported = self._supported_types(source)
        if not supported:
            # Quelle noch nicht geladen oder meldet keine Features: alle Typen
            # versuchen und auswerten, was zurückkommt.
            supported = set(FORECAST_TYPES)

        hourly = await self._fetch(source, "hourly") if "hourly" in supported else []
        bias = self._compute_bias(hourly)

        forecasts: dict[str, list[dict[str, Any]]] = {}
        available: set[str] = set()

        if hourly:
            forecasts["hourly"] = self._apply_corrections(hourly, bias)
            available.add("hourly")

        for forecast_type in ("daily", "twice_daily"):
            if forecast_type not in supported:
                continue
            data = await self._fetch(source, forecast_type)
            if data:
                forecasts[forecast_type] = data
                available.add(forecast_type)

        return ForecastData(forecasts=forecasts, supported=available, bias=bias)
