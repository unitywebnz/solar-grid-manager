#!/usr/bin/env python3
"""Control TP-Link Tapo P110 smart plug (grid power)."""
import os
import sys
import json
import asyncio

# Credentials from environment variables - never hardcode
TAPO_EMAIL = os.environ.get("TAPO_EMAIL")
TAPO_PASSWORD = os.environ.get("TAPO_PASSWORD")
# Smart plug IP - update for your network
PLUG_IP = os.environ.get("TAPO_PLUG_IP", "192.168.40.196")

async def get_plug():
    from tapo import ApiClient
    client = ApiClient(TAPO_EMAIL, TAPO_PASSWORD)
    device = await client.p110(PLUG_IP)
    return device

async def plug_on():
    device = await get_plug()
    await device.on()
    return {"status": "on", "action": "Grid power turned ON"}

async def plug_off():
    device = await get_plug()
    await device.off()
    return {"status": "off", "action": "Grid power turned OFF"}

async def plug_status():
    device = await get_plug()
    info = await device.get_device_info()
    energy = await device.get_energy_usage()
    return {
        "status": "on" if info.device_on else "off",
        "device_name": info.nickname,
        "signal_level": info.signal_level,
        "current_power_w": energy.current_power / 1000,
        "today_energy_wh": energy.today_energy,
        "month_energy_wh": energy.month_energy,
    }

async def main():
    if not TAPO_EMAIL or not TAPO_PASSWORD:
        print(json.dumps({"error": "TAPO_EMAIL and TAPO_PASSWORD env vars required"}))
        sys.exit(1)

    command = sys.argv[1] if len(sys.argv) > 1 else "status"

    if command == "on":
        result = await plug_on()
    elif command == "off":
        result = await plug_off()
    elif command == "status":
        result = await plug_status()
    else:
        result = {"error": "Usage: tapo_control.py [on|off|status]"}

    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    asyncio.run(main())
