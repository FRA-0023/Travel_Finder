import json
from datetime import datetime
from typing import Optional
from app.models import SearchQuery

def get_query_signature(q: dict | SearchQuery) -> str:
    if isinstance(q, SearchQuery):
        data = q.model_dump()
    else:
        data = q or {}
    m = data.get("mode") or ""
    tt = data.get("trip_type") or "ONEWAY"
    orig = (data.get("origin") or "").strip().upper()
    dest = (data.get("destination") or "").strip().upper()
    city = (data.get("hotel_city") or "").strip().lower()
    d_from = data.get("date_from") or ""
    d_from_end = data.get("date_from_end") or ""
    d_to = data.get("date_to") or ""
    d_to_end = data.get("date_to_end") or ""
    nights = data.get("nights") or 1
    max_nights = data.get("max_nights") or nights
    adults = data.get("adults") or 1
    rooms = data.get("rooms") or 1
    direct = 1 if data.get("direct_flights_only", True) else 0
    stars = data.get("min_stars") or 0
    max_p = int(data.get("max_price_eur") or 0)
    max_ph = int(data.get("max_price_hotel_eur") or 0)
    max_d = int((data.get("max_distance_km") or 0) * 10)
    bf = 1 if data.get("breakfast_included") else 0
    bed = (data.get("bed_type") or "").lower()
    fac_list = data.get("facilities") or []
    fac = "-".join(sorted([f.lower().strip() for f in fac_list]))
    flex = 1 if data.get("flexible_dates") else 0
    # ARCHITETTURA: Inclusione di d_from_end e d_to_end nella firma Redis garantisce che ricerche con intervalli
    # diversi non collidano nella cronologia, preservando l'idempotenza e l'accuratezza del replay storico.
    return f"{m}:{tt}:{orig}:{dest}:{city}:{d_from}_{d_from_end}:{d_to}_{d_to_end}:FLEX{flex}:N{nights}-{max_nights}:A{adults}:R{rooms}:D{direct}:S{stars}:P{max_p}:PH{max_ph}:DK{max_d}:BF{bf}:BT{bed}:F{fac}"

def record_search_history(redis_client, query: SearchQuery, deals: list, max_items: int = 50):
    try:
        sig = get_query_signature(query)
        raw_items = redis_client.lrange("travel:search_history", 0, -1)
        clean_items = []
        for raw in raw_items:
            try:
                raw_str = raw.decode('utf-8') if isinstance(raw, bytes) else raw
                it = json.loads(raw_str)
                q_dict = it.get("query", {})
                if get_query_signature(q_dict) != sig:
                    clean_items.append(raw_str)
            except Exception:
                continue

        best_price = min([d["price_eur"] for d in deals]) if deals else None
        history_item = {
            "id": f"hist_{int(datetime.now().timestamp() * 1000)}",
            "timestamp": datetime.now().isoformat()[:19],
            "query": query.model_dump(),
            "deals_count": len(deals),
            "best_price": best_price
        }
        all_to_store = [json.dumps(history_item)] + clean_items[:(max_items - 1)]
        redis_client.delete("travel:search_history")
        if hasattr(redis_client, 'rpush'):
            redis_client.rpush("travel:search_history", *all_to_store)
        elif hasattr(redis_client, 'lpush'):
            for v in reversed(all_to_store):
                redis_client.lpush("travel:search_history", v)
    except Exception as ex:
        print(f"Failed to record search history: {ex}")

def get_search_history(redis_client, mode: Optional[str] = None) -> list:
    try:
        items = redis_client.lrange("travel:search_history", 0, 49)
        history = [json.loads(item.decode('utf-8') if isinstance(item, bytes) else item) for item in items]
        if mode and mode != "ALL":
            history = [h for h in history if h.get("query", {}).get("mode") == mode]
        return history
    except Exception as e:
        print(f"Error fetching search history: {e}")
        return []

def clear_search_history(redis_client) -> bool:
    try:
        redis_client.delete("travel:search_history")
        return True
    except Exception as e:
        print(f"Error clearing search history: {e}")
        return False
