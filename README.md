# Solar Grid Manager

Automated solar/battery/grid power switching using weather forecasts and a TP-Link Tapo P110 smart plug.

Built for a home solar setup in New Zealand - minimizes grid electricity usage by switching grid power on/off based on daily solar forecast data from the Open-Meteo API.

## How It Works

A battery system with solar panels provides primary power. A smart plug controls whether grid power supplements it. Every day at midnight, the system fetches the weather forecast, classifies the day's sun level, and writes a switching schedule. A scheduler runs every 15 minutes and flips the plug at the right times.

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│  Open-Meteo  │────▶│ grid_manager │────▶│ schedule.json│
│  Weather API │     │    .py       │     │              │
└──────────────┘     └──────────────┘     └──────┬───────┘
                                                  │
                     ┌──────────────┐     ┌───────▼───────┐
                     │  Tapo P110   │◀────│ scheduler.py  │
                     │  Smart Plug  │     │ (every 15min) │
                     └──────────────┘     └───────────────┘
```

### Daily Cycle (Good Sun Day)

| Time | Action | What Happens |
|------|--------|-------------|
| 07:45 | Grid OFF | Solar powers load + charges battery |
| 17:00 | Grid ON | Solar dies, grid tops up battery |
| 22:00 | Grid OFF | Battery coasts overnight |

### Sun Levels

The system classifies each day based on average cloud cover during daylight hours:

| Level | Cloud Cover | Grid Off Hours | Notes |
|-------|-------------|---------------|-------|
| Full Sun | 0-15% | 07:45 - 17:00 | ~9hrs off grid |
| Mostly Sun | 15-35% | 07:45 - 16:30 | ~8.5hrs off grid |
| Some Sun | 35-55% | 08:15 - 15:45 | ~7.5hrs off grid |
| Half Sun | 55-75% | 09:00 - 15:00 | ~6hrs off grid, grid on overnight |
| No Sun | 75%+ | Grid stays on | Full grid day |

## Setup

### Requirements

- Python 3.8+
- TP-Link Tapo P110 smart plug with [Third-Party Compatibility enabled](https://www.tp-link.com/us/support/faq/3281/)
- Network access from server to smart plug

### Install Dependencies

```bash
pip install requests tapo
```

### Environment Variables

```bash
export TAPO_EMAIL="your-tapo-account-email"
export TAPO_PASSWORD="your-tapo-password"
export TAPO_PLUG_IP="192.168.50.2"       # Your plug's IP (NOTE: must be TAPO_PLUG_IP, not PLUG_IP)
export TZ_OFFSET_HOURS="12"                 # UTC offset (12=NZST, 13=NZDT)
```

**Note:** Avoid special characters like `!` in the Tapo password - it causes authentication errors.

### Configure Location

Edit `weather.py` and update the coordinates for your location:

```python
LAT = -41.0242   # Your latitude
LON = 175.5280   # Your longitude
TIMEZONE = "Pacific/Auckland"
```

### Cron Jobs

Set up two cron jobs on your server:

```bash
# Write today's schedule at midnight (adjust UTC offset for your timezone)
5 12 * * * python3 /path/to/grid_manager.py schedule_today >> /tmp/solar_recommend.log 2>&1

# Run scheduler every 15 minutes
*/15 * * * * python3 /path/to/scheduler.py >> /tmp/solar_scheduler.log 2>&1
```

## Usage

```bash
# Check today's and tomorrow's forecast + write schedule
python3 grid_manager.py recommend

# Write today's schedule (first-time setup)
python3 grid_manager.py schedule_today

# Check current status
python3 grid_manager.py status

# Manual override
python3 grid_manager.py on
python3 grid_manager.py off

# View decision log
python3 grid_manager.py log

# Check weather forecast
python3 weather.py today
python3 weather.py tomorrow
python3 weather.py both

# Control plug directly
python3 tapo_control.py status
python3 tapo_control.py on
python3 tapo_control.py off
```

## Files

| Script | Purpose |
|--------|---------|
| `weather.py` | Fetches forecast from Open-Meteo API, classifies sun levels |
| `tapo_control.py` | Controls Tapo P110 smart plug (on/off/status) |
| `grid_manager.py` | Core logic - combines weather + plug control, writes schedules |
| `scheduler.py` | Reads schedule.json, executes plug switches every 15 min |

| Data File | Purpose |
|-----------|---------|
| `schedule.json` | Today's switching schedule |
| `grid_log.json` | History of recommendations (last 30) |
| `scheduler_log.json` | History of plug switches (last 100) |

## Tech Stack

- **Python 3** - async/await for Tapo API
- **Open-Meteo API** - free weather forecast, no API key needed
- **tapo** - Python library for TP-Link Tapo smart devices
- **cron** - system scheduler for automation
- **JSON** - state management and logging

## Customisation

- **Schedules**: Edit the `SCHEDULES` dict in `grid_manager.py` to adjust switching times
- **Sun levels**: Edit `SUN_LEVELS` in `weather.py` to change cloud cover thresholds
- **Timezone**: Set `TZ_OFFSET_HOURS` env var (12 for NZST, 13 for NZDT)
- **Location**: Update `LAT`/`LON` in `weather.py`

## AI Agent Integration (OpenClaw)

This project is integrated with [OpenClaw](https://github.com/nicepkg/openclaw) as the "Sunny" agent (solar-grid-manager) using Model Context Protocol (MCP) for structured tool access.

### MCP Server Setup

The scripts are exposed as MCP tools in `/home/node/.openclaw/workspace-solar-grid-manager/files/sunny_mcp.py`:

- `sunny-tools__weather(when: today|tomorrow|both)` - Weather forecast
- `sunny-tools__plug_control(action: status|on|off)` - Tapo plug control
- `sunny-tools__grid_manager(action: recommend|status|schedule_today|on|off|log)` - Grid management

### OpenClaw Configuration

**MCP Server Registration** (`/home/node/.openclaw/openclaw.json`):
```json
{
  "mcp": {
    "servers": {
      "sunny-tools": {
        "command": "python3",
        "args": ["/home/node/.openclaw/workspace-solar-grid-manager/files/sunny_mcp.py"],
        "env": {
          "TAPO_EMAIL": "${TAPO_EMAIL}",
          "TAPO_PASSWORD": "${TAPO_PASSWORD}"
        }
      }
    }
  }
}
```

**Agent Configuration**:
- `tools.profile: full` (required to expose MCP tools)
- `model: contentcompass/qwen2.5-14b-instruct` (local GPU model)

### Usage via Chat

- Ask Sunny about today's forecast, current plug status, or override the schedule conversationally
- Manual grid on/off without SSH access
- Status checks and switching activity summaries

See `/media/hams/Western/Repos/network-docs/openclaw/MCP-GUIDE.md` for complete MCP setup documentation.

## Author

[unitywebnz](https://github.com/unitywebnz)

## License

MIT
