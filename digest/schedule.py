from __future__ import annotations

import calendar
from datetime import datetime, timedelta

WEEKDAYS = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6}


def anchor_time(delivery: dict, now: datetime) -> datetime:
    """Most recent scheduled timestamp, including past missed scheduled runs."""
    hour, minute = map(int, delivery.get("time", "09:15").split(":"))
    scheduled = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    freq = delivery["frequency"]
    if freq == "daily":
        return scheduled if scheduled <= now else scheduled - timedelta(days=1)
    if freq == "weekly":
        # Several weekdays per week, backward compatible with "weekday".
        targets = delivery.get("weekdays") or [delivery.get("weekday", "sunday")]
        candidates = []
        for day in targets:
            target = WEEKDAYS[day.lower()]
            candidate = scheduled - timedelta(days=(scheduled.weekday() - target) % 7)
            if candidate > now:
                candidate -= timedelta(days=7)
            candidates.append(candidate)
        return max(candidates)
    if freq == "monthly":
        target = int(delivery.get("month_day", 1))
        if not 1 <= target <= 28:
            raise ValueError("month_day 目前仅支持 1–28")
        scheduled = scheduled.replace(day=target)
        if scheduled > now:
            prev = (scheduled.replace(day=1) - timedelta(days=1))
            scheduled = scheduled.replace(year=prev.year, month=prev.month, day=target)
        return scheduled
    raise ValueError(f"不支持的周期: {freq}")


def is_due(sub: dict, now: datetime, state: dict) -> bool:
    anchor = anchor_time(sub["delivery"], now)
    last = state.get("last_delivery", {}).get(sub["id"])
    if last:
        return datetime.fromisoformat(last) < anchor
    # New subscriptions should not send a retroactive surprise email.
    return now.date() == anchor.date() and now >= anchor



def should_scan(now: datetime, state: dict, settings: dict) -> bool:
    """Global scan cadence is independent of any subscription's delivery plan.

    Legacy state without last_scan_at remains on the old daily behavior.
    Subdaily cadence intentionally establishes a fresh timestamp immediately
    when first enabled, rather than relying on a coarse old date.
    """
    default = 24 if settings.get("scan_once_per_day", True) else 1
    hours = int(settings.get("scan_interval_hours", default))
    if hours not in {1, 3, 6, 12, 24}:
        raise ValueError("scan_interval_hours 只能是 1、3、6、12、24")
    last = state.get("last_scan_at")
    if last:
        try:
            previous = datetime.fromisoformat(last)
            if previous.tzinfo is None:
                previous = previous.replace(tzinfo=now.tzinfo)
        except (ValueError, TypeError):
            return True
        elapsed = (now - previous).total_seconds()
        return elapsed < 0 or elapsed >= hours * 3600
    return not (hours == 24 and state.get("last_scan_date") == now.date().isoformat())
