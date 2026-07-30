"""Hybrid Weather: lokale Messwerte mit externer Vorhersage kombinieren."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import HybridWeatherCoordinator

PLATFORMS: list[Platform] = [Platform.WEATHER, Platform.SENSOR]

type HybridWeatherConfigEntry = ConfigEntry[HybridWeatherCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: HybridWeatherConfigEntry) -> bool:
    """Einen Konfigurationseintrag einrichten."""
    coordinator = HybridWeatherCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HybridWeatherConfigEntry) -> bool:
    """Einen Konfigurationseintrag entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_reload_entry(hass: HomeAssistant, entry: HybridWeatherConfigEntry) -> None:
    """Nach Änderung der Optionen neu laden."""
    await hass.config_entries.async_reload(entry.entry_id)
