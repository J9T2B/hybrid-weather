"""Zusätzliche Sensoren zur Luftqualität."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .airquality import ALL_LEVELS, AirQualityResult, calculate, co2_level
from .const import (
    AIR_QUALITY_KEYS,
    CONF_AQI_SCALE,
    CONF_CO2,
    CONF_NAME,
    CONF_NO2,
    CONF_O3,
    CONF_PM1,
    CONF_PM10,
    CONF_PM25,
    CONF_SO2,
    CONF_VOC,
    DEFAULT_AQI_SCALE,
    DEFAULT_NAME,
    DOMAIN,
)
from .coordinator import HybridWeatherCoordinator
from .helpers import read_float

# Schadstoffe, die in den Index einfließen
_INDEX_KEYS = (CONF_PM25, CONF_PM10, CONF_NO2, CONF_O3, CONF_SO2)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Luftqualitätssensoren anlegen, sofern Messwerte konfiguriert sind."""
    coordinator: HybridWeatherCoordinator = entry.runtime_data
    config = {**entry.data, **entry.options}

    if not any(config.get(key) for key in AIR_QUALITY_KEYS):
        return

    entities: list[SensorEntity] = []
    if any(config.get(key) for key in _INDEX_KEYS):
        entities.append(AirQualityIndexSensor(coordinator, entry))
        entities.append(AirQualityLevelSensor(coordinator, entry))

    if config.get(CONF_CO2):
        entities.append(CarbonDioxideLevelSensor(coordinator, entry))

    async_add_entities(entities)


class HybridAirBase(CoordinatorEntity[HybridWeatherCoordinator], SensorEntity):
    """Gemeinsame Basis der Luftqualitätssensoren."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator: HybridWeatherCoordinator, entry: ConfigEntry) -> None:
        """Sensor an das Gerät der Wetter-Entität binden."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=self._cfg.get(CONF_NAME, DEFAULT_NAME),
            manufacturer="Hybrid Weather",
        )

    @property
    def _cfg(self) -> dict[str, Any]:
        """Zusammengeführte Konfiguration."""
        return {**self._entry.data, **self._entry.options}

    def _sensor(self, key: str) -> str | None:
        """Entity-ID eines konfigurierten Sensors."""
        return self._cfg.get(key) or None

    def _value(self, key: str) -> float | None:
        """Messwert eines konfigurierten Sensors."""
        return read_float(self.hass, self._sensor(key))

    def _result(self) -> AirQualityResult:
        """Index aus den konfigurierten Schadstoffwerten berechnen."""
        values = {key: self._value(key) for key in _INDEX_KEYS}
        scale = self._cfg.get(CONF_AQI_SCALE, DEFAULT_AQI_SCALE)
        return calculate(values, scale)

    async def async_added_to_hass(self) -> None:
        """Auf Änderungen der Schadstoffsensoren reagieren."""
        await super().async_added_to_hass()

        tracked = [
            entity_id
            for entity_id in (self._sensor(key) for key in AIR_QUALITY_KEYS)
            if entity_id
        ]
        if tracked:
            self.async_on_remove(
                async_track_state_change_event(self.hass, tracked, self._changed)
            )

    @callback
    def _changed(self, _event: Any) -> None:
        """Zustand neu schreiben."""
        self.async_write_ha_state()


class AirQualityIndexSensor(HybridAirBase):
    """Numerischer Luftqualitätsindex."""

    _attr_translation_key = "air_quality_index"
    _attr_device_class = SensorDeviceClass.AQI
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: HybridWeatherCoordinator, entry: ConfigEntry) -> None:
        """Eindeutige Kennung setzen."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_aqi"

    @property
    def native_value(self) -> int | None:
        """Schlechteste Einzelbewertung als Stufe."""
        return self._result().index

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Einzelwerte und Teilindizes zur Nachvollziehbarkeit."""
        result = self._result()
        attributes: dict[str, Any] = {
            "scale": self._cfg.get(CONF_AQI_SCALE, DEFAULT_AQI_SCALE),
        }
        if result.dominant:
            attributes["dominant_pollutant"] = result.dominant
        if result.sub_indices:
            attributes["sub_indices"] = result.sub_indices

        for key in AIR_QUALITY_KEYS:
            value = self._value(key)
            if value is not None:
                attributes[key] = value

        return attributes


class AirQualityLevelSensor(HybridAirBase):
    """Bewertung der Luftqualität als Text."""

    _attr_translation_key = "air_quality_level"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(ALL_LEVELS)

    def __init__(self, coordinator: HybridWeatherCoordinator, entry: ConfigEntry) -> None:
        """Eindeutige Kennung setzen."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_air_quality_level"

    @property
    def native_value(self) -> str | None:
        """Stufenbezeichnung der aktuellen Belastung."""
        return self._result().level

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Bestimmender Schadstoff und dessen Messwert."""
        result = self._result()
        attributes: dict[str, Any] = {}
        if result.dominant:
            attributes["dominant_pollutant"] = result.dominant
            value = self._value(result.dominant)
            if value is not None:
                attributes["dominant_value"] = value
        return attributes


class CarbonDioxideLevelSensor(HybridAirBase):
    """Einordnung des CO₂-Gehalts der Außenluft."""

    _attr_translation_key = "co2_level"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["background", "slightly_elevated", "elevated", "high"]

    def __init__(self, coordinator: HybridWeatherCoordinator, entry: ConfigEntry) -> None:
        """Eindeutige Kennung setzen."""
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_co2_level"

    @property
    def native_value(self) -> str | None:
        """Einordnung des gemessenen CO₂-Werts."""
        return co2_level(self._value(CONF_CO2))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Gemessener Wert und weitere Luftgüteparameter."""
        attributes: dict[str, Any] = {}
        for key in (CONF_CO2, CONF_VOC, CONF_PM1):
            value = self._value(key)
            if value is not None:
                attributes[key] = value
        return attributes
