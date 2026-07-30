"""Ableitung der aktuellen Wetterlage aus lokalen Sensorwerten."""

from __future__ import annotations

import math
from dataclasses import dataclass

from homeassistant.components.weather import (
    ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_FOG,
    ATTR_CONDITION_LIGHTNING_RAINY,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_POURING,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SNOWY,
    ATTR_CONDITION_SNOWY_RAINY,
    ATTR_CONDITION_SUNNY,
    ATTR_CONDITION_WINDY,
    ATTR_CONDITION_WINDY_VARIANT,
)

from .const import (
    FOG_HUMIDITY,
    FOG_SPREAD,
    GUST_WINDY,
    GUST_WINDY_VARIANT,
    LUX_PER_WM2,
    NIGHT_ELEVATION,
    RAIN_HEAVY,
    RAIN_LIGHT,
    RATIO_PARTLY,
    RATIO_SUNNY,
)

# Tageslagen, die nachts durch ihr Nacht-Pendant ersetzt werden
_DAY_TO_NIGHT = {
    ATTR_CONDITION_SUNNY: ATTR_CONDITION_CLEAR_NIGHT,
    ATTR_CONDITION_PARTLYCLOUDY: ATTR_CONDITION_PARTLYCLOUDY,
}


@dataclass(slots=True)
class ConditionInput:
    """Eingangswerte für die Wetterlagen-Erkennung."""

    temperature: float | None = None
    humidity: float | None = None
    dew_point: float | None = None
    rain_rate: float | None = None
    rain_active: bool | None = None
    wind_gust: float | None = None
    illuminance: float | None = None
    solar_radiation: float | None = None
    cloud_coverage: float | None = None
    lightning: float | None = None
    sun_elevation: float | None = None


def clear_sky_ghi(elevation_deg: float) -> float:
    """Theoretische Globalstrahlung bei wolkenlosem Himmel (Haurwitz-Modell).

    Liefert W/m2 für eine gegebene Sonnenhöhe in Grad. Unterhalb des Horizonts
    ist das Ergebnis 0.
    """
    if elevation_deg <= 0:
        return 0.0
    cos_zenith = math.sin(math.radians(elevation_deg))
    if cos_zenith <= 0.01:
        return 0.0
    return 1098.0 * cos_zenith * math.exp(-0.057 / cos_zenith)


def cloud_ratio(data: ConditionInput) -> float | None:
    """Verhältnis von gemessener zu theoretischer Einstrahlung (0..1+).

    Werte nahe 1 bedeuten wolkenlos, Werte nahe 0 dichte Bewölkung. Gibt None
    zurück, wenn die Sonne zu tief steht oder keine Strahlungsdaten vorliegen.
    """
    if data.sun_elevation is None or data.sun_elevation < 5.0:
        return None

    measured = data.solar_radiation
    if measured is None and data.illuminance is not None:
        measured = data.illuminance / LUX_PER_WM2
    if measured is None:
        return None

    theoretical = clear_sky_ghi(data.sun_elevation)
    if theoretical <= 1.0:
        return None
    return max(0.0, measured / theoretical)


def _cloud_condition(data: ConditionInput) -> str:
    """Bewölkungsgrad -> Wetterlage, bevorzugt über einen Cloud-Cover-Sensor."""
    if data.cloud_coverage is not None:
        if data.cloud_coverage < 20:
            return ATTR_CONDITION_SUNNY
        if data.cloud_coverage < 70:
            return ATTR_CONDITION_PARTLYCLOUDY
        return ATTR_CONDITION_CLOUDY

    ratio = cloud_ratio(data)
    if ratio is None:
        return ATTR_CONDITION_CLOUDY
    if ratio >= RATIO_SUNNY:
        return ATTR_CONDITION_SUNNY
    if ratio >= RATIO_PARTLY:
        return ATTR_CONDITION_PARTLYCLOUDY
    return ATTR_CONDITION_CLOUDY


def _precipitation_condition(data: ConditionInput) -> str | None:
    """Niederschlagslage, oder None wenn es trocken ist."""
    rate = data.rain_rate
    active = data.rain_active

    if rate is None and active is None:
        return None
    if rate is not None and rate < RAIN_LIGHT and not active:
        return None
    if rate is None and not active:
        return None

    temp = data.temperature
    heavy = rate is not None and rate >= RAIN_HEAVY

    if temp is not None:
        if temp <= 0.5:
            return ATTR_CONDITION_SNOWY
        if temp <= 2.5:
            return ATTR_CONDITION_SNOWY_RAINY

    if data.lightning:
        return ATTR_CONDITION_LIGHTNING_RAINY
    return ATTR_CONDITION_POURING if heavy else ATTR_CONDITION_RAINY


def _is_fog(data: ConditionInput) -> bool:
    """Nebel: sehr hohe Feuchte bei minimaler Taupunktspreizung."""
    if data.humidity is None or data.humidity < FOG_HUMIDITY:
        return False
    if data.temperature is None or data.dew_point is None:
        return False
    if (data.temperature - data.dew_point) > FOG_SPREAD:
        return False
    ratio = cloud_ratio(data)
    return ratio is None or ratio < 0.25


def determine_condition(data: ConditionInput) -> str:
    """Aktuelle Wetterlage aus den Sensordaten bestimmen.

    Die Prüfung läuft nach Priorität: Niederschlag schlägt Nebel, Nebel schlägt
    Wind, Wind schlägt Bewölkung. Nachts wird auf die Nacht-Varianten gemappt.
    """
    night = data.sun_elevation is not None and data.sun_elevation < NIGHT_ELEVATION

    precip = _precipitation_condition(data)
    if precip is not None:
        return precip

    if data.lightning:
        return ATTR_CONDITION_LIGHTNING_RAINY

    if _is_fog(data):
        return ATTR_CONDITION_FOG

    gust = data.wind_gust
    if gust is not None and gust >= GUST_WINDY_VARIANT:
        return ATTR_CONDITION_WINDY_VARIANT
    if gust is not None and gust >= GUST_WINDY:
        return ATTR_CONDITION_WINDY

    if night:
        # Ohne Sonne lässt sich Bewölkung nicht messen. Ein Cloud-Cover-Sensor
        # wird genutzt, sonst gilt die Nacht als klar.
        if data.cloud_coverage is not None:
            base = _cloud_condition(data)
            return _DAY_TO_NIGHT.get(base, base)
        return ATTR_CONDITION_CLEAR_NIGHT

    return _cloud_condition(data)
