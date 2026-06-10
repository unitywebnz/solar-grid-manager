#!/usr/bin/env python3
"""Scheduler - reads schedule.json and flips the plug at the right times."""
import os
import sys
import json
import asyncio
from datetime import datetime, timezone, timedelta

# NZ timezone (NZST = UTC+12, NZDT = UTC+13)
# Update to hours=13 when daylight saving starts
NZTZ = timezone(timedelta(hours=int(os.environ.get("TZ_OFFSET_HOURS", 12))))

# Directory for data files
FILES_DIR = os.environ.get("SOLAR_FILES_DIR", os.path.dirname(os.path.abspath(__file__)))
SCHEDULE_FILE = os.path.join(FILES_DIR, "schedule.json")
LOG_FILE = os.path.join(FILES_DIR, "scheduler_log.json")

sys.path.insert(0, FILES_DIR)
from tapo_control import plug_on, plug_off, plug_status
from comprehensive_logger import log_grid_state_change


def load_schedule():
    try:
        with open(SCHEDULE_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def load_log():
    try:
        with open(LOG_FILE, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_log(entries):
    with open(LOG_FILE, "w") as f:
        json.dump(entries[-100:], f, indent=2)


async def run():
    now = datetime.now(NZTZ)
    current_time = now.strftime("%H:%M")
    current_date = now.strftime("%Y-%m-%d")

    schedule = load_schedule()
    if not schedule:
        print(json.dumps({"status": "no_schedule", "message": "No schedule.json found. Run grid_manager.py recommend first."}))
        return

    # Check schedule is for today
    if schedule.get("date") != current_date:
        print(json.dumps({"status": "stale_schedule", "message": f"Schedule is for {schedule.get('date')}, not today ({current_date}). Run grid_manager.py recommend."}))
        return

    log = load_log()
    actions = schedule.get("actions", [])

    # Find the most recent action that should have happened by now
    target_action = None
    for action in actions:
        if action["time"] <= current_time:
            target_action = action

    if not target_action:
        print(json.dumps({"status": "waiting", "message": f"No actions due yet. Next: {actions[0]['time'] if actions else 'none'}", "current_time": current_time}))
        return

    # Check if we already executed this action today
    already_done = False
    for entry in log:
        if (entry.get("date") == current_date and
            entry.get("time") == target_action["time"] and
            entry.get("action") == target_action["action"]):
            already_done = True
            break

    if already_done:
        print(json.dumps({"status": "already_done", "action": target_action["action"], "time": target_action["time"], "current_time": current_time}))
        return

    # Don't execute actions that are more than 5 minutes past due
    # (prevents stale schedule rewrites from triggering old actions hours late)
    action_time = datetime.strptime(target_action["time"], "%H:%M").replace(
        year=now.year, month=now.month, day=now.day, tzinfo=NZTZ
    )
    minutes_past = (now - action_time).total_seconds() / 60
    if minutes_past > 5:
        print(json.dumps({"status": "skipped", "action": target_action["action"], "time": target_action["time"], "reason": f"Action is {minutes_past:.0f} minutes past due, skipping", "current_time": current_time}))
        return

    # Check actual plug state before executing — don't flip if already in target state
    current_plug = await plug_status()
    plug_state = current_plug.get("status", "unknown")
    if target_action["action"] == plug_state:
        print(json.dumps({"status": "skipped", "action": target_action["action"], "time": target_action["time"], "reason": f"Plug already {plug_state}, no change needed", "current_time": current_time}))
        return

    # Execute the action
    if target_action["action"] == "on":
        result = await plug_on()
    elif target_action["action"] == "off":
        result = await plug_off()
    else:
        print(json.dumps({"status": "error", "message": f"Unknown action: {target_action['action']}"}))
        return

    # Log it
    log_entry = {
        "date": current_date,
        "time": target_action["time"],
        "action": target_action["action"],
        "reason": target_action.get("reason", ""),
        "executed_at": now.isoformat(),
        "result": result
    }
    log.append(log_entry)
    save_log(log)
    
    # Also log to comprehensive log for dashboard DB integration
    await log_grid_state_change(
        target_action["action"],
        target_action.get("reason", ""),
        schedule
    )

    print(json.dumps({"status": "executed", "entry": log_entry}, indent=2))


if __name__ == "__main__":
    asyncio.run(run())
