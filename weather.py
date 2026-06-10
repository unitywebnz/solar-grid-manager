#!/usr/bin/env python3
"""Weather forecast using Open-Meteo API (free, no key needed)."""
import sys
import json
import requests
from datetime import datetime, timedelta

# Location config - update for your location
LAT = -41.0242
LON = 175.5280
TIMEZONE = "Pacific/Auckland"
BASE_URL = "https://api.open-meteo.com/v1/forecast"

SUN_LEVELS = [
    {"name": "full_sun",    "label": "Full Sun",    "max_cloud": 15},
    {"name": "mostly_sun",  "label": "Mostly Sun",  "max_cloud": 35},
    {"name": "some_sun",    "label": "Some Sun",    "max_cloud": 55},
    {"name": "half_sun",    "label": "Half Sun",    "max_cloud": 75},
    {"name": "low_sun",     "label": "Low Sun",     "max_cloud": 82},
    {"name": "no_sun",      "label": "No Sun",      "max_cloud": 100},
]

def get_forecast(days=2):
    import time
    params = {
        "latitude": LAT,
        "longitude": LON,
        "timezone": TIMEZONE,
        "daily": "sunrise,sunset,sunshine_duration,shortwave_radiation_sum",
        "hourly": "cloud_cover,direct_radiation",
        "forecast_days": days,
    }
    last_err = None
    for attempt in range(3):
        try:
            resp = requests.get(BASE_URL, params=params, timeout=15)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            last_err = e
            if attempt < 2:
                time.sleep(5)
    raise last_err

def classify_sun_level(avg_cloud_cover):
    for level in SUN_LEVELS:
        if avg_cloud_cover <= level["max_cloud"]:
            return level
    return SUN_LEVELS[-1]

def analyze_day(data, day_index=0):
    daily = data["daily"]
    hourly = data["hourly"]

    date_str = daily["time"][day_index]
    sunrise = daily["sunrise"][day_index]
    sunset = daily["sunset"][day_index]
    sunshine_hrs = round(daily["sunshine_duration"][day_index] / 3600, 1)
    radiation = daily["shortwave_radiation_sum"][day_index]

    # Get hourly cloud cover for daylight hours (7am-5pm)
    day_start = day_index * 24 + 7
    day_end = day_index * 24 + 17
    cloud_hours = hourly["cloud_cover"][day_start:day_end]
    radiation_hours = hourly["direct_radiation"][day_start:day_end]

    avg_cloud = sum(cloud_hours) / len(cloud_hours) if cloud_hours else 100
    avg_radiation = sum(radiation_hours) / len(radiation_hours) if radiation_hours else 0

    sun_level = classify_sun_level(avg_cloud)

    return {
        "date": date_str,
        "sunrise": sunrise,
        "sunset": sunset,
        "sunshine_hours": sunshine_hrs,
        "radiation_sum": radiation,
        "avg_cloud_cover": round(avg_cloud, 1),
        "avg_direct_radiation": round(avg_radiation, 1),
        "sun_level": sun_level["name"],
        "sun_label": sun_level["label"],
        "hourly_cloud": cloud_hours,
    }

if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "tomorrow"

    data = get_forecast()

    if command == "today":
        result = analyze_day(data, 0)
    elif command == "tomorrow":
        result = analyze_day(data, 1)
    elif command == "both":
        result = {
            "today": analyze_day(data, 0),
            "tomorrow": analyze_day(data, 1),
        }
    else:
        result = {"error": "Usage: weather.py [today|tomorrow|both]"}

    print(json.dumps(result, indent=2))
