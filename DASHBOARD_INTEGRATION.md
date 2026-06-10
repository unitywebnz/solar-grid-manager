# Solar Grid Manager - Dashboard Integration Guide

## Log File Location

**Container:** openclaw  
**File path:** `/home/node/.openclaw/workspace-solar-grid-manager/files/comprehensive_log.json`

**Access command:**
```bash
docker exec openclaw cat /home/node/.openclaw/workspace-solar-grid-manager/files/comprehensive_log.json
```

## Log Format

The log contains an array of JSON entries. Two event types are logged:

### 1. `grid_state_change` Events
Triggered automatically when the scheduler executes a grid ON/OFF action.

```json
{
  "timestamp": "2026-05-13T09:25:51.343878+12:00",
  "date": "2026-05-13",
  "time": "09:25",
  "event_type": "grid_state_change",
  "grid_action": "on|off",
  "reason": "Solar start|Morning top-up|Evening top-up|Battery overnight",
  "plug_status": {
    "status": "on|off",
    "current_power_w": 1006.607,
    "today_energy_wh": 28,
    "month_energy_wh": 63289
  },
  "weather": {
    "sun_level": "no_sun|mostly_sun|some_sun|half_sun|low_sun|full_sun",
    "sun_label": "No Sun|Mostly Sun|Some Sun|Half Sun|Low Sun|Full Sun",
    "avg_cloud_cover": 90.7,
    "sunshine_hours": 1.9,
    "forecast_date": "2026-05-13"
  },
  "schedule": {
    "date": "2026-05-13",
    "sun_level": "no_sun",
    "sun_label": "No Sun",
    "actions": [...]
  }
}
```

### 2. `hourly_snapshot` Events
Triggered by cron job to capture state regardless of grid changes.

```json
{
  "timestamp": "2026-05-13T09:25:51.343878+12:00",
  "date": "2026-05-13",
  "time": "09:25",
  "event_type": "hourly_snapshot",
  "plug_status": {
    "status": "on|off",
    "current_power_w": 1006.607,
    "today_energy_wh": 28,
    "month_energy_wh": 63289
  },
  "weather": {
    "sun_level": "no_sun",
    "sun_label": "No Sun",
    "avg_cloud_cover": 90.7,
    "sunshine_hours": 1.9,
    "forecast_date": "2026-05-13"
  }
}
```

## Database Schema Recommendations

```sql
CREATE TABLE solar_grid_events (
  id SERIAL PRIMARY KEY,
  timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
  date DATE NOT NULL,
  time TIME NOT NULL,
  event_type VARCHAR(50) NOT NULL,
  grid_action VARCHAR(10),
  reason VARCHAR(100),
  plug_status JSONB,
  weather JSONB,
  schedule JSONB,
  created_at TIMESTAMP DEFAULT NOW(),
  UNIQUE(timestamp)
);

CREATE INDEX idx_solar_events_timestamp ON solar_grid_events(timestamp);
CREATE INDEX idx_solar_events_date ON solar_grid_events(date);
CREATE INDEX idx_solar_events_type ON solar_grid_events(event_type);
```

## Pull Strategy

### Recommended Frequency
- **Pull interval:** Every 5-15 minutes
- **Retention:** Log auto-trims to last 1000 entries
- **Duplicate handling:** Check `timestamp` field for uniqueness

### Sample Python Script

```python
import json
import subprocess
import psycopg2

def pull_logs():
    # Get logs from container
    result = subprocess.run(
        ["docker", "exec", "openclaw", "cat", 
         "/home/node/.openclaw/workspace-solar-grid-manager/files/comprehensive_log.json"],
        capture_output=True,
        text=True
    )
    
    logs = json.loads(result.stdout)
    
    # Insert into database
    conn = psycopg2.connect("your-db-connection-string")
    cursor = conn.cursor()
    
    for entry in logs:
        cursor.execute("""
            INSERT INTO solar_grid_events 
            (timestamp, date, time, event_type, grid_action, reason, plug_status, weather, schedule)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (timestamp) DO NOTHING
        """, (
            entry['timestamp'],
            entry['date'],
            entry['time'],
            entry['event_type'],
            entry.get('grid_action'),
            entry.get('reason'),
            json.dumps(entry.get('plug_status')),
            json.dumps(entry.get('weather')),
            json.dumps(entry.get('schedule'))
        ))
    
    conn.commit()
    conn.close()
```

## Cron Job Setup (Optional)

To enable hourly snapshots, add to the host's crontab:

```bash
# Edit crontab
crontab -e

# Add this line (runs at minute 0 of every hour)
0 * * * * docker exec openclaw python3 /home/node/.openclaw/workspace-solar-grid-manager/files/comprehensive_logger.py hourly
```

## Key Metrics to Track

1. **Energy Usage:**
   - `plug_status.current_power_w` - Current power draw (W)
   - `plug_status.today_energy_wh` - Today's total energy (Wh)
   - `plug_status.month_energy_wh` - Month's total energy (Wh)

2. **Grid State:**
   - `grid_action` - ON/OFF state changes
   - `reason` - Why the state changed
   - Track uptime/downtime patterns

3. **Weather Correlation:**
   - `weather.sun_level` - Sun classification
   - `weather.avg_cloud_cover` - Cloud percentage
   - `weather.sunshine_hours` - Expected sunshine duration
   - Compare actual energy usage vs expected based on weather

4. **Schedule Compliance:**
   - Compare `schedule` actions vs actual `grid_state_change` events
   - Identify missed or delayed actions
