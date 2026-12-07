"""Safe provider error metadata shared by text and vision adapters."""
import math
import re
import time
from email.utils import parsedate_to_datetime


def retry_delay(response, default):
    value = response.headers.get('Retry-After', '')
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = parsedate_to_datetime(value).timestamp() - time.time()
        except (ValueError, TypeError, OverflowError):
            return default
    return max(1, min(86400, math.ceil(seconds))) if math.isfinite(seconds) else default


def provider_code(response):
    try:
        value = str(response.json().get('error', {}).get('code', ''))
        return value if re.fullmatch(r'\d{4}', value) else None
    except (ValueError, AttributeError):
        return None


