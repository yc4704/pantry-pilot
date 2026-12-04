"""Calendar rules for a single-user planner; the server clock decides today."""
from datetime import date, datetime, timedelta, timezone
import os
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def utc_now():
    return datetime.now(timezone.utc)


def zone_name(value=None):
    name = value or os.getenv('APP_TIMEZONE', 'America/New_York')
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError('Use a valid IANA timezone, such as America/New_York.') from exc
    return name


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        raise ValueError('Use a date in YYYY-MM-DD format.')
    return date.fromisoformat(value)


def local_today(zone=None):
    return utc_now().astimezone(ZoneInfo(zone_name(zone))).date()


def monday(day):
    return day - timedelta(days=day.weekday())


def plan_calendar(week_start=None, timezone=None):
    zone = zone_name(timezone)
    start = parse_date(week_start) if week_start else monday(local_today(zone))
    if start.weekday() != 0:
        raise ValueError('week_start must be a Monday.')
    return {'week_start': start.isoformat(), 'timezone': zone, 'kind': 'week_plan'}
