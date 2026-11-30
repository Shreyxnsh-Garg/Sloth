"""Time and Deadline Status Service for SlothOS.

Provides authoritative timezone-aware date and time intelligence,
reusable deterministic deadline-status evaluation, and dynamic
task status computation with zero cloud dependencies.

Key Principles:
1. Authoritative Clock: Backend system clock is the sole source of current date/time.
2. Timezone-Aware: Uses Python's standard-library datetime and zoneinfo; never naive datetimes.
3. Configurable Timezone: SLOTHOS_TIMEZONE environment variable, defaulting to machine timezone.
4. Deterministic States:
   - 'completed': Task status is 'completed'
   - 'dismissed': Task status is 'dismissed'
   - 'needs_review': Missing deadline, ambiguous date/year, or conflicting extensions
   - 'due_today': Deadline falls on the current local calendar day in the configured timezone
   - 'overdue': Actionable deadline has passed and task is active (pending or confirmed)
   - 'upcoming': Deadline is in the future
5. Date-Only vs Date-Time Semantics:
   - Date-only deadlines compare calendar days. A task remains 'due_today' throughout that
     entire local calendar day, becoming 'overdue' only after local midnight passes.
   - Date-time deadlines compare timezone-aware timestamps.
6. Non-Destructive: Never overwrites historical deadlines or user-edited dates.
"""

import os
import re
from datetime import datetime, date, time, timezone, tzinfo
from typing import Any, Callable
import zoneinfo

# Default timezone configuration
_ENV_TZ_VAR = "SLOTHOS_TIMEZONE"

# Global test clock hook for deterministic regression tests
_TEST_CLOCK: Callable[[], datetime] | None = None

MONTH_NAMES_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12
}

MONTH_NUMBER_TO_NAME = {
    1: "January", 2: "February", 3: "March", 4: "April",
    5: "May", 6: "June", 7: "July", 8: "August",
    9: "September", 10: "October", 11: "November", 12: "December"
}


def get_configured_timezone() -> zoneinfo.ZoneInfo | tzinfo:
    """Determine configured timezone using SLOTHOS_TIMEZONE env var or system timezone."""
    env_tz = os.getenv(_ENV_TZ_VAR)
    if env_tz:
        try:
            return zoneinfo.ZoneInfo(env_tz)
        except Exception:
            pass

    # Standard-library approach for local machine timezone
    local_tz = datetime.now().astimezone().tzinfo
    if hasattr(local_tz, "key") and local_tz.key:
        try:
            return zoneinfo.ZoneInfo(local_tz.key)
        except Exception:
            pass

    return local_tz or timezone.utc


def get_configured_timezone_name() -> str:
    """Return the display name of the configured timezone."""
    tz = get_configured_timezone()
    if hasattr(tz, "key") and tz.key:
        return tz.key
    # If tzinfo object, get tzname or string representation
    name = tz.tzname(datetime.now())
    return name or str(tz)


def set_injectable_clock(clock_fn: Callable[[], datetime] | None) -> None:
    """Set or clear an injectable clock function for deterministic tests."""
    global _TEST_CLOCK
    _TEST_CLOCK = clock_fn


def get_current_time(tz: tzinfo | None = None) -> datetime:
    """Get current timezone-aware datetime using the authoritative clock."""
    target_tz = tz or get_configured_timezone()
    if _TEST_CLOCK is not None:
        raw_dt = _TEST_CLOCK()
        if raw_dt.tzinfo is None:
            return raw_dt.replace(tzinfo=target_tz)
        return raw_dt.astimezone(target_tz)

    return datetime.now(target_tz)


def clean_ordinal_suffixes(text: str) -> str:
    """Convert '15th', '1st', '2nd', '3rd' to '15', '1', '2', '3'."""
    return re.sub(r"(\d+)(?:st|nd|rd|th)\b", r"\1", text, flags=re.IGNORECASE)


def parse_deadline_string(
    deadline_str: str | None,
    default_tz: tzinfo | None = None
) -> dict[str, Any]:
    """Parse a stored deadline string into structured date/time information.

    Never invents missing years. Flags ambiguous dates for human review.
    """
    if not deadline_str or not deadline_str.strip():
        return {
            "valid": False,
            "is_ambiguous": False,
            "has_time": False,
            "date": None,
            "datetime": None,
            "reason": "No deadline specified",
            "formatted": None
        }

    raw = deadline_str.strip()
    clean = clean_ordinal_suffixes(raw)
    target_tz = default_tz or get_configured_timezone()

    # 1. Try ISO 8601 parsing directly (e.g. 2026-11-18 or 2026-11-18T17:00:00+00:00)
    try:
        iso_dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        has_time = "T" in raw or ":" in raw
        if has_time:
            if iso_dt.tzinfo is None:
                iso_dt = iso_dt.replace(tzinfo=target_tz)
            else:
                iso_dt = iso_dt.astimezone(target_tz)
            return {
                "valid": True,
                "is_ambiguous": False,
                "has_time": True,
                "date": iso_dt.date(),
                "datetime": iso_dt,
                "reason": None,
                "formatted": iso_dt.strftime("%d %B %Y at %I:%M %p")
            }
        else:
            return {
                "valid": True,
                "is_ambiguous": False,
                "has_time": False,
                "date": iso_dt.date(),
                "datetime": None,
                "reason": None,
                "formatted": iso_dt.strftime("%d %B %Y")
            }
    except Exception:
        pass

    # 2. Check for explicit 4-digit year (1900-2099)
    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", clean)
    if not year_match:
        return {
            "valid": False,
            "is_ambiguous": True,
            "has_time": False,
            "date": None,
            "datetime": None,
            "reason": "Deadline lacks an explicit 4-digit year. Human review required.",
            "formatted": None
        }

    year = int(year_match.group(1))

    # 3. Check for explicit time (e.g. 5:00 PM, 17:30, 5:00pm, 11:59 PM)
    time_match = re.search(r"\b(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(am|pm)?\b", clean, re.IGNORECASE)
    has_time = False
    parsed_time: time | None = None
    if time_match:
        hour = int(time_match.group(1))
        minute = int(time_match.group(2))
        second = int(time_match.group(3)) if time_match.group(3) else 0
        ampm = time_match.group(4).lower() if time_match.group(4) else None

        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0

        if 0 <= hour <= 23 and 0 <= minute <= 59:
            parsed_time = time(hour, minute, second)
            has_time = True

    # 4. Pattern: Day Month Year (e.g. "15 February 2021", "15 Feb, 2021")
    m_dmy = re.search(r"\b(\d{1,2})\s+([A-Za-z]+)(?:,?\s+)?\b" + str(year) + r"\b", clean)
    if m_dmy:
        day_num = int(m_dmy.group(1))
        mon_str = m_dmy.group(2).lower()
        if mon_str in MONTH_NAMES_MAP:
            mon_num = MONTH_NAMES_MAP[mon_str]
            try:
                d_obj = date(year, mon_num, day_num)
                dt_obj = datetime.combine(d_obj, parsed_time, tzinfo=target_tz) if has_time and parsed_time else None
                formatted = f"{day_num} {MONTH_NUMBER_TO_NAME[mon_num]} {year}"
                if has_time and parsed_time:
                    formatted += f" at {parsed_time.strftime('%I:%M %p')}"
                return {
                    "valid": True,
                    "is_ambiguous": False,
                    "has_time": has_time,
                    "date": d_obj,
                    "datetime": dt_obj,
                    "reason": None,
                    "formatted": formatted
                }
            except ValueError as e:
                return {"valid": False, "is_ambiguous": True, "has_time": False, "date": None, "datetime": None, "reason": str(e), "formatted": None}

    # 5. Pattern: Month Day Year (e.g. "November 18, 2026", "Nov 18 2026")
    m_mdy = re.search(r"\b([A-Za-z]+)\s+(\d{1,2})(?:,?\s+)?\b" + str(year) + r"\b", clean)
    if m_mdy:
        mon_str = m_mdy.group(1).lower()
        day_num = int(m_mdy.group(2))
        if mon_str in MONTH_NAMES_MAP:
            mon_num = MONTH_NAMES_MAP[mon_str]
            try:
                d_obj = date(year, mon_num, day_num)
                dt_obj = datetime.combine(d_obj, parsed_time, tzinfo=target_tz) if has_time and parsed_time else None
                formatted = f"{day_num} {MONTH_NUMBER_TO_NAME[mon_num]} {year}"
                if has_time and parsed_time:
                    formatted += f" at {parsed_time.strftime('%I:%M %p')}"
                return {
                    "valid": True,
                    "is_ambiguous": False,
                    "has_time": has_time,
                    "date": d_obj,
                    "datetime": dt_obj,
                    "reason": None,
                    "formatted": formatted
                }
            except ValueError as e:
                return {"valid": False, "is_ambiguous": True, "has_time": False, "date": None, "datetime": None, "reason": str(e), "formatted": None}

    # 6. Pattern: DD.MM.YYYY or MM/DD/YYYY numeric dates
    m_num = re.search(r"\b(\d{1,2})[./-](\d{1,2})[./-]" + str(year) + r"\b", clean)
    if m_num:
        p1 = int(m_num.group(1))
        p2 = int(m_num.group(2))
        if p1 > 12:
            d_val, m_val = p1, p2
        elif p2 > 12:
            d_val, m_val = p2, p1
        else:
            # Default DD/MM in correspondence / Indian / UK notices
            d_val, m_val = p1, p2
        try:
            d_obj = date(year, m_val, d_val)
            dt_obj = datetime.combine(d_obj, parsed_time, tzinfo=target_tz) if has_time and parsed_time else None
            formatted = f"{d_val} {MONTH_NUMBER_TO_NAME[m_val]} {year}"
            return {
                "valid": True,
                "is_ambiguous": False,
                "has_time": has_time,
                "date": d_obj,
                "datetime": dt_obj,
                "reason": None,
                "formatted": formatted
            }
        except ValueError as e:
            return {"valid": False, "is_ambiguous": True, "has_time": False, "date": None, "datetime": None, "reason": str(e), "formatted": None}

    return {
        "valid": False,
        "is_ambiguous": True,
        "has_time": False,
        "date": None,
        "datetime": None,
        "reason": f"Could not parse unambiguous date from '{deadline_str}'. Human review required.",
        "formatted": None
    }


def calculate_deadline_status(
    task: dict[str, Any],
    now: datetime | None = None
) -> dict[str, Any]:
    """Calculate deterministic deadline status and human-readable context.

    States:
    - 'completed': Task is marked completed
    - 'dismissed': Task is marked dismissed
    - 'needs_review': Missing deadline, ambiguous date, unverified claim, or conflict
    - 'due_today': Deadline is today in the configured timezone
    - 'overdue': Deadline is in the past for an active task
    - 'upcoming': Deadline is in the future for an active task
    """
    tz = get_configured_timezone()
    current_dt = now if now is not None else get_current_time(tz)
    if current_dt.tzinfo is None:
        current_dt = current_dt.replace(tzinfo=tz)
    else:
        current_dt = current_dt.astimezone(tz)

    today = current_dt.date()

    if isinstance(task, str):
        task = {"deadline": task, "deadline_type": "explicit", "status": "pending"}
    elif not isinstance(task, dict):
        task = {"deadline": str(task) if task else None, "deadline_type": "explicit", "status": "pending"}

    status = task.get("status", "pending")

    # 1. Terminal / Inactive states have highest precedence
    if status == "completed":
        return {
            "deadline_status": "completed",
            "is_overdue": False,
            "is_due_today": False,
            "is_upcoming": False,
            "days_remaining": None,
            "human_deadline_message": "Task completed.",
            "computed_at": current_dt.isoformat()
        }

    if status == "dismissed":
        return {
            "deadline_status": "dismissed",
            "is_overdue": False,
            "is_due_today": False,
            "is_upcoming": False,
            "days_remaining": None,
            "human_deadline_message": "Task dismissed.",
            "computed_at": current_dt.isoformat()
        }

    # 2. Check for explicit review triggers or missing deadlines
    deadline_str = task.get("deadline")
    deadline_type = task.get("deadline_type", "explicit")
    requires_review = bool(task.get("requires_review", False))

    if not deadline_str or deadline_type in ("none", "ambiguous") or requires_review:
        reason = task.get("uncertainty_reason") or "Deadline requires human review."
        if not deadline_str:
            reason = "No deadline stated in document."
        return {
            "deadline_status": "needs_review",
            "is_overdue": False,
            "is_due_today": False,
            "is_upcoming": False,
            "days_remaining": None,
            "human_deadline_message": f"Needs review: {reason}",
            "computed_at": current_dt.isoformat()
        }

    # 3. Parse deadline string
    parsed = parse_deadline_string(deadline_str, default_tz=tz)
    if not parsed["valid"] or parsed["is_ambiguous"]:
        return {
            "deadline_status": "needs_review",
            "is_overdue": False,
            "is_due_today": False,
            "is_upcoming": False,
            "days_remaining": None,
            "human_deadline_message": f"Needs review: {parsed.get('reason')}",
            "computed_at": current_dt.isoformat()
        }

    deadline_date = parsed["date"]
    has_time = parsed["has_time"]
    deadline_dt = parsed["datetime"]
    formatted_date = parsed["formatted"] or deadline_str

    # 4. Date-Only Deadline Semantics
    # Evaluated on calendar days: a task due today stays due_today all day.
    if not has_time:
        days_diff = (deadline_date - today).days

        if days_diff < 0:
            past_days = abs(days_diff)
            day_str = "yesterday" if past_days == 1 else f"{past_days} days ago"
            return {
                "deadline_status": "overdue",
                "is_overdue": True,
                "is_due_today": False,
                "is_upcoming": False,
                "days_remaining": days_diff,
                "human_deadline_message": f"This deadline passed on {formatted_date} ({day_str}).",
                "computed_at": current_dt.isoformat()
            }
        elif days_diff == 0:
            return {
                "deadline_status": "due_today",
                "is_overdue": False,
                "is_due_today": True,
                "is_upcoming": False,
                "days_remaining": 0,
                "human_deadline_message": "Due today.",
                "computed_at": current_dt.isoformat()
            }
        else:
            day_str = "tomorrow" if days_diff == 1 else f"in {days_diff} days"
            return {
                "deadline_status": "upcoming",
                "is_overdue": False,
                "is_due_today": False,
                "is_upcoming": True,
                "days_remaining": days_diff,
                "human_deadline_message": f"Due {day_str} ({formatted_date}).",
                "computed_at": current_dt.isoformat()
            }

    # 5. Date-Time Deadline Semantics (with explicit hour and minute)
    if deadline_dt:
        if deadline_dt < current_dt:
            days_diff = (deadline_date - today).days
            return {
                "deadline_status": "overdue",
                "is_overdue": True,
                "is_due_today": False,
                "is_upcoming": False,
                "days_remaining": days_diff,
                "human_deadline_message": f"This deadline passed on {formatted_date}.",
                "computed_at": current_dt.isoformat()
            }
        elif deadline_date == today:
            return {
                "deadline_status": "due_today",
                "is_overdue": False,
                "is_due_today": True,
                "is_upcoming": False,
                "days_remaining": 0,
                "human_deadline_message": f"Due today at {deadline_dt.strftime('%I:%M %p')}.",
                "computed_at": current_dt.isoformat()
            }
        else:
            days_diff = (deadline_date - today).days
            day_str = "tomorrow" if days_diff == 1 else f"in {days_diff} days"
            return {
                "deadline_status": "upcoming",
                "is_overdue": False,
                "is_due_today": False,
                "is_upcoming": True,
                "days_remaining": days_diff,
                "human_deadline_message": f"Due {day_str} ({formatted_date}).",
                "computed_at": current_dt.isoformat()
            }

    # Fallback to needs review
    return {
        "deadline_status": "needs_review",
        "is_overdue": False,
        "is_due_today": False,
        "is_upcoming": False,
        "days_remaining": None,
        "human_deadline_message": "Unable to evaluate deadline status.",
        "computed_at": current_dt.isoformat()
    }
