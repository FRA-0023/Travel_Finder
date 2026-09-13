from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from typing import List
import json
import os
import redis
import asyncio
import sys

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.models import SearchQuery, TravelDeal
from app.adapters.flights import FlightAdapter
from app.adapters.accommodations import AccommodationAdapter

app = FastAPI(title="Travel Finder API - Production")

app.mount("/ui", StaticFiles(directory="app/static", html=True), name="static")

@app.get("/")
def root_redirect():
    return RedirectResponse(url="/ui/")


redis_client = redis.Redis(host=os.getenv('REDIS_HOST', 'localhost'), port=6379, db=0)
try:
    redis_client.ping()
except redis.ConnectionError:
    class DummyRedis:
        def __init__(self): self.store = {}
        def get(self, k): return self.store.get(k)
        def setex(self, k, t, v): self.store[k] = v
    redis_client = DummyRedis()

flight_adapter = FlightAdapter()
accommodation_adapter = AccommodationAdapter()

import itertools

from datetime import datetime, timedelta

@app.post("/api/v1/search/", response_model=dict)
async def search(query: SearchQuery):
    origins = [x.strip() for x in query.origin.split(",") if x.strip()]
    destinations = [x.strip() for x in query.destination.split(",") if x.strip()]
    hotel_cities = [x.strip() for x in query.hotel_city.split(",") if x.strip()] if query.hotel_city else [None]
    
    # Costruzione Finestra Temporale
    dates = []
    if query.date_to:
        start_dt = datetime.strptime(query.date_from, "%Y-%m-%d")
        end_dt = datetime.strptime(query.date_to, "%Y-%m-%d")
        if (end_dt - start_dt).days > 14:
            end_dt = start_dt + timedelta(days=14)
        curr = start_dt
        while curr <= end_dt:
            dates.append(curr.strftime("%Y-%m-%d"))
            curr += timedelta(days=1)
    else:
        dates = [x.strip() for x in query.date_from.split(",") if x.strip()]
    
    atomic_queries = []
    for o, d, hc, dt in itertools.product(origins, destinations, hotel_cities, dates):
        q = query.model_copy()
        q.origin = o
        q.destination = d
        q.hotel_city = hc
        q.date_from = dt
        q.date_to = None
        atomic_queries.append(q)

    all_deals = []
    queries_to_fetch = []

    # 1. Verifica granulare della cache Redis per singola permutazione (Data + Origine + Destinazione)
    for atomic_q in atomic_queries:
        d_flag = 1 if getattr(atomic_q, "direct_flights_only", True) else 0
        m_flag = int(atomic_q.max_price_eur or 0)
        cache_key = f"search:v5:{atomic_q.mode}:{atomic_q.origin}:{atomic_q.destination}:{atomic_q.date_from}:N{atomic_q.nights}:A{atomic_q.adults}:D{d_flag}:M{m_flag}"
        cached_data = redis_client.get(cache_key)
        if cached_data:
            try:
                cached_list = json.loads(cached_data)
                all_deals.extend([TravelDeal(**d) for d in cached_list])
            except Exception:
                queries_to_fetch.append((atomic_q, cache_key))
        else:
            queries_to_fetch.append((atomic_q, cache_key))

    cached_flag = len(queries_to_fetch) == 0

    # 2. Esecuzione sequenziale controllata (0.6s di delay) per non incorrere in 429 e raccogliere TUTTI i giorni
    for atomic_q, c_key in queries_to_fetch:
        fresh_deals = []
        try:
            if atomic_q.mode in ["FLIGHT_ONLY", "COMBINED"]:
                f_deals = await flight_adapter.fetch_skyscanner(atomic_q)
                fresh_deals.extend(f_deals)
            if atomic_q.mode in ["ACCOMMODATION_ONLY", "COMBINED"]:
                h_deals = await accommodation_adapter.fetch_booking(atomic_q)
                fresh_deals.extend(h_deals)
        except Exception as e:
            print(f"Error fetching atomic query {atomic_q.origin}->{atomic_q.destination} on {atomic_q.date_from}: {e}")

        # Salva in Redis ESCLUSIVAMENTE i risultati di QUESTA specifica data/tratta
        if fresh_deals:
            try:
                serialized = json.dumps([d.model_dump() for d in fresh_deals])
                redis_client.setex(c_key, 86400, serialized)
            except Exception as e:
                print(f"Redis save error: {e}")

        all_deals.extend(fresh_deals)
        # Pausa per rispettare i server e garantire ricezione 100% di tutte le date
        await asyncio.sleep(0.5)

    # 3. Deduplicazione reale: NON eliminare date diverse! Elimina solo duplicati esatti su stessa data, ora e vettore
    unique_deals = {}
    for d in all_deals:
        # La chiave univoca unisce Matrix Context (data+tratta), identificativo volo/hotel, orario e prezzo
        key = f"{d.matrix_context}_{d.flight_number}_{d.departure_time}_{d.price_eur}_{d.accommodation_name}"
        if key not in unique_deals:
            unique_deals[key] = d

    # Ordina i risultati per prezzo crescente (l'affare assoluto sarà la prima riga)
    sorted_deals = sorted(unique_deals.values(), key=lambda x: x.price_eur)
    final_deals = [deal.model_dump() for deal in sorted_deals[:300]]

    return {"deals": final_deals, "cached": cached_flag}
