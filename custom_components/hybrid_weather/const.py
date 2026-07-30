"""Konstanten für Hybrid Weather."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "hybrid_weather"

# --- Basis -----------------------------------------------------------------
CONF_NAME: Final = "name"
CONF_FORECAST_SOURCE: Final = "forecast_source"
CONF_UPDATE_INTERVAL: Final = "update_interval"

# --- Lokale Sensoren -------------------------------------------------------
CONF_TEMPERATURE: Final = "temperature"
CONF_HUMIDITY: Final = "humidity"
CONF_PRESSURE: Final = "pressure"
CONF_DEW_POINT: Final = "dew_point"
CONF_APPARENT_TEMPERATURE: Final = "apparent_temperature"
CONF_WIND_SPEED: Final = "wind_speed"
CONF_WIND_GUST: Final = "wind_gust"
CONF_WIND_BEARING: Final = "wind_bearing"
CONF_RAIN_RATE: Final = "rain_rate"
CONF_PRECIPITATION: Final = "precipitation"
CONF_RAIN_BINARY: Final = "rain_binary"
CONF_ILLUMINANCE: Final = "illuminance"
CONF_UV_INDEX: Final = "uv_index"
CONF_VISIBILITY: Final = "visibility"
CONF_CLOUD_COVERAGE: Final = "cloud_coverage"
CONF_LIGHTNING: Final = "lightning"

# --- Luftqualität ----------------------------------------------------------
CONF_PM25: Final = "pm25"
CONF_PM10: Final = "pm10"
CONF_PM1: Final = "pm1"
CONF_NO2: Final = "no2"
CONF_O3: Final = "o3"
CONF_SO2: Final = "so2"
CONF_CO: Final = "co"
CONF_CO2: Final = "co2"
CONF_VOC: Final = "voc"
CONF_AQI_SCALE: Final = "aqi_scale"

AIR_QUALITY_KEYS: Final = (
    CONF_PM25,
    CONF_PM10,
    CONF_PM1,
    CONF_NO2,
    CONF_O3,
    CONF_SO2,
    CONF_CO,
    CONF_CO2,
    CONF_VOC,
)

SENSOR_KEYS: Final = (
    CONF_TEMPERATURE,
    CONF_HUMIDITY,
    CONF_PRESSURE,
    CONF_DEW_POINT,
    CONF_APPARENT_TEMPERATURE,
    CONF_WIND_SPEED,
    CONF_WIND_GUST,
    CONF_WIND_BEARING,
    CONF_RAIN_RATE,
    CONF_PRECIPITATION,
    CONF_RAIN_BINARY,
    CONF_ILLUMINANCE,
    CONF_UV_INDEX,
    CONF_VISIBILITY,
    CONF_CLOUD_COVERAGE,
    CONF_LIGHTNING,
) + AIR_QUALITY_KEYS

# --- Logik -----------------------------------------------------------------
CONF_CONDITION_MODE: Final = "condition_mode"
CONF_CONDITION_SENSOR: Final = "condition_sensor"
CONF_NOWCAST_SENSOR: Final = "nowcast_sensor"
CONF_NOWCAST_HOURS: Final = "nowcast_hours"
CONF_MIDCAST_SENSOR: Final = "midcast_sensor"
CONF_MIDCAST_HOURS: Final = "midcast_hours"
CONF_TEMP_BIAS: Final = "temp_bias"
CONF_BIAS_HOURS: Final = "bias_hours"
CONF_BIAS_MAX: Final = "bias_max"

MODE_LOCAL: Final = "local"
MODE_SOURCE: Final = "source"
MODE_SENSOR: Final = "sensor"
CONDITION_MODES: Final = [MODE_LOCAL, MODE_SOURCE, MODE_SENSOR]

# --- Defaults --------------------------------------------------------------
DEFAULT_NAME: Final = "Hybrid Weather"
DEFAULT_UPDATE_INTERVAL: Final = 5
DEFAULT_NOWCAST_HOURS: Final = 6
DEFAULT_MIDCAST_HOURS: Final = 24
DEFAULT_BIAS_HOURS: Final = 6
DEFAULT_BIAS_MAX: Final = 5.0
DEFAULT_AQI_SCALE: Final = "uba"
AQI_SCALES: Final = ["uba", "eaqi"]

# --- Schwellwerte der Condition-Erkennung ----------------------------------
# Verhältnis gemessener zu theoretischer Clear-Sky-Einstrahlung
RATIO_SUNNY: Final = 0.80
RATIO_PARTLY: Final = 0.45
# Sonnenhöhe in Grad, ab der es als Nacht gilt
NIGHT_ELEVATION: Final = -6.0
# Umrechnung Beleuchtungsstärke (lx) -> Globalstrahlung (W/m2), Ecowitt-Faktor
LUX_PER_WM2: Final = 126.7
# Niederschlagsintensität in mm/h
RAIN_LIGHT: Final = 0.1
RAIN_HEAVY: Final = 4.0
# Böen in km/h
GUST_WINDY: Final = 60.0
GUST_WINDY_VARIANT: Final = 85.0
# Nebel
FOG_HUMIDITY: Final = 97.0
FOG_SPREAD: Final = 0.6
