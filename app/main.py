from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from typing import List, Optional
import json
import os
import redis
import asyncio
import sys
from datetime import datetime, timedelta

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.models import SearchQuery, TravelDeal
from app.adapters.flights import FlightAdapter, build_direct_airline_link
from app.adapters.accommodations import AccommodationAdapter, build_booking_hotel_link
from app.services.quota import get_quota_status, ensure_quota_initialized
from app.services.history import get_query_signature, record_search_history, get_search_history, clear_search_history
from app.services.matrix import expand_atomic_queries, generate_combined_packages

app = FastAPI(title="Travel Finder API - Production", version="2.0.0")

app.mount("/ui", StaticFiles(directory="app/static", html=True), name="static")

@app.get("/")
def root_redirect():
    return RedirectResponse(url="/ui/")

# ARCHITETTURA: Connessione Redis resiliente con retry loop progressivo e fallback in-memory (DummyRedis).
# Risolve la race condition al boot di Docker in cui Redis impiega ~300-500ms a caricare AOF.
# TRADE-OFF: Attendere fino a 3 secondi all'avvio garantisce la persistenza reale dei dati su disco senza bloccare l'esecuzione locale.
import time

redis_host = os.getenv('REDIS_HOST', 'localhost')
redis_port = int(os.getenv('REDIS_PORT', 6379))
redis_client = None

for attempt in range(1, 6):
    try:
        candidate = redis.Redis(host=redis_host, port=redis_port, db=0, socket_timeout=2)
        candidate.ping()
        redis_client = candidate
        break
    except (redis.ConnectionError, redis.TimeoutError):
        time.sleep(0.5)

if redis_client is None:
    class DummyRedis:
        def __init__(self): self.store = {}
        def get(self, k): return self.store.get(k)
        def set(self, k, v): self.store[k] = v
        def setex(self, k, t, v): self.store[k] = v
        def incrby(self, k, amount=1):
            curr = int(self.store.get(k, 0))
            new_val = curr + amount
            self.store[k] = str(new_val)
            return new_val
        def incr(self, k): return self.incrby(k, 1)
        def lpush(self, k, *values):
            if k not in self.store or not isinstance(self.store[k], list):
                self.store[k] = []
            for v in reversed(values):
                self.store[k].insert(0, v)
        def lrange(self, k, start, end):
            lst = self.store.get(k, [])
            if not isinstance(lst, list): return []
            if end == -1: return lst[start:]
            return lst[start:end+1]
        def ltrim(self, k, start, end):
            lst = self.store.get(k, [])
            if isinstance(lst, list):
                if end == -1: self.store[k] = lst[start:]
                else: self.store[k] = lst[start:end+1]
        def rpush(self, k, *values):
            if k not in self.store or not isinstance(self.store[k], list):
                self.store[k] = []
            for v in values:
                self.store[k].append(v)
        def delete(self, *keys):
            for k in keys:
                self.store.pop(k, None)
    redis_client = DummyRedis()

ensure_quota_initialized(redis_client)

flight_adapter = FlightAdapter()
accommodation_adapter = AccommodationAdapter()


@app.get("/api/v1/quota/", response_model=dict)
def get_quota():
    return get_quota_status(redis_client)


@app.post("/api/v1/search/", response_model=dict)
async def search(query: SearchQuery, save_history: bool = True, force_live: bool = False):
    atomic_queries = expand_atomic_queries(query)
    all_deals = []
    queries_to_fetch = []

    # 1. Verifica granulare della cache Redis v7 per singola permutazione
    for atomic_q in atomic_queries:
        d_flag = 1 if getattr(atomic_q, "direct_flights_only", True) else 0
        tt_flag = getattr(atomic_q, "trip_type", "ONEWAY")
        m_flag = int(atomic_q.max_price_eur or 0)
        mh_flag = int(atomic_q.max_price_hotel_eur or 0)
        s_flag = atomic_q.min_stars or 0
        dk_flag = int(atomic_q.max_distance_km * 10) if atomic_q.max_distance_km else 0
        bf_flag = 1 if atomic_q.breakfast_included else 0
        bt_flag = (atomic_q.bed_type or "any").lower()
        fac_flag = "-".join(sorted([f.lower().strip() for f in atomic_q.facilities])) if atomic_q.facilities else "none"
        hc_flag = (atomic_q.hotel_city or "").upper()
        vpn_flag = (getattr(atomic_q, "vpn_country", "IT") or "IT").upper()
        
        cache_key = (
            f"search:v7:{atomic_q.mode}:{tt_flag}:{atomic_q.origin or 'ANY'}:{atomic_q.destination or 'ANY'}:{hc_flag}:"
            f"VPN{vpn_flag}:{atomic_q.date_from}:N{atomic_q.nights}:A{atomic_q.adults}:R{atomic_q.rooms}:"
            f"D{d_flag}:M{m_flag}:MH{mh_flag}:S{s_flag}:DK{dk_flag}:BF{bf_flag}:BT{bt_flag}:F{fac_flag}"
        )

        cached_data = None if force_live else redis_client.get(cache_key)
        if cached_data:
            try:
                cached_list = json.loads(cached_data)
                all_deals.extend([TravelDeal(**d) for d in cached_list])
            except Exception:
                queries_to_fetch.append((atomic_q, cache_key))
        else:
            queries_to_fetch.append((atomic_q, cache_key))

    cached_flag = len(queries_to_fetch) == 0

    # 1.1 Quota Hard-Stop: blocca esecuzioni live se la quota mensile è esaurita
    if queries_to_fetch:
        quota_info = get_quota_status(redis_client)
        if quota_info.get("remaining", 0) <= 0:
            raise HTTPException(
                status_code=429,
                detail="Quota mensile RapidAPI esaurita (530/530 chiamate). Le ricerche da cache rimangono disponibili."
            )

    # 2. Esecuzione sequenziale controllata (0.5s anti-429) con quota tracking
    for atomic_q, c_key in queries_to_fetch:
        fresh_deals = []
        try:
            if atomic_q.mode in ["FLIGHT_ONLY", "COMBINED"]:
                f_deals = await flight_adapter.fetch_skyscanner(atomic_q, redis_client=redis_client)
                fresh_deals.extend(f_deals)
            if atomic_q.mode in ["ACCOMMODATION_ONLY", "COMBINED"]:
                # ARCHITETTURA: Ricerca concorrente Booking + Airbnb per minimizzare la latenza.
                # Airbnb estrae appartamenti reali con scraper headless, Booking via RapidAPI.
                booking_task = accommodation_adapter.fetch_booking(atomic_q, redis_client=redis_client)
                airbnb_task = accommodation_adapter.fetch_airbnb(atomic_q, redis_client=redis_client)
                bkg_res, abnb_res = await asyncio.gather(booking_task, airbnb_task, return_exceptions=True)
                
                if isinstance(bkg_res, list):
                    fresh_deals.extend(bkg_res)
                elif isinstance(bkg_res, Exception):
                    print(f"Booking fetch error: {bkg_res}")

                if isinstance(abnb_res, list):
                    fresh_deals.extend(abnb_res)
                elif isinstance(abnb_res, Exception):
                    print(f"Airbnb fetch error: {abnb_res}")
        except Exception as e:
            print(f"Error fetching atomic query {atomic_q.origin}->{atomic_q.destination} on {atomic_q.date_from}: {e}")


        if fresh_deals:
            try:
                serialized = json.dumps([d.model_dump() for d in fresh_deals])
                if hasattr(redis_client, 'setex'):
                    redis_client.setex(c_key, 86400, serialized)
            except Exception as e:
                print(f"Redis save error: {e}")

        all_deals.extend(fresh_deals)
        await asyncio.sleep(0.4)

    # 3. Deduplicazione Intelligente: Anti-Codeshare per voli e unicità hotel
    # Se due voli hanno medesima tratta, data e orario di decollo (es. Finnair e American Airlines),
    # si tratta dello stesso aereo fisico in alleanza: manteniamo solo la tariffa più economica!
    codeshare_flights = {}
    codeshare_partners = {}
    other_deals = []
    
    for d in all_deals:
        if d.deal_type == "flight" and d.departure_time:
            ctx_clean = (d.matrix_context or "").split(" (")[0].strip()
            ret_time = d.return_departure_time or ""
            slot_key = f"{ctx_clean}_{d.departure_time}_{ret_time}"
            carrier_clean = (d.sub_provider or "").split(" (")[0].strip()
            
            if slot_key not in codeshare_flights:
                codeshare_flights[slot_key] = d
                codeshare_partners[slot_key] = {carrier_clean} if carrier_clean else set()
            else:
                existing = codeshare_flights[slot_key]
                if carrier_clean:
                    codeshare_partners[slot_key].add(carrier_clean)
                if d.price_eur < existing.price_eur:
                    codeshare_flights[slot_key] = d
        else:
            other_deals.append(d)

    for slot_key, d in codeshare_flights.items():
        base_carrier = (d.sub_provider or "").split(" (")[0].strip()
        partners = [p for p in codeshare_partners.get(slot_key, set()) if p != base_carrier and p]
        if partners:
            d.sub_provider = f"{base_carrier} (Codeshare: {', '.join(sorted(partners))})"

    intermediate_deals = list(codeshare_flights.values()) + other_deals
    unique_deals = {}
    for d in intermediate_deals:
        key = f"{d.id}_{d.matrix_context}_{d.flight_number}_{d.departure_time}_{d.price_eur}_{d.accommodation_name}"
        if key not in unique_deals:
            unique_deals[key] = d

    # 4. Ordina i risultati per prezzo crescente
    sorted_atomic = sorted(unique_deals.values(), key=lambda x: x.price_eur)

    # 5. Se modalità COMBINED, calcola i pacchetti ottimali Volo + Alloggio
    if query.mode == "COMBINED":
        packages = generate_combined_packages(list(unique_deals.values()), query)
        final_deals = [p.model_dump() for p in packages[:150]] + [d.model_dump() for d in sorted_atomic[:150]]
    else:
        final_deals = [deal.model_dump() for deal in sorted_atomic[:300]]

    # 6. Salva la query nella cronologia Redis (con deduplicazione atomica)
    if save_history:
        record_search_history(redis_client, query, final_deals)

    return {"deals": final_deals, "cached": cached_flag}


@app.get("/api/v1/history/", response_model=dict)
def get_history(mode: Optional[str] = None):
    try:
        history = get_search_history(redis_client, mode)
        return {"history": history}
    except Exception as e:
        return {"history": [], "error": str(e)}


@app.delete("/api/v1/history/", response_model=dict)
def clear_history():
    success = clear_search_history(redis_client)
    return {"success": success}
