"""Weather-Entität, die lokale Messwerte mit externer Vorhersage verbindet."""

from __future__ import annotations

from typing import Any

from homeassistant.components.weather import (
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfLength,
    UnitOfPrecipitationDepth,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .airquality import calculate
from .condition import ConditionInput, determine_condition
from .const import (
    AIR_QUALITY_KEYS,
    CONF_APPARENT_TEMPERATURE,
    CONF_AQI_SCALE,
    CONF_CLOUD_COVERAGE,
    CONF_CONDITION_MODE,
    CONF_CONDITION_SENSOR,
    CONF_DEW_POINT,
    CONF_FORECAST_SOURCE,
    CONF_HUMIDITY,
    CONF_ILLUMINANCE,
    CONF_LIGHTNING,
    CONF_NAME,
    CONF_O3,
    CONF_PRECIPITATION,
    CONF_PRESSURE,
    CONF_RAIN_BINARY,
    CONF_RAIN_RATE,
    CONF_TEMPERATURE,
    CONF_UV_INDEX,
    CONF_VISIBILITY,
    CONF_WIND_BEARING,
    CONF_WIND_GUST,
    CONF_WIND_SPEED,
    DEFAULT_AQI_SCALE,
    DEFAULT_NAME,
    DOMAIN,
    MODE_LOCAL,
    MODE_SENSOR,
    MODE_SOURCE,
    SENSOR_KEYS,
)
from .coordinator import HybridWeatherCoordinator
from .helpers import (
    read_bool,
    read_distance,
    read_float,
    read_illuminance,
    read_precipitation,
    read_pressure,
    read_rate,
    read_speed,
    read_temperature,
    sun_elevation,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Weather-Entität für einen Konfigurationseintrag anlegen."""
    coordinator: HybridWeatherCoordinator = entry.runtime_data
    async_add_entities([HybridWeather(coordinator, entry)])


class HybridWeather(CoordinatorEntity[HybridWeatherCoordinator], WeatherEntity):
    """Wetter-Entität aus lokalen Sensoren und externer Vorhersage."""

    _attr_has_entity_name = False
    _attr_should_poll = False
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_native_precipitation_unit = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_native_visibility_unit = UnitOfLength.KILOMETERS

    def __init__(self, coordinator: HybridWeatherCoordinator, entry: ConfigEntry) -> None:
        """Entität aufsetzen."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_name = self._cfg.get(CONF_NAME, DEFAULT_NAME)
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=self._attr_name,
            manufacturer="Hybrid Weather",
            entry_type=None,
        )
        self._attr_supported_features = self._features()

    # -- Konfiguration ------------------------------------------------------

    @property
    def _cfg(self) -> dict[str, Any]:
        """Zusammengeführte Konfiguration."""
        return {**self._entry.data, **self._entry.options}

    def _sensor(self, key: str) -> str | None:
        """Entity-ID eines konfigurierten Sensors."""
        return self._cfg.get(key) or None

    def _features(self) -> WeatherEntityFeature:
        """Unterstützte Vorhersagetypen bestimmen."""
        supported = getattr(self.coordinator.data, "supported", set()) or set()
        if not supported and self.coordinator.source_entity:
            supported = {"daily", "hourly"}

        features = WeatherEntityFeature(0)
        if "daily" in supported:
            features |= WeatherEntityFeature.FORECAST_DAILY
        if "hourly" in supported:
            features |= WeatherEntityFeature.FORECAST_HOURLY
        if "twice_daily" in supported:
            features |= WeatherEntityFeature.FORECAST_TWICE_DAILY
        return features

    @property
    def attribution(self) -> str:
        """Quellenangabe aus lokaler Station und Vorhersagequelle."""
        parts = ["Lokale Wetterstation"]
        source = self._cfg.get(CONF_FORECAST_SOURCE)
        if source:
            state = self.hass.states.get(source)
            extra = state.attributes.get("attribution") if state else None
            parts.append(str(extra) if extra else str(source))
        return " + ".join(parts)

    # -- Lebenszyklus -------------------------------------------------------

    async def async_added_to_hass(self) -> None:
        """Auf Änderungen der lokalen Sensoren reagieren."""
        await super().async_added_to_hass()

        tracked = [
            entity_id
            for entity_id in (self._sensor(key) for key in SENSOR_KEYS)
            if entity_id
        ]
        tracked.append("sun.sun")
        if condition_sensor := self._sensor(CONF_CONDITION_SENSOR):
            tracked.append(condition_sensor)

        self.async_on_remove(
            async_track_state_change_event(self.hass, tracked, self._handle_sensor_change)
        )

    @callback
    def _handle_sensor_change(self, _event: Any) -> None:
        """Zustand neu schreiben, wenn ein lokaler Sensor sich ändert."""
        self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Nach einem Vorhersage-Update auch die Features neu bewerten."""
        self._attr_supported_features = self._features()
        super()._handle_coordinator_update()

    # -- Aktuelle Werte -----------------------------------------------------

    @property
    def native_temperature(self) -> float | None:
        """Aktuelle Temperatur."""
        return read_temperature(self.hass, self._sensor(CONF_TEMPERATURE))

    @property
    def native_apparent_temperature(self) -> float | None:
        """Gefühlte Temperatur."""
        return read_temperature(self.hass, self._sensor(CONF_APPARENT_TEMPERATURE))

    @property
    def native_dew_point(self) -> float | None:
        """Taupunkt."""
        return read_temperature(self.hass, self._sensor(CONF_DEW_POINT))

    @property
    def humidity(self) -> float | None:
        """Relative Luftfeuchte."""
        return read_float(self.hass, self._sensor(CONF_HUMIDITY))

    @property
    def native_pressure(self) -> float | None:
        """Luftdruck."""
        return read_pressure(self.hass, self._sensor(CONF_PRESSURE))

    @property
    def native_wind_speed(self) -> float | None:
        """Windgeschwindigkeit."""
        return read_speed(self.hass, self._sensor(CONF_WIND_SPEED))

    @property
    def native_wind_gust_speed(self) -> float | None:
        """Windböen."""
        return read_speed(self.hass, self._sensor(CONF_WIND_GUST))

    @property
    def wind_bearing(self) -> float | None:
        """Windrichtung in Grad."""
        return read_float(self.hass, self._sensor(CONF_WIND_BEARING))

    @property
    def native_visibility(self) -> float | None:
        """Sichtweite."""
        return read_distance(self.hass, self._sensor(CONF_VISIBILITY))

    @property
    def cloud_coverage(self) -> float | None:
        """Bewölkungsgrad in Prozent."""
        return read_float(self.hass, self._sensor(CONF_CLOUD_COVERAGE))

    @property
    def uv_index(self) -> float | None:
        """UV-Index."""
        return read_float(self.hass, self._sensor(CONF_UV_INDEX))

    @property
    def ozone(self) -> float | None:
        """Ozonkonzentration.

        Das einzige Luftqualitätsfeld, das die Weather-Plattform kennt. Alle
        weiteren Werte stehen als Attribute und als eigene Sensoren bereit.
        """
        return read_float(self.hass, self._sensor(CONF_O3))

    @property
    def condition(self) -> str | None:
        """Aktuelle Wetterlage."""
        mode = self._cfg.get(CONF_CONDITION_MODE, MODE_LOCAL)

        if mode == MODE_SENSOR:
            sensor = self._sensor(CONF_CONDITION_SENSOR)
            if sensor and (state := self.hass.states.get(sensor)) is not None:
                return state.state
            return None

        if mode == MODE_SOURCE:
            source = self.coordinator.source_entity
            if source and (state := self.hass.states.get(source)) is not None:
                return state.state
            return None

        return determine_condition(self._condition_input())

    def _condition_input(self) -> ConditionInput:
        """Sensorwerte für die lokale Wetterlagen-Erkennung sammeln."""
        illuminance, is_radiation = read_illuminance(
            self.hass, self._sensor(CONF_ILLUMINANCE)
        )

        return ConditionInput(
            temperature=self.native_temperature,
            humidity=self.humidity,
            dew_point=self.native_dew_point,
            rain_rate=read_rate(self.hass, self._sensor(CONF_RAIN_RATE)),
            rain_active=read_bool(self.hass, self._sensor(CONF_RAIN_BINARY)),
            wind_gust=self.native_wind_gust_speed,
            illuminance=None if is_radiation else illuminance,
            solar_radiation=illuminance if is_radiation else None,
            cloud_coverage=self.cloud_coverage,
            lightning=read_float(self.hass, self._sensor(CONF_LIGHTNING)),
            sun_elevation=sun_elevation(self.hass),
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Zusatzinformationen zur Nachvollziehbarkeit."""
        attributes: dict[str, Any] = {}

        precipitation = read_precipitation(self.hass, self._sensor(CONF_PRECIPITATION))
        if precipitation is not None:
            attributes["precipitation_today"] = precipitation

        rate = read_rate(self.hass, self._sensor(CONF_RAIN_RATE))
        if rate is not None:
            attributes["rain_rate"] = rate

        bias = getattr(self.coordinator.data, "bias", None)
        if bias is not None:
            attributes["temperature_bias"] = round(bias, 2)

        if source := self.coordinator.source_entity:
            attributes["forecast_source"] = source

        attributes.update(self._air_quality_attributes())

        return attributes

    def _air_quality_attributes(self) -> dict[str, Any]:
        """Luftqualitätswerte und daraus abgeleiteten Index sammeln."""
        attributes: dict[str, Any] = {}

        values: dict[str, float | None] = {}
        for key in AIR_QUALITY_KEYS:
            value = read_float(self.hass, self._sensor(key))
            if value is not None:
                attributes[key] = value
                values[key] = value

        if not values:
            return attributes

        result = calculate(values, self._cfg.get(CONF_AQI_SCALE, DEFAULT_AQI_SCALE))
        if result.index is not None:
            attributes["air_quality_index"] = result.index
            attributes["air_quality_level"] = result.level
            attributes["dominant_pollutant"] = result.dominant

        return attributes

    # -- Vorhersagen --------------------------------------------------------

    def _forecast(self, forecast_type: str) -> list[Forecast] | None:
        """Aufbereitete Vorhersage eines Typs zurückgeben."""
        data = self.coordinator.data
        if data is None:
            return None
        items = data.forecasts.get(forecast_type)
        if not items:
            return None
        return [Forecast(**item) for item in items]

    async def async_forecast_daily(self) -> list[Forecast] | None:
        """Tägliche Vorhersage."""
        return self._forecast("daily")

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Stündliche Vorhersage."""
        return self._forecast("hourly")

    async def async_forecast_twice_daily(self) -> list[Forecast] | None:
        """Zweimal tägliche Vorhersage."""
        return self._forecast("twice_daily")
