"""Übersetzung von Zambretti-/Sager-Prognosen in Home-Assistant-Wetterlagen.

Die Zambretti-Integration liefert je nach Version eine Zahl (1..26), einen
englischen Klartext oder eine übersetzte Fassung. Alle drei Varianten werden
hier abgedeckt. Sager Weathercaster liefert Codes wie "H2G"; dort wird der
Klartext-Zustand ausgewertet.
"""

from __future__ import annotations

from homeassistant.components.weather import (
    ATTR_CONDITION_CLOUDY,
    ATTR_CONDITION_PARTLYCLOUDY,
    ATTR_CONDITION_POURING,
    ATTR_CONDITION_RAINY,
    ATTR_CONDITION_SUNNY,
)

# Zambretti-Zahl (1..26) -> Wetterlage
ZAMBRETTI_NUMBERS: dict[int, str] = {
    1: ATTR_CONDITION_SUNNY,
    2: ATTR_CONDITION_SUNNY,
    3: ATTR_CONDITION_SUNNY,
    4: ATTR_CONDITION_PARTLYCLOUDY,
    5: ATTR_CONDITION_PARTLYCLOUDY,
    6: ATTR_CONDITION_PARTLYCLOUDY,
    7: ATTR_CONDITION_PARTLYCLOUDY,
    8: ATTR_CONDITION_RAINY,
    9: ATTR_CONDITION_RAINY,
    10: ATTR_CONDITION_CLOUDY,
    11: ATTR_CONDITION_RAINY,
    12: ATTR_CONDITION_RAINY,
    13: ATTR_CONDITION_RAINY,
    14: ATTR_CONDITION_RAINY,
    15: ATTR_CONDITION_RAINY,
    16: ATTR_CONDITION_RAINY,
    17: ATTR_CONDITION_RAINY,
    18: ATTR_CONDITION_RAINY,
    19: ATTR_CONDITION_RAINY,
    20: ATTR_CONDITION_RAINY,
    21: ATTR_CONDITION_RAINY,
    22: ATTR_CONDITION_POURING,
    23: ATTR_CONDITION_POURING,
    24: ATTR_CONDITION_POURING,
    25: ATTR_CONDITION_POURING,
    26: ATTR_CONDITION_POURING,
}

# Die 26 Original-Klartexte nach Negretti & Zambra. Sie werden vor dem
# Schlüsselwort-Verfahren geprüft, weil Formulierungen wie "Fine, possible
# showers" sonst allein wegen "showers" als Regen durchgehen würden.
ZAMBRETTI_TEXTS: dict[str, int] = {
    "settled fine": 1,
    "fine weather": 2,
    "becoming fine": 3,
    "fine, becoming less settled": 4,
    "fine, possible showers": 5,
    "fairly fine, improving": 6,
    "fairly fine, possible showers early": 7,
    "fairly fine, showery later": 8,
    "showery early, improving": 9,
    "changeable, mending": 10,
    "fairly fine, showers likely": 11,
    "rather unsettled clearing later": 12,
    "unsettled, probably improving": 13,
    "showery, bright intervals": 14,
    "showery, becoming less settled": 15,
    "changeable, some rain": 16,
    "unsettled, short fine intervals": 17,
    "unsettled, rain later": 18,
    "unsettled, rain at times": 19,
    "very unsettled, finer at times": 20,
    "rain at times, worse later": 21,
    "rain at times, becoming very unsettled": 22,
    "rain at frequent intervals": 23,
    "very unsettled, rain": 24,
    "stormy, possibly improving": 25,
    "stormy, much rain": 26,
}

# Schlüsselwörter, von der stärksten zur schwächsten Aussage geprüft.
# Erst wenn kein Treffer aus einer Gruppe kommt, wird die nächste geprüft.
_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        ATTR_CONDITION_POURING,
        (
            "stormy",
            "gale",
            "much rain",
            "frequent",
            "very unsettled",
            "sturm",
            "unwetter",
            "starkregen",
            "dauerregen",
        ),
    ),
    (
        ATTR_CONDITION_RAINY,
        (
            "rain",
            "shower",
            "unsettled",
            "wet",
            "precipitation",
            "regen",
            "schauer",
            "niederschlag",
            "nass",
            "unbestaendig",
            "unbeständig",
        ),
    ),
    (
        ATTR_CONDITION_CLOUDY,
        (
            "changeable",
            "worse",
            "cloudy",
            "overcast",
            "wechselhaft",
            "bewoelkt",
            "bewölkt",
            "truebe",
            "trüb",
            "schlechter",
        ),
    ),
    (
        ATTR_CONDITION_PARTLYCLOUDY,
        (
            "fairly fine",
            "less settled",
            "bright",
            "improving",
            "heiter",
            "aufheiternd",
            "wolkig",
            "besserung",
        ),
    ),
    (
        ATTR_CONDITION_SUNNY,
        (
            "settled fine",
            "fine",
            "settled",
            "clear",
            "sunny",
            "schoen",
            "schön",
            "sonnig",
            "klar",
            "bestaendig",
            "beständig",
        ),
    ),
)


def map_forecast_text(state: str | None) -> str | None:
    """Prognosetext oder Zambretti-Zahl in eine Wetterlage übersetzen.

    Gibt None zurück, wenn sich nichts zuordnen lässt. Der Aufrufer behält dann
    die Wetterlage der externen Vorhersagequelle bei.
    """
    if not state:
        return None

    text = state.strip().lower()
    if text in ("unknown", "unavailable", "none", ""):
        return None

    # Reine Zahl -> Zambretti-Tabelle
    try:
        number = int(float(text))
    except ValueError:
        pass
    else:
        return ZAMBRETTI_NUMBERS.get(number)

    # Einzelner Buchstabe A..Z -> Zambretti-Buchstabe
    if len(text) == 1 and "a" <= text <= "z":
        return ZAMBRETTI_NUMBERS.get(ord(text) - ord("a") + 1)

    # Original-Klartext, längster Treffer gewinnt
    matches = [phrase for phrase in ZAMBRETTI_TEXTS if phrase in text]
    if matches:
        best = max(matches, key=len)
        return ZAMBRETTI_NUMBERS.get(ZAMBRETTI_TEXTS[best])

    for condition, keywords in _KEYWORDS:
        if any(keyword in text for keyword in keywords):
            return condition

    return None
