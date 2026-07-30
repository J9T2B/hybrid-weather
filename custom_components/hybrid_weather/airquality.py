"""Berechnung eines Luftqualitätsindex aus einzelnen Schadstoffwerten.

Unterstützt zwei Skalen:

* **UBA** – der Luftqualitätsindex des Umweltbundesamts mit fünf Stufen,
  bezogen auf Stundenmittelwerte. In Deutschland die gebräuchliche Darstellung.
* **EAQI** – der European Air Quality Index der Europäischen Umweltagentur mit
  sechs Stufen.

Der Gesamtindex entspricht in beiden Fällen der schlechtesten Einzelbewertung;
der dafür verantwortliche Schadstoff wird mitgeliefert.
"""

from __future__ import annotations

from dataclasses import dataclass

SCALE_UBA = "uba"
SCALE_EAQI = "eaqi"

# Obergrenzen je Stufe in µg/m³. Der letzte Wert ist offen nach oben.
_UBA_BANDS: dict[str, tuple[float, ...]] = {
    "pm10": (20, 35, 50, 100),
    "pm25": (10, 20, 25, 50),
    "no2": (20, 40, 100, 200),
    "o3": (60, 120, 180, 240),
    "so2": (50, 125, 350, 500),
}

_EAQI_BANDS: dict[str, tuple[float, ...]] = {
    "pm25": (10, 20, 25, 50, 75),
    "pm10": (20, 40, 50, 100, 150),
    "no2": (40, 90, 120, 230, 340),
    "o3": (50, 100, 130, 240, 380),
    "so2": (100, 200, 350, 500, 750),
}

UBA_LEVELS: tuple[str, ...] = (
    "very_good",
    "good",
    "moderate",
    "poor",
    "very_poor",
)

EAQI_LEVELS: tuple[str, ...] = (
    "good",
    "fair",
    "moderate",
    "poor",
    "very_poor",
    "extremely_poor",
)

# Alle möglichen Zustände des Bewertungssensors
ALL_LEVELS: tuple[str, ...] = (
    "very_good",
    "good",
    "fair",
    "moderate",
    "poor",
    "very_poor",
    "extremely_poor",
)

POLLUTANTS: tuple[str, ...] = ("pm25", "pm10", "no2", "o3", "so2")


@dataclass(slots=True)
class AirQualityResult:
    """Ergebnis der Indexberechnung."""

    index: int | None = None
    level: str | None = None
    dominant: str | None = None
    sub_indices: dict[str, int] | None = None


def _band(value: float, limits: tuple[float, ...]) -> int:
    """Stufe (0-basiert) für einen Messwert bestimmen."""
    for position, limit in enumerate(limits):
        if value <= limit:
            return position
    return len(limits)


def calculate(values: dict[str, float | None], scale: str = SCALE_UBA) -> AirQualityResult:
    """Index, Bewertung und bestimmenden Schadstoff ermitteln.

    ``values`` enthält Konzentrationen in µg/m³, fehlende Werte werden
    übersprungen. Liegt kein einziger Wert vor, bleibt das Ergebnis leer.
    """
    bands = _EAQI_BANDS if scale == SCALE_EAQI else _UBA_BANDS
    levels = EAQI_LEVELS if scale == SCALE_EAQI else UBA_LEVELS

    sub: dict[str, int] = {}
    for pollutant in POLLUTANTS:
        value = values.get(pollutant)
        if value is None:
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if number < 0:
            continue
        sub[pollutant] = _band(number, bands[pollutant])

    if not sub:
        return AirQualityResult()

    dominant = max(sub, key=lambda key: (sub[key], -POLLUTANTS.index(key)))
    worst = sub[dominant]

    return AirQualityResult(
        index=worst + 1,
        level=levels[min(worst, len(levels) - 1)],
        dominant=dominant,
        sub_indices={key: value + 1 for key, value in sub.items()},
    )


def co2_level(value: float | None) -> str | None:
    """Außenluft-CO₂ grob einordnen.

    Der globale Hintergrund liegt derzeit bei etwa 420 ppm. Deutlich höhere
    Werte im Freien deuten auf eine lokale Quelle oder einen Sensor in zu
    geschützter Lage hin.
    """
    if value is None:
        return None
    try:
        ppm = float(value)
    except (TypeError, ValueError):
        return None

    if ppm < 450:
        return "background"
    if ppm < 600:
        return "slightly_elevated"
    if ppm < 1000:
        return "elevated"
    return "high"
