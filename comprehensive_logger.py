#!/usr/bin/env python3
"""Comprehensive logger for solar grid manager - captures all data for dashboard DB integration."""
import os
import sys
import json
import asyncio
from datetime import datetime, timezone, timedelta

# NZ timezone
NZTZ = timezone(timedelta(hours=int(os.environ.get("TZ_OFFSET_HOURS", 12))))

FILES_DIR = os.environ.get("SOLAR_FILES_DIR", os.path.dirname(os.path.abspath(__file__)))
COMPREHENSIVE_LOG_FILE = os.path.join(FILES_DIR, "comprehensive_log.json")

sys.path.insert(0, FILES_DIR)
from tapo_control import plug_status
from weather import get_forecast, analyze_day


def load_comprehensive_log():
    """Load comprehensive log."""
    try:
        with open(COMPREHENSIVE_LOG_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_comprehensive_log(entries):
    """Save comprehensive log (keep last 1000 entries)."""
    with open(COMPREHENSIVE_LOG_FILE, "w") as f:
        json.dump(entries[-1000:], f, indent=2)


async def log_grid_state_change(action, reason, schedule_data=None):
    """Log a grid state change with all relevant context."""
    now = datetime.now(NZTZ)
    current_date = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")
    
    # Get current plug status
    plug_info = await plug_status()
    
    # Get weather data
    weather_data = None
    try:
        forecast = get_forecast(days=2)
        today_weather = analyze_day(forecast, 0)
        weather_data = {
            "sun_level": today_weather.get("sun_level"),
            "sun_label": today_weather.get("sun_label"),
            "avg_cloud_cover": today_weather.get("avg_cloud_cover"),
            "sunshine_hours": today_weather.get("sunshine_hours"),
            "forecast_date": today_weather.get("date")
        }
    except Exception as e:
        print(f"Warning: Could not fetch weather data: {e}")
    
    # Build comprehensive log entry
    log_entry = {
        "timestamp": now.isoformat(),
        "date": current_date,
        "time": current_time,
        "event_type": "grid_state_change",
        "grid_action": action,
        "reason": reason,
        "plug_status": {
            "status": plug_info.get("status"),
            "current_power_w": plug_info.get("current_power_w"),
            "today_energy_wh": plug_info.get("today_energy_wh"),
            "month_energy_wh": plug_info.get("month_energy_wh")
        },
        "weather": weather_data,
        "schedule": schedule_data
    }
    
    # Save to log
    log = load_comprehensive_log()
    log.append(log_entry)
    save_comprehensive_log(log)
    
    print(json.dumps({"status": "logged", "entry": log_entry}, indent=2))
    return log_entry


async def log_snapshot():
    """Log periodic snapshot of current state (called by cron)."""
    now = datetime.now(NZTZ)
    current_date = now.strftime("%Y-%m-%d")
    current_time = now.strftime("%H:%M")

    # Get current plug status
    plug_info = await plug_status()

    # Get weather data
    weather_data = None
    try:
        forecast = get_forecast(days=2)
        today_weather = analyze_day(forecast, 0)
        weather_data = {
            "sun_level": today_weather.get("sun_level"),
            "sun_label": today_weather.get("sun_label"),
            "avg_cloud_cover": today_weather.get("avg_cloud_cover"),
            "sunshine_hours": today_weather.get("sunshine_hours"),
            "forecast_date": today_weather.get("date")
        }
    except Exception as e:
        print(f"Warning: Could not fetch weather data: {e}")

    # Build snapshot entry
    log_entry = {
        "timestamp": now.isoformat(),
        "date": current_date,
        "time": current_time,
        "event_type": "snapshot",
        "plug_status": {
            "status": plug_info.get("status"),
            "current_power_w": plug_info.get("current_power_w"),
            "today_energy_wh": plug_info.get("today_energy_wh"),
            "month_energy_wh": plug_info.get("month_energy_wh")
        },
        "weather": weather_data
    }

    # Save to log
    log = load_comprehensive_log()
    log.append(log_entry)
    save_comprehensive_log(log)

    print(json.dumps({"status": "logged_snapshot", "entry": log_entry}, indent=2))
    return log_entry


async def main():
    if len(sys.argv) > 1:
        command = sys.argv[1]

        if command == "grid_change":
            action = sys.argv[2] if len(sys.argv) > 2 else "unknown"
            reason = sys.argv[3] if len(sys.argv) > 3 else ""
            schedule_data = json.loads(sys.argv[4]) if len(sys.argv) > 4 else None
            await log_grid_state_change(action, reason, schedule_data)
        elif command == "snapshot":
            await log_snapshot()
        else:
            print(json.dumps({"error": f"Unknown command: {command}"}))
    else:
        print(json.dumps({"error": "Usage: comprehensive_logger.py [grid_change|snapshot] [args...]"}))


if __name__ == "__main__":
    asyncio.run(main())
