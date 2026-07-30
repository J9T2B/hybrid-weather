"""Einrichtung von Hybrid Weather über die Oberfläche."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    AQI_SCALES,
    CONDITION_MODES,
    CONF_APPARENT_TEMPERATURE,
    CONF_AQI_SCALE,
    CONF_BIAS_HOURS,
    CONF_BIAS_MAX,
    CONF_CLOUD_COVERAGE,
    CONF_CO,
    CONF_CO2,
    CONF_CONDITION_MODE,
    CONF_CONDITION_SENSOR,
    CONF_DEW_POINT,
    CONF_FORECAST_SOURCE,
    CONF_HUMIDITY,
    CONF_ILLUMINANCE,
    CONF_LIGHTNING,
    CONF_MIDCAST_HOURS,
    CONF_MIDCAST_SENSOR,
    CONF_NAME,
    CONF_NO2,
    CONF_NOWCAST_HOURS,
    CONF_NOWCAST_SENSOR,
    CONF_O3,
    CONF_PM1,
    CONF_PM10,
    CONF_PM25,
    CONF_PRECIPITATION,
    CONF_PRESSURE,
    CONF_RAIN_BINARY,
    CONF_RAIN_RATE,
    CONF_SO2,
    CONF_TEMP_BIAS,
    CONF_TEMPERATURE,
    CONF_UPDATE_INTERVAL,
    CONF_UV_INDEX,
    CONF_VISIBILITY,
    CONF_VOC,
    CONF_WIND_BEARING,
    CONF_WIND_GUST,
    CONF_WIND_SPEED,
    DEFAULT_AQI_SCALE,
    DEFAULT_BIAS_HOURS,
    DEFAULT_BIAS_MAX,
    DEFAULT_MIDCAST_HOURS,
    DEFAULT_NAME,
    DEFAULT_NOWCAST_HOURS,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
    MODE_LOCAL,
    MODE_SENSOR,
)

# Erkennungsregeln: Schlüssel -> (Domain, Geräteklassen, Namensbestandteile,
# ausgeschlossene Namensbestandteile)
_DETECTION: dict[str, tuple[str, tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = {
    CONF_TEMPERATURE: (
        "sensor",
        ("temperature",),
        ("temperature", "temperatur"),
        ("dew", "apparent", "chill", "heat", "humidex", "feels", "indoor", "innen"),
    ),
    CONF_HUMIDITY: ("sensor", ("humidity",), ("humidity", "feuchtigkeit"), ("indoor", "innen")),
    CONF_PRESSURE: (
        "sensor",
        ("atmospheric_pressure", "pressure"),
        ("pressure", "druck"),
        ("trend", "tendenz"),
    ),
    CONF_DEW_POINT: ("sensor", (), ("dew_point", "taupunkt"), ()),
    CONF_APPARENT_TEMPERATURE: ("sensor", (), ("apparent_temperature", "feels_like"), ()),
    CONF_WIND_SPEED: ("sensor", ("wind_speed",), ("wind_speed", "windgeschwindigkeit"), ("gust",)),
    CONF_WIND_GUST: ("sensor", (), ("gust", "boe", "böe"), ()),
    CONF_WIND_BEARING: ("sensor", (), ("wind_direction", "wind_bearing", "windrichtung"), ()),
    CONF_RAIN_RATE: (
        "sensor",
        ("precipitation_intensity",),
        ("rain_rate", "niederschlagsintensitat", "regenrate"),
        (),
    ),
    CONF_PRECIPITATION: (
        "sensor",
        ("precipitation",),
        ("precipitation", "niederschlagsmenge", "rain_daily"),
        ("rate", "intensit"),
    ),
    CONF_RAIN_BINARY: ("binary_sensor", ("moisture",), ("rain", "regen", "moisture"), ()),
    CONF_ILLUMINANCE: (
        "sensor",
        ("illuminance", "irradiance"),
        ("illuminance", "solar_radiation", "beleuchtungsstarke", "helligkeit"),
        (),
    ),
    CONF_UV_INDEX: ("sensor", (), ("uv_index", "uv"), ()),
    CONF_VISIBILITY: ("sensor", ("distance",), ("visibility", "sichtweite"), ()),
    CONF_CLOUD_COVERAGE: ("sensor", (), ("cloud_cover", "bewolkung", "bewölkung"), ()),
    CONF_LIGHTNING: ("sensor", (), ("lightning", "blitz"), ("distance", "entfernung", "time")),
    CONF_PM25: ("sensor", ("pm25",), ("pm2_5", "pm25", "pm2.5"), ("indoor", "innen")),
    CONF_PM10: ("sensor", ("pm10",), ("pm10", "pm_10"), ("indoor", "innen")),
    CONF_PM1: ("sensor", ("pm1",), ("pm1_0", "pm1", "pm_1"), ("indoor", "innen", "pm10")),
    CONF_NO2: ("sensor", ("nitrogen_dioxide",), ("no2", "nitrogen_dioxide", "stickstoffdioxid"), ()),
    CONF_O3: ("sensor", ("ozone",), ("o3", "ozone", "ozon"), ()),
    CONF_SO2: ("sensor", ("sulphur_dioxide",), ("so2", "sulphur", "sulfur", "schwefel"), ()),
    CONF_CO: ("sensor", ("carbon_monoxide",), ("carbon_monoxide", "kohlenmonoxid"), ("dioxide",)),
    CONF_CO2: (
        "sensor",
        ("carbon_dioxide",),
        ("co2", "carbon_dioxide", "kohlendioxid"),
        ("indoor", "innen"),
    ),
    CONF_VOC: ("sensor", ("volatile_organic_compounds",), ("voc", "tvoc"), ("indoor", "innen")),
}


def _detect(hass: HomeAssistant) -> dict[str, str]:
    """Passende Sensoren automatisch vorschlagen.

    Durchsucht alle vorhandenen Entitäten nach Geräteklassen und typischen
    Namensbestandteilen. Trefferlose Felder bleiben leer.
    """
    found: dict[str, str] = {}

    for key, (domain, classes, includes, excludes) in _DETECTION.items():
        candidates: list[tuple[int, str]] = []

        for state in hass.states.async_all(domain):
            entity_id = state.entity_id.lower()
            name = str(state.attributes.get("friendly_name") or "").lower()
            haystack = f"{entity_id} {name}"

            if any(bad in haystack for bad in excludes):
                continue

            device_class = str(state.attributes.get("device_class") or "").lower()
            score = 0
            if classes and device_class in classes:
                score += 2
            if any(good in haystack for good in includes):
                score += 3
            if score == 0:
                continue

            # Entitäten der eigenen Integration nicht vorschlagen
            if DOMAIN in entity_id:
                continue

            candidates.append((score, state.entity_id))

        if candidates:
            candidates.sort(key=lambda item: (-item[0], item[1]))
            found[key] = candidates[0][1]

    return found


def _entity(domain: str) -> selector.EntitySelector:
    """Entitäts-Auswahlfeld für eine Domain."""
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))


def _optional(key: str, defaults: dict[str, Any], domain: str = "sensor") -> Any:
    """Optionales Auswahlfeld mit Vorbelegung."""
    suggestion = defaults.get(key)
    if suggestion:
        return vol.Optional(key, description={"suggested_value": suggestion})
    return vol.Optional(key)


def _sensor_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Schema für die Sensorauswahl."""
    fields: dict[Any, Any] = {
        vol.Required(
            CONF_TEMPERATURE,
            description={"suggested_value": defaults.get(CONF_TEMPERATURE)},
        ): _entity("sensor"),
    }

    for key in (
        CONF_HUMIDITY,
        CONF_PRESSURE,
        CONF_DEW_POINT,
        CONF_APPARENT_TEMPERATURE,
        CONF_WIND_SPEED,
        CONF_WIND_GUST,
        CONF_WIND_BEARING,
        CONF_RAIN_RATE,
        CONF_PRECIPITATION,
        CONF_ILLUMINANCE,
        CONF_UV_INDEX,
        CONF_VISIBILITY,
        CONF_CLOUD_COVERAGE,
        CONF_LIGHTNING,
    ):
        fields[_optional(key, defaults)] = _entity("sensor")

    fields[_optional(CONF_RAIN_BINARY, defaults, "binary_sensor")] = _entity("binary_sensor")

    return vol.Schema(fields)


def _air_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Schema für die Luftqualitätssensoren."""
    fields: dict[Any, Any] = {}

    for key in (
        CONF_PM25,
        CONF_PM10,
        CONF_PM1,
        CONF_NO2,
        CONF_O3,
        CONF_SO2,
        CONF_CO,
        CONF_CO2,
        CONF_VOC,
    ):
        fields[_optional(key, defaults)] = _entity("sensor")

    fields[
        vol.Optional(
            CONF_AQI_SCALE, default=defaults.get(CONF_AQI_SCALE, DEFAULT_AQI_SCALE)
        )
    ] = selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=AQI_SCALES,
            translation_key="aqi_scale",
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )

    return vol.Schema(fields)


def _logic_schema(defaults: dict[str, Any]) -> vol.Schema:
    """Schema für Wetterlagen-Logik und lokale Kurzfristprognosen."""
    return vol.Schema(
        {
            vol.Required(
                CONF_CONDITION_MODE,
                default=defaults.get(CONF_CONDITION_MODE, MODE_LOCAL),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=CONDITION_MODES,
                    translation_key="condition_mode",
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            _optional(CONF_CONDITION_SENSOR, defaults): _entity("sensor"),
            _optional(CONF_NOWCAST_SENSOR, defaults): _entity("sensor"),
            vol.Optional(
                CONF_NOWCAST_HOURS,
                default=defaults.get(CONF_NOWCAST_HOURS, DEFAULT_NOWCAST_HOURS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=24, step=1, unit_of_measurement="h")
            ),
            _optional(CONF_MIDCAST_SENSOR, defaults): _entity("sensor"),
            vol.Optional(
                CONF_MIDCAST_HOURS,
                default=defaults.get(CONF_MIDCAST_HOURS, DEFAULT_MIDCAST_HOURS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=48, step=1, unit_of_measurement="h")
            ),
            vol.Optional(
                CONF_TEMP_BIAS, default=defaults.get(CONF_TEMP_BIAS, True)
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_BIAS_HOURS,
                default=defaults.get(CONF_BIAS_HOURS, DEFAULT_BIAS_HOURS),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=24, step=1, unit_of_measurement="h")
            ),
            vol.Optional(
                CONF_BIAS_MAX,
                default=defaults.get(CONF_BIAS_MAX, DEFAULT_BIAS_MAX),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0.5, max=15, step=0.5, unit_of_measurement="K")
            ),
            vol.Optional(
                CONF_UPDATE_INTERVAL,
                default=defaults.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL),
            ): selector.NumberSelector(
                selector.NumberSelectorConfig(min=1, max=60, step=1, unit_of_measurement="min")
            ),
        }
    )


def _clean(data: dict[str, Any]) -> dict[str, Any]:
    """Leere Felder entfernen, damit gelöschte Auswahlen auch verschwinden."""
    return {key: value for key, value in data.items() if value not in (None, "")}


class HybridWeatherConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtungsdialog."""

    VERSION = 1

    def __init__(self) -> None:
        """Zwischenspeicher anlegen."""
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name und Vorhersagequelle abfragen."""
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self.async_step_sensors()

        schema = vol.Schema(
            {
                vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector(),
                vol.Optional(CONF_FORECAST_SOURCE): _entity("weather"),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Lokale Sensoren zuordnen."""
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self.async_step_air()

        defaults = _detect(self.hass)
        return self.async_show_form(
            step_id="sensors", data_schema=_sensor_schema(defaults)
        )

    async def async_step_air(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Luftqualitätssensoren zuordnen."""
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self.async_step_logic()

        defaults = _detect(self.hass)
        return self.async_show_form(step_id="air", data_schema=_air_schema(defaults))

    async def async_step_logic(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Logik konfigurieren und Eintrag anlegen."""
        errors: dict[str, str] = {}

        if user_input is not None:
            cleaned = _clean(user_input)
            if cleaned.get(CONF_CONDITION_MODE) == MODE_SENSOR and not cleaned.get(
                CONF_CONDITION_SENSOR
            ):
                errors[CONF_CONDITION_SENSOR] = "condition_sensor_required"
            else:
                self._data.update(cleaned)
                return self.async_create_entry(
                    title=self._data.get(CONF_NAME, DEFAULT_NAME),
                    data=self._data,
                )

        defaults = _detect(self.hass)
        return self.async_show_form(
            step_id="logic", data_schema=_logic_schema(defaults), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Optionsdialog bereitstellen."""
        return HybridWeatherOptionsFlow()


class HybridWeatherOptionsFlow(OptionsFlow):
    """Nachträgliche Änderung aller Einstellungen."""

    def __init__(self) -> None:
        """Zwischenspeicher anlegen."""
        self._data: dict[str, Any] = {}

    @property
    def _current(self) -> dict[str, Any]:
        """Aktuell wirksame Konfiguration."""
        return {**self.config_entry.data, **self.config_entry.options}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Vorhersagequelle ändern."""
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self.async_step_sensors()

        current = self._current
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_NAME, default=current.get(CONF_NAME, DEFAULT_NAME)
                ): selector.TextSelector(),
                _optional(CONF_FORECAST_SOURCE, current): _entity("weather"),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

    async def async_step_sensors(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sensorzuordnung ändern."""
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self.async_step_air()

        return self.async_show_form(
            step_id="sensors", data_schema=_sensor_schema(self._current)
        )

    async def async_step_air(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Luftqualitätssensoren ändern."""
        if user_input is not None:
            self._data.update(_clean(user_input))
            return await self.async_step_logic()

        return self.async_show_form(
            step_id="air", data_schema=_air_schema(self._current)
        )

    async def async_step_logic(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Logik ändern und speichern."""
        errors: dict[str, str] = {}

        if user_input is not None:
            cleaned = _clean(user_input)
            if cleaned.get(CONF_CONDITION_MODE) == MODE_SENSOR and not cleaned.get(
                CONF_CONDITION_SENSOR
            ):
                errors[CONF_CONDITION_SENSOR] = "condition_sensor_required"
            else:
                self._data.update(cleaned)
                return self.async_create_entry(title="", data=self._data)

        return self.async_show_form(
            step_id="logic", data_schema=_logic_schema(self._current), errors=errors
        )
