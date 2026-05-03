#!/usr/bin/env python3
"""Solar grid manager - decides when to switch grid on/off based on weather."""
import os
import sys
import json
import asyncio
from datetime import datetime, timezone, timedelta

# NZ timezone (NZST = UTC+12, NZDT = UTC+13)
# Update to hours=13 when daylight saving starts
NZTZ = timezone(timedelta(hours=int(os.environ.get("TZ_OFFSET_HOURS", 12))))

# Directory for data files (schedule.json, grid_log.json)
FILES_DIR = os.environ.get("SOLAR_FILES_DIR", os.path.dirname(os.path.abspath(__file__)))
LOG_FILE = os.path.join(FILES_DIR, "grid_log.json")
SCHEDULE_FILE = os.path.join(FILES_DIR, "schedule.json")

sys.path.insert(0, FILES_DIR)
from weather import get_forecast, analyze_day
from tapo_control import plug_on, plug_off, plug_status

SCHEDULES = {
    "full_sun": {
        "grid_off_am": "07:45",
        "grid_on_pm": "17:00",
        "grid_off_night": "22:00",
        "description": "Full solar day. Evening grid top-up 5-10pm, then battery overnight."
    },
    "mostly_sun": {
        "grid_off_am": "07:45",
        "grid_on_pm": "16:30",
        "grid_off_night": "22:00",
        "description": "Good solar. Earlier top-up 4:30-10pm, then battery overnight."
    },
    "some_sun": {
        "grid_off_am": "08:15",
        "grid_on_pm": "15:45",
        "grid_off_night": "23:00",
        "description": "Partial solar. Grid top-up 3:45-11pm, short battery overnight."
    },
    "half_sun": {
        "grid_off_am": "09:00",
        "grid_on_pm": "15:00",
        "grid_off_night": None,
        "description": "Low solar. Grid on from 3pm through the night."
    },
    "no_sun": {
        "grid_off_am": None,
        "grid_on_pm": None,
        "grid_off_night": None,
        "description": "No solar expected. Grid stays on all day and night."
    },
}


def load_log():
    try:
        with open(LOG_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_log(entries):
    with open(LOG_FILE, "w") as f:
        json.dump(entries[-30:], f, indent=2)


def build_actions(schedule):
    """Build a list of timed actions from a schedule."""
    actions = []
    if schedule["grid_off_am"]:
        actions.append({"time": schedule["grid_off_am"], "action": "off", "reason": "Solar start"})
    if schedule["grid_on_pm"]:
        actions.append({"time": schedule["grid_on_pm"], "action": "on", "reason": "Evening top-up"})
    if schedule["grid_off_night"]:
        actions.append({"time": schedule["grid_off_night"], "action": "off", "reason": "Battery overnight"})
    return actions


def write_schedule(day_data, schedule):
    """Write today's schedule.json for the scheduler to execute."""
    actions = build_actions(schedule)
    schedule_data = {
        "date": day_data["date"],
        "sun_level": day_data["sun_level"],
        "sun_label": day_data["sun_label"],
        "written_at": datetime.now(NZTZ).isoformat(),
        "actions": actions
    }
    with open(SCHEDULE_FILE, "w") as f:
        json.dump(schedule_data, f, indent=2)
    return schedule_data


def get_recommendation(day_data):
    level = day_data["sun_level"]
    schedule = SCHEDULES[level]
    timeline = []
    if schedule["grid_off_am"]:
        timeline.append(f"{schedule['grid_off_am']} Grid OFF (solar)")
    if schedule["grid_on_pm"]:
        timeline.append(f"{schedule['grid_on_pm']} Grid ON (top-up battery)")
    if schedule["grid_off_night"]:
        timeline.append(f"{schedule['grid_off_night']} Grid OFF (battery overnight)")
        timeline.append("~07:45 next day Grid OFF continues until solar kicks in")
    if not timeline:
        timeline.append("Grid stays ON all day and night")
    return {
        "date": day_data["date"],
        "sun_level": level,
        "sun_label": day_data["sun_label"],
        "avg_cloud_cover": day_data["avg_cloud_cover"],
        "sunshine_hours": day_data["sunshine_hours"],
        "schedule": schedule,
        "timeline": timeline,
        "summary": f"{day_data['sun_label']} ({day_data['avg_cloud_cover']}% cloud) - {schedule['description']}"
    }


async def execute_action(action):
    if action == "on":
        return await plug_on()
    elif action == "off":
        return await plug_off()
    else:
        return await plug_status()


async def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "recommend"
    if command == "recommend":
        data = get_forecast()
        today = analyze_day(data, 0)
        tomorrow = analyze_day(data, 1)
        rec_today = get_recommendation(today)
        rec_tomorrow = get_recommendation(tomorrow)

        # Write tomorrow's schedule for the scheduler
        tomorrow_schedule = SCHEDULES[tomorrow["sun_level"]]
        schedule_written = write_schedule(tomorrow, tomorrow_schedule)

        output = {
            "checked_at": datetime.now(NZTZ).isoformat(),
            "today": rec_today,
            "tomorrow": rec_tomorrow,
            "schedule_written": schedule_written,
        }

        log = load_log()
        log.append({"timestamp": output["checked_at"], "recommendation": rec_tomorrow})
        save_log(log)

        print(json.dumps(output, indent=2))

    elif command == "schedule_today":
        # Write TODAY's schedule (use for first-time setup or manual override)
        data = get_forecast()
        today = analyze_day(data, 0)
        today_schedule = SCHEDULES[today["sun_level"]]
        schedule_written = write_schedule(today, today_schedule)
        print(json.dumps({"status": "schedule_written", "schedule": schedule_written}, indent=2))

    elif command == "status":
        data = get_forecast()
        today = analyze_day(data, 0)
        plug = await plug_status()
        rec = get_recommendation(today)
        # Show current schedule file too
        try:
            with open(SCHEDULE_FILE, "r") as f:
                current_schedule = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            current_schedule = None
        print(json.dumps({"plug": plug, "today_weather": rec, "active_schedule": current_schedule}, indent=2))

    elif command == "on":
        result = await execute_action("on")
        print(json.dumps(result, indent=2))

    elif command == "off":
        result = await execute_action("off")
        print(json.dumps(result, indent=2))

    elif command == "log":
        log = load_log()
        print(json.dumps(log, indent=2))

    else:
        print(json.dumps({"error": "Usage: grid_manager.py [recommend|schedule_today|status|on|off|log]"}))


if __name__ == "__main__":
    asyncio.run(main())
