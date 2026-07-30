# Hybrid Weather

Eine Home-Assistant-Integration, die eine Wetter-Entität aus **eigenen Messwerten** und einer **externen Vorhersage** zusammensetzt. Komplett über die Oberfläche konfigurierbar, kein YAML.

Gedacht für alle, die eine lokale Wetterstation betreiben und sich daran stören, dass die Wetterkarten im Dashboard Werte einer Station 15 km entfernt anzeigen.

## Was die Integration macht

| Bereich | Herkunft |
| --- | --- |
| Temperatur, Feuchte, Druck, Wind, Taupunkt, UV | ausschließlich deine Sensoren |
| Aktuelle Wetterlage | lokal berechnet aus Regen, Globalstrahlung und Sonnenstand |
| Vorhersage stündlich/täglich | externe Quelle (DWD, Met.no, Open-Meteo …) |
| Vorhersage der nächsten Stunden | externe Quelle, überschrieben durch Zambretti/Sager |
| Vorhersagetemperatur | externe Quelle, korrigiert um deine gemessene Abweichung |
| Luftqualität | eigene Schadstoffsensoren, zu Index und Bewertung verrechnet |

Das Ergebnis ist eine ganz normale `weather.*`-Entität. Sie funktioniert mit jeder Wetterkarte, auch mit Dynamic Weather Card, Clock Weather Card oder der eingebauten Vorhersagekarte.

## Installation

### Über HACS

1. HACS → Menü oben rechts → **Benutzerdefinierte Repositories**
2. URL dieses Repositories eintragen, Typ **Integration**
3. „Hybrid Weather" suchen und herunterladen
4. Home Assistant neu starten
5. Einstellungen → Geräte & Dienste → **Integration hinzufügen** → „Hybrid Weather"

### Manuell

Den Ordner `custom_components/hybrid_weather` nach `/config/custom_components/` kopieren und neu starten.

## Einrichtung

Der Dialog hat vier Schritte.

**1. Quelle** – Name und die Wetter-Entität, aus der die Vorhersage kommen soll. Das Feld darf leer bleiben; dann läuft die Integration rein lokal, allerdings ohne Vorhersage.

**2. Sensoren** – Passende Entitäten werden automatisch vorgeschlagen. Pflicht ist nur die Temperatur, alles Weitere macht das Ergebnis besser. Besonders wertvoll ist die Beleuchtungsstärke, weil daraus die Bewölkung abgeleitet wird.

**3. Luftqualität** – Optional. Feinstaub, Stickstoffdioxid, Ozon und weitere Werte, sowie die gewünschte Indexskala. Ohne Eintrag entstehen hier keine zusätzlichen Entitäten.

**4. Logik** – Woher die aktuelle Wetterlage kommt, ob Zambretti/Sager die nächsten Stunden überschreiben und ob die Vorhersagetemperatur korrigiert wird.

Alle Einstellungen lassen sich später über **Konfigurieren** ändern.

## Wetterlagen-Erkennung

Statt die Wetterlage von der externen Quelle zu übernehmen, wird sie aus den eigenen Sensoren bestimmt. Die Prüfung läuft nach Priorität:

1. **Niederschlag** – ab 0,1 mm/h `rainy`, ab 4 mm/h `pouring`. Unter 0,5 °C wird daraus `snowy`, bis 2,5 °C `snowy-rainy`. Ein Blitzsensor macht `lightning-rainy` daraus.
2. **Nebel** – Luftfeuchte über 97 % bei einer Taupunktspreizung unter 0,6 K und wenig Licht.
3. **Wind** – Böen ab 60 km/h ergeben `windy`, ab 85 km/h `windy-variant`.
4. **Bewölkung** – Verhältnis der gemessenen zur theoretischen Einstrahlung bei wolkenlosem Himmel (Haurwitz-Modell). Über 0,80 `sunny`, über 0,45 `partlycloudy`, sonst `cloudy`.

Nachts ist Bewölkung ohne Sonne nicht messbar. Ohne Bewölkungssensor gilt die Nacht deshalb als `clear-night`. Wer das nicht möchte, stellt die Herkunft der Wetterlage auf „Von der Vorhersagequelle übernehmen".

Lux wird intern mit dem Ecowitt-Faktor 126,7 in W/m² umgerechnet. Liefert der Sensor bereits W/m², wird direkt gerechnet.

## Temperaturkorrektur

Liegt dein Standort systematisch wärmer oder kälter als die Modellstation, schleppt die Vorhersage diesen Fehler mit. Die Integration bildet die Differenz zwischen deiner Messung und dem Modellwert der laufenden Stunde und legt sie auf die nächsten Stunden auf, linear ausklingend über das eingestellte Fenster.

Beispiel bei 3,4 K Abweichung und 6 Stunden Fenster:

| Stunde | Modell | korrigiert |
| --- | --- | --- |
| 0 | 18,0 °C | 21,4 °C |
| 1 | 18,2 °C | 21,0 °C |
| 3 | 18,6 °C | 20,3 °C |
| 5 | 19,0 °C | 19,6 °C |
| 6 | 19,2 °C | 19,2 °C |

Die Korrektur ist auf einen einstellbaren Maximalwert begrenzt, damit ein defekter Sensor die Vorhersage nicht zerlegt.

## Zambretti und Sager

Beide Verfahren leiten aus Luftdruck und Luftdrucktendenz eine Kurzfristprognose ab – lokal, ohne Modellrechnung, und für die nächsten Stunden oft treffsicherer als ein Modell mit 2,2 km Gitterweite.

Der Zustand des jeweiligen Sensors wird auf eine Wetterlage abgebildet und überschreibt die Wetterlage der externen Vorhersage im eingestellten Zeitfenster. Temperatur und Niederschlagsmenge bleiben unangetastet, weil beide Verfahren dazu nichts sagen.

Erkannt werden die 26 Original-Klartexte nach Negretti & Zambra, die Zahlen 1–26, die Buchstaben A–Z sowie freie Texte über Schlüsselwörter in Deutsch und Englisch. Sager Weathercaster liefert je nach Integration einen Code wie `H2G`; dieser ist nicht zuordenbar. In dem Fall den Sensor mit dem ausformulierten Prognosetext auswählen.

## Luftqualität

Das Weather-Schema von Home Assistant kennt als einzigen Schadstoff `ozone`. PM2.5, PM10, NO₂, SO₂, CO und CO₂ passen dort nicht hinein. Die Integration löst das dreifach:

- **Ozon** wird direkt in die Wetter-Entität übernommen.
- **Alle Werte** hängen als Attribute an der Wetter-Entität und sind damit für Karten und Templates erreichbar.
- **Zwei zusätzliche Sensoren** fassen die Lage zusammen.

| Entität | Inhalt |
| --- | --- |
| `sensor.<name>_luftqualitatsindex` | Stufe als Zahl, mit allen Einzelwerten und Teilindizes als Attribute |
| `sensor.<name>_luftqualitat` | Bewertung als Text, mit bestimmendem Schadstoff als Attribut |
| `sensor.<name>_co2_einordnung` | Einordnung des Außenluft-CO₂, nur bei konfiguriertem Sensor |

Der Gesamtindex entspricht der schlechtesten Einzelbewertung – so rechnen beide amtlichen Skalen. Ein einzelner hoher Wert zieht die Bewertung also nach unten, statt im Mittelwert zu verschwinden. Welcher Schadstoff verantwortlich ist, steht im Attribut `dominant_pollutant`.

### Skalen

**UBA** (Voreinstellung) ist der Luftqualitätsindex des Umweltbundesamts mit fünf Stufen von „sehr gut" bis „sehr schlecht", bezogen auf Stundenmittelwerte. **EAQI** ist der European Air Quality Index der Europäischen Umweltagentur mit sechs Stufen.

Beispielwerte in µg/m³ und die daraus folgende Bewertung:

| Lage | PM2.5 | PM10 | NO₂ | O₃ | UBA | bestimmend |
| --- | --- | --- | --- | --- | --- | --- |
| Saubere Landluft | 4 | 8 | 8 | 45 | sehr gut | PM2.5 |
| Normaler Stadttag | 12 | 22 | 25 | 70 | gut | PM2.5 |
| Saharastaub | 18 | 95 | 15 | 80 | schlecht | PM10 |
| Sommer-Ozonlage | 15 | 28 | 20 | 195 | schlecht | O₃ |
| Silvesternacht | 180 | 320 | 60 | 20 | sehr schlecht | PM2.5 |

CO₂ und VOC fließen nicht in den Index ein, weil beide in keiner amtlichen Skala vorkommen. CO₂ bekommt stattdessen eine eigene grobe Einordnung: Der globale Hintergrund liegt bei etwa 420 ppm, deutlich höhere Werte im Freien deuten auf eine lokale Quelle oder einen zu geschützt montierten Sensor hin.

### Passende Sensoren

Eine Ecowitt WH45 liefert PM2.5, PM10 und CO₂ und lässt sich direkt zuordnen. Gasförmige Schadstoffe misst sie nicht – NO₂, O₃ und SO₂ kommen üblicherweise aus einer Modell- oder Messnetzquelle, etwa der Open-Meteo-Luftqualität oder einer Sensor.Community-Station in der Nähe. Beide Herkünfte lassen sich mischen; es zählt nur, dass die Werte in µg/m³ vorliegen.

## Zuordnung bei einer Ecowitt WS90

| Feld | Sensor |
| --- | --- |
| Temperatur | `sensor.ecowitt_ws90_temperature` |
| Luftfeuchtigkeit | `sensor.ecowitt_ws90_humidity` |
| Luftdruck | `sensor.ecowitt_ws90_pressure` |
| Taupunkt | `sensor.ecowitt_ws90_dew_point` |
| Gefühlte Temperatur | `sensor.ecowitt_ws90_apparent_temperature` |
| Windgeschwindigkeit | `sensor.ecowitt_ws90_wind_speed` |
| Windböen | `sensor.ecowitt_ws90_gust_speed` |
| Windrichtung | `sensor.ecowitt_ws90_wind_direction` |
| Niederschlagsintensität | `sensor.ecowitt_ws90_rain_rate` |
| Niederschlagsmenge | `sensor.ecowitt_ws90_precipitation` |
| Regenmelder | `binary_sensor.ecowitt_ws90_rain_status` |
| Beleuchtungsstärke | `sensor.ecowitt_ws90_illuminance` |
| UV-Index | `sensor.ecowitt_ws90_uv_index` |

Die WS90 misst keine Sichtweite, keine Bewölkung und keine Blitze. Diese Felder bleiben leer; eine WH57 kann die Blitzanzahl liefern.

## Einheiten

Alle Sensorwerte werden intern auf °C, hPa, km/h, mm und km normiert – °F, inHg, mph, m/s, Knoten und Zoll werden erkannt und umgerechnet. Auch die Vorhersagewerte der externen Quelle werden anhand deren Anzeigeeinheiten normiert, sodass sich metrische und imperiale Quellen mischen lassen.

## Zusätzliche Attribute

Die Entität führt neben den Standardwerten:

- `temperature_bias` – aktuell angewandte Korrektur in Kelvin
- `rain_rate` – Niederschlagsintensität in mm/h
- `precipitation_today` – Niederschlagsmenge in mm
- `forecast_source` – verwendete Vorhersagequelle
- `air_quality_index`, `air_quality_level`, `dominant_pollutant` – Luftgüte, sofern konfiguriert
- die einzelnen Schadstoffwerte unter ihrem jeweiligen Namen

## Anforderungen

Home Assistant 2024.11 oder neuer.

## Lizenz

MIT
