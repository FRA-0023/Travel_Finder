from datetime import datetime
import os

# ARCHITETTURA: Quota budget tracciata mensilmente su Redis con chiave calendar-month.
# TRADE-OFF: Default baseline a 0 (o da env) per riflettere il consumo effettivo e permettere il reset a inizio mese.
MONTHLY_LIMIT = int(os.getenv("RAPIDAPI_MONTHLY_LIMIT", "530"))
INITIAL_BASELINE = int(os.getenv("RAPIDAPI_INITIAL_BASELINE", "0"))

def get_current_month_key() -> str:
    now = datetime.now()
    return f"travel:rapidapi:monthly_usage:{now.strftime('%Y-%m')}"

def ensure_quota_initialized(redis_client) -> int:
    if redis_client is None:
        return INITIAL_BASELINE
    key = get_current_month_key()
    val = redis_client.get(key)
    if val is None:
        try:
            if hasattr(redis_client, 'set'):
                redis_client.set(key, str(INITIAL_BASELINE))
            return INITIAL_BASELINE
        except Exception:
            return INITIAL_BASELINE
    try:
        return int(val.decode('utf-8') if isinstance(val, bytes) else val)
    except Exception:
        return INITIAL_BASELINE

def increment_quota(redis_client, count: int = 1) -> int:
    if redis_client is None:
        return INITIAL_BASELINE
    key = get_current_month_key()
    ensure_quota_initialized(redis_client)
    try:
        if hasattr(redis_client, 'incrby'):
            return redis_client.incrby(key, count)
        elif hasattr(redis_client, 'incr'):
            res = 0
            for _ in range(count):
                res = redis_client.incr(key)
            return res
        else:
            curr = ensure_quota_initialized(redis_client)
            new_val = curr + count
            redis_client.set(key, str(new_val))
            return new_val
    except Exception as e:
        print(f"Error incrementing quota: {e}")
        return INITIAL_BASELINE

def get_quota_status(redis_client) -> dict:
    now = datetime.now()
    month_str = now.strftime("%Y-%m")
    used = ensure_quota_initialized(redis_client)
    remaining = max(0, MONTHLY_LIMIT - used)
    return {
        "month": month_str,
        "used": used,
        "limit": MONTHLY_LIMIT,
        "remaining": remaining,
        "warning": remaining < 100,
        "danger": remaining < 30
    }
