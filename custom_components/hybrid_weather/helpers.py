"""Lesen und Normalisieren von Sensorwerten.

Alle Werte werden in feste Basiseinheiten überführt (°C, hPa, km/h, mm, mm/h,
km), damit die Weather-Entität unabhängig von den Einheiten der Quellsensoren
arbeiten kann. Home Assistant rechnet danach selbst auf das vom Nutzer
gewählte Einheitensystem um.
"""

from __future__ import annotations

from typing import Any

from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

_INVALID = (None, STATE_UNKNOWN, STATE_UNAVAILABLE, "", "none")

# Faktoren auf die jeweilige Basiseinheit
_PRESSURE_FACTORS = {
    "hpa": 1.0,
    "mbar": 1.0,
    "pa": 0.01,
    "kpa": 10.0,
    "bar": 1000.0,
    "inhg": 33.86389,
    "mmhg": 1.333224,
    "psi": 68.94757,
}

_SPEED_FACTORS = {
    "km/h": 1.0,
    "kph": 1.0,
    "m/s": 3.6,
    "mph": 1.609344,
    "mi/h": 1.609344,
    "kn": 1.852,
    "kt": 1.852,
    "ft/s": 1.09728,
}

_LENGTH_FACTORS = {
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
    "in": 25.4,
    '"': 25.4,
}

_DISTANCE_FACTORS = {
    "km": 1.0,
    "m": 0.001,
    "mi": 1.609344,
    "ft": 0.0003048,
    "nmi": 1.852,
}

_RATE_FACTORS = {
    "mm/h": 1.0,
    "mm/hr": 1.0,
    "in/h": 25.4,
    "in/hr": 25.4,
    "cm/h": 10.0,
}


def _raw(hass: HomeAssistant, entity_id: str | None) -> tuple[float, str] | None:
    """Zahlenwert und Einheit eines Sensors lesen."""
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None or state.state in _INVALID:
        return None
    try:
        value = float(state.state)
    except (TypeError, ValueError):
        return None
    unit = (state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) or "").strip().lower()
    return value, unit


def read_float(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Sensorwert ohne Umrechnung lesen."""
    result = _raw(hass, entity_id)
    return None if result is None else result[0]


def read_bool(hass: HomeAssistant, entity_id: str | None) -> bool | None:
    """Zustand eines Binärsensors lesen."""
    if not entity_id:
        return None
    state = hass.states.get(entity_id)
    if state is None or state.state in _INVALID:
        return None
    return state.state == STATE_ON


def read_temperature(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Temperatur in °C lesen."""
    result = _raw(hass, entity_id)
    if result is None:
        return None
    value, unit = result
    if unit in ("°f", "f"):
        return (value - 32.0) * 5.0 / 9.0
    if unit == "k":
        return value - 273.15
    return value


def _convert(result: tuple[float, str] | None, factors: dict[str, float]) -> float | None:
    """Wert über eine Faktorentabelle umrechnen."""
    if result is None:
        return None
    value, unit = result
    return value * factors.get(unit, 1.0)


def read_pressure(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Luftdruck in hPa lesen."""
    return _convert(_raw(hass, entity_id), _PRESSURE_FACTORS)


def read_speed(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Geschwindigkeit in km/h lesen."""
    return _convert(_raw(hass, entity_id), _SPEED_FACTORS)


def read_precipitation(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Niederschlagsmenge in mm lesen."""
    return _convert(_raw(hass, entity_id), _LENGTH_FACTORS)


def read_rate(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Niederschlagsintensität in mm/h lesen."""
    return _convert(_raw(hass, entity_id), _RATE_FACTORS)


def read_distance(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """Entfernung in km lesen."""
    return _convert(_raw(hass, entity_id), _DISTANCE_FACTORS)


def read_illuminance(hass: HomeAssistant, entity_id: str | None) -> tuple[float | None, bool]:
    """Helligkeit lesen.

    Gibt den Wert und ein Flag zurück, ob es sich bereits um eine
    Strahlungsangabe in W/m² handelt statt um Lux.
    """
    result = _raw(hass, entity_id)
    if result is None:
        return None, False
    value, unit = result
    is_radiation = unit in ("w/m²", "w/m2", "w/qm")
    return value, is_radiation


def convert(value: Any, unit: str | None, kind: str) -> Any:
    """Einen Einzelwert einer bekannten Größe in die Basiseinheit umrechnen.

    Wird für die Vorhersagedaten der Quell-Entität benutzt, die in deren
    Anzeigeeinheiten geliefert werden.
    """
    if value is None or unit is None:
        return value
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value

    key = unit.strip().lower()

    if kind == "temperature":
        if key in ("°f", "f"):
            return round((number - 32.0) * 5.0 / 9.0, 2)
        if key == "k":
            return round(number - 273.15, 2)
        return number

    table = {
        "pressure": _PRESSURE_FACTORS,
        "speed": _SPEED_FACTORS,
        "precipitation": _LENGTH_FACTORS,
        "distance": _DISTANCE_FACTORS,
    }.get(kind)

    if table is None or key not in table:
        return number
    return round(number * table[key], 3)


def sun_elevation(hass: HomeAssistant) -> float | None:
    """Aktuelle Sonnenhöhe in Grad."""
    state = hass.states.get("sun.sun")
    if state is None:
        return None
    try:
        return float(state.attributes.get("elevation"))
    except (TypeError, ValueError):
        return None
