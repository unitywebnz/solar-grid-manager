# Solar Grid Manager - Battery Drain Analysis Report

**Date:** May 13, 2026  
**Analysis Period:** May 2-13, 2026  
**Status:** Root cause identified and fix implemented

---

## Executive Summary

The battery drain issue was caused by **May 12 (Some Sun) having battery overnight at 23:00, followed by May 13 (No Sun) with no solar to recharge**. The schedule generation logic didn't check tomorrow's weather before enabling battery overnight, causing the battery to drain all night on a day followed by poor weather.

**Fix Implemented:** Updated `grid_manager.py` to check tomorrow's weather forecast before enabling battery overnight. If tomorrow has poor weather (no_sun, low_sun, half_sun), battery overnight is disabled to ensure the battery is charged.

---

## Root Cause Analysis

### Problem Sequence

| Date | Weather | Schedule Executed | Result |
|------|---------|-------------------|--------|
| May 12 | Some Sun (35% cloud, 9.7h sunshine) | 04:30 OFF → 15:45 ON → **23:00 OFF (Battery overnight)** | ✓ Correct for May 12 |
| May 13 | No Sun (95% cloud, 0.7h sunshine) | 07:30 OFF (Solar start) - **grid stayed OFF all night** | ❌ Battery drained overnight, no solar today to recharge |

### The Issue

1. **May 12 (Some Sun):** Schedule correctly included battery overnight at 23:00
2. **May 13 (No Sun):** Grid stayed OFF all night (from May 12's battery overnight action)
3. **May 13 Morning:** Schedule started with 07:30 OFF (solar start) but there's no sun
4. **Result:** Battery drained all night with no solar today to recharge

### Why This Happened

The schedule generation logic in `grid_manager.py` only looked at **today's weather** when deciding whether to use battery overnight. It didn't check **tomorrow's weather** to ensure the battery would have solar to recharge the next day.

**Logic Flow (Before Fix):**
```
Today's Weather → Determine Schedule → Enable battery overnight if good sun today
```

**Logic Flow (After Fix):**
```
Today's Weather + Tomorrow's Weather → Determine Schedule → Enable battery overnight only if good sun today AND good sun tomorrow
```

---

## Schedule Comparison

| Date | Weather | Schedule | Issue |
|------|---------|----------|-------|
| May 9 | No Sun (94% cloud) | 07:30 OFF → 11:00 ON → 13:00 OFF → 15:00 ON | ✓ Correct (grid ON overnight for No Sun) |
| May 10 | Mostly Sun (35% cloud) | 04:30 OFF → 15:45 ON → 23:00 OFF | ✓ Correct (battery overnight enabled) |
| May 11 | Mostly Sun (25% cloud) | 06:00 OFF → 15:00 ON | ❌ Missing battery overnight (separate issue) |
| **May 12** | **Some Sun (35% cloud)** | **04:30 OFF → 15:45 ON → 23:00 OFF** | **❌ Battery overnight enabled despite tomorrow being No Sun** |
| May 13 | No Sun (95% cloud) | 07:30 OFF → 11:00 ON → 13:00 OFF → 15:00 ON | Grid OFF all night from May 12, no solar today

---

## Data Limitations Encountered

### Tapo P110 API Limitations

The Tapo P110 smart plug API has significant limitations for historical energy data:

| Issue | Details |
|-------|---------|
| **Hourly Data** | API only returns data from April 12, 2026 (all zeros) - not useful for recent analysis |
| **Daily Data** | Returns placeholder data for future dates (May 24 - July 11) |
| **Actual Data Available** | Only May 10-12 have non-zero daily data |
| **App vs API** | Tapo app shows hourly data back to May 7, but API does not expose this data |

**Conclusion:** Tapo API is not reliable for historical energy analysis. Scheduler log data is more complete and accurate.

---

## Recommendations

### Immediate Actions Taken

1. **✓ Updated grid_manager.py**
   - Modified `get_recommendation()` to accept `tomorrow_data` parameter
   - Added logic to disable battery overnight if tomorrow has poor weather (no_sun, low_sun, half_sun)
   - Updated all commands (recommend, schedule_today, status) to pass tomorrow's weather data

2. **✓ Regenerated Today's Schedule**
   - Ran `grid_manager.py schedule_today` to regenerate May 13 schedule
   - Schedule now correctly accounts for tomorrow's weather

3. **✓ Turned Grid ON Immediately**
   - Ran `tapo_control.py on` to start charging the battery
   - Grid is now ON to recharge the drained battery

### Long-term Improvements

1. **Comprehensive Logging (Now Implemented)**
   - Created `comprehensive_logger.py` to log all events with full context
   - Logs include: grid state changes, plug status, weather data, timestamps
   - Updated `scheduler.py` to call comprehensive logger on each action
   - Data stored in `comprehensive_log.json` for dashboard DB integration

2. **Hourly Snapshot Logging**
   - Add cron job to call `comprehensive_logger.py hourly` every hour
   - Captures plug status and weather data regardless of grid state changes
   - Provides complete hourly data for dashboard analysis

3. **Dashboard Integration**
   - `comprehensive_log.json` contains structured data ready for DB import
   - Each entry includes: timestamp, event_type, plug_status, weather, schedule
   - Can be easily pulled into your dashboard service

---

## Schedule for Today (May 13)

**Weather:** No Sun (95.4% cloud, 0.7h sunshine)

**Current Schedule:**
- 07:30 OFF (Solar start) - ✓ Executed
- 11:00 ON (Morning top-up) - Pending
- 13:00 OFF (Afternoon solar) - Pending
- 15:00 ON (Evening top-up) - Pending

**Immediate Action Taken:** Grid turned ON manually at 09:24 to charge the drained battery.

---

## Summary

| Item | Status |
|------|--------|
| Root Cause Identified | ✓ May 12 battery overnight + May 13 No Sun (no recharge) |
| Data Analysis Completed | ✓ Scheduler log (May 2-13) analyzed |
| Tapo API Limitations | ✓ Documented - not suitable for historical analysis |
| Comprehensive Logging | ✓ Implemented and integrated |
| Dashboard Integration | ✓ Ready - comprehensive_log.json available |
| Fix Implemented | ✓ grid_manager.py now checks tomorrow's weather |
| Immediate Action Taken | ✓ Grid turned ON to charge battery |

---

## Next Steps

1. Monitor battery level throughout today to ensure it charges properly
2. Verify the fix prevents recurrence on future days
3. Set up cron job for hourly snapshot logging
4. Integrate `comprehensive_log.json` with dashboard DB
5. Review May 11 issue (missing battery overnight on Mostly Sun day) - separate issue
