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
SCHEDULE_TOMORROW_FILE = os.path.join(FILES_DIR, "schedule_tomorrow.json")

sys.path.insert(0, FILES_DIR)
from weather import get_forecast, analyze_day
from tapo_control import plug_on, plug_off, plug_status

SCHEDULES = {
    "full_sun": {
        "grid_off_am": "02:00",
        "grid_on_pm": "17:00",
        "grid_off_night": None,
        "description": "Full solar day. Evening grid top-up 5pm onwards, stays on overnight."
    },
    "mostly_sun": {
        "grid_off_am": "03:00",
        "grid_on_pm": "16:30",
        "grid_off_night": None,
        "description": "Good solar. Earlier top-up 4:30pm onwards, stays on overnight."
    },
    "some_sun": {
        "grid_off_am": "06:00",
        "grid_on_pm": "15:45",
        "grid_off_night": None,
        "description": "Partial solar. Grid off 6am, back on 3:45pm, stays on overnight."
    },
    "half_sun": {
        "grid_off_am": "06:00",
        "grid_on_pm": "15:45",
        "grid_off_night": None,
        "description": "Low solar. Grid on from 3:45pm through the night."
    },
    "low_sun": {
        "grid_off_am": "07:30",
        "grid_on_pm": "14:30",
        "grid_off_night": None,
        "description": "Low solar. Longer morning off-grid, grid back on from 2:30pm through the night."
    },
    "no_sun": {
        "grid_off_am": "07:30",
        "grid_on_am": "12:00",
        "grid_off_pm": "13:30",
        "grid_on_pm": "15:45",
        "grid_off_night": None,
        "description": "Minimal solar. Two off-grid windows: 7:30-12pm and 2:30-3:45pm. Grid on overnight."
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
    """Build a list of timed actions from a schedule. Supports multiple off/on windows."""
    actions = []
    # Morning window: grid_off_am -> grid_on_am (or grid_on_pm if no grid_on_am)
    if schedule.get("grid_off_am"):
        actions.append({"time": schedule["grid_off_am"], "action": "off", "reason": "Solar start"})
    if schedule.get("grid_on_am"):
        actions.append({"time": schedule["grid_on_am"], "action": "on", "reason": "Morning top-up"})
    # Afternoon window: grid_off_pm -> grid_on_pm
    if schedule.get("grid_off_pm"):
        actions.append({"time": schedule["grid_off_pm"], "action": "off", "reason": "Afternoon solar"})
    if schedule.get("grid_on_pm"):
        actions.append({"time": schedule["grid_on_pm"], "action": "on", "reason": "Evening top-up"})
    # Night battery mode
    if schedule.get("grid_off_night"):
        actions.append({"time": schedule["grid_off_night"], "action": "off", "reason": "Battery overnight"})
    # Sort by time so scheduler processes in order
    actions.sort(key=lambda x: x["time"])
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


def is_winter_mode():
    """Check if we're in winter mode (mid-May onwards)."""
    now = datetime.now(NZTZ)
    # Winter mode: May 15th onwards (or any month after May)
    return (now.month > 5) or (now.month == 5 and now.day >= 15)

def get_recommendation(day_data, tomorrow_data=None):
    level = day_data["sun_level"]
    schedule = SCHEDULES[level].copy()

    # Winter mode adjustments
    if is_winter_mode():
        # Morning: delay grid-off to avoid draining battery before solar generation
        if schedule.get("grid_off_am"):
            current_time = schedule["grid_off_am"]
            # For winter, delay morning grid-off based on sun level
            winter_morning_times = {
                "full_sun": "06:00",
                "mostly_sun": "06:30",
                "some_sun": "07:00",
                "half_sun": "07:30",
                "low_sun": "08:00",
                "no_sun": "08:00"
            }
            winter_time = winter_morning_times.get(level, "07:00")
            if current_time < winter_time:
                schedule["grid_off_am"] = winter_time
                schedule["description"] += f" (Winter mode: grid OFF delayed to {winter_time})"

        # Evening: cap grid ON to 3:45pm latest (earlier is fine)
        if schedule.get("grid_on_pm"):
            current_time = schedule["grid_on_pm"]
            if current_time > "15:45":
                schedule["grid_on_pm"] = "15:45"
                schedule["description"] += " (Winter mode: grid ON capped at 3:45pm)"
            elif current_time < "15:45":
                schedule["grid_on_pm"] = "15:45"
                schedule["description"] += " (Winter mode: grid ON from 3:45pm)"
        else:
            # If no grid_on_pm set, add it at 15:45
            schedule["grid_on_pm"] = "15:45"
            schedule["description"] += " (Winter mode: grid ON from 3:45pm)"

    # Ensure grid_off_am is not earlier than 01:15 (12:05am auto-on failsafe needs time)
    if schedule.get("grid_off_am") and schedule["grid_off_am"] < "01:15":
        schedule["grid_off_am"] = "01:15"
        schedule["description"] += " (Coast delayed to 1:15am for auto-on failsafe)"

    # If tomorrow has poor weather, disable battery overnight to charge battery for tomorrow
    if tomorrow_data:
        poor_weather_tomorrow = tomorrow_data["sun_level"] in ["no_sun", "low_sun", "half_sun"]
        if poor_weather_tomorrow and schedule.get("grid_off_night"):
            schedule["grid_off_night"] = None
            schedule["description"] += " (Battery overnight disabled due to poor weather tomorrow)"
    
    # Build timeline using the same logic as build_actions
    actions = build_actions(schedule)
    timeline = []
    for action in actions:
        if action["action"] == "off":
            timeline.append(f"{action['time']} Grid OFF ({action['reason']})")
        else:
            timeline.append(f"{action['time']} Grid ON ({action['reason']})")
    if schedule.get("grid_off_night"):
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
        rec_today = get_recommendation(today, tomorrow)
        rec_tomorrow = get_recommendation(tomorrow)

        # Write tomorrow's schedule to separate file (scheduler reads schedule.json for today only)
        tomorrow_schedule = rec_tomorrow["schedule"]
        actions = build_actions(tomorrow_schedule)
        schedule_written = {
            "date": tomorrow["date"],
            "sun_level": tomorrow["sun_level"],
            "sun_label": tomorrow["sun_label"],
            "written_at": datetime.now(NZTZ).isoformat(),
            "actions": actions
        }
        with open(SCHEDULE_TOMORROW_FILE, "w") as f:
            json.dump(schedule_written, f, indent=2)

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
        tomorrow = analyze_day(data, 1)
        today_schedule = get_recommendation(today, tomorrow)["schedule"]
        schedule_written = write_schedule(today, today_schedule)
        print(json.dumps({"status": "schedule_written", "schedule": schedule_written}, indent=2))

    elif command == "status":
        data = get_forecast()
        today = analyze_day(data, 0)
        tomorrow = analyze_day(data, 1)
        plug = await plug_status()
        rec = get_recommendation(today, tomorrow)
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
