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

@app.post("/api/v1/search/", response_model=dict)
async def search(query: SearchQuery):
    cache_key = f"search:{query.mode}:{query.origin}:{query.destination}:{query.date}"
    cached = redis_client.get(cache_key)
    if cached:
        return {"deals": json.loads(cached), "cached": True}

    tasks = []
    if query.mode in ["FLIGHT_ONLY", "COMBINED"]:
        tasks.extend([flight_adapter.fetch_skyscanner(query), flight_adapter.fetch_google_flights(query)])
    
    if query.mode in ["ACCOMMODATION_ONLY", "COMBINED"]:
        tasks.append(accommodation_adapter.fetch_booking(query))

    results_lists = await asyncio.gather(*tasks)
    flat_results = [deal for sublist in results_lists for deal in sublist]
    
    # Engine di deduplicazione: Conserva il prezzo più basso per volo (flight_number) o hotel (accommodation_name)
    best_deals = {}
    for deal in flat_results:
        key = deal.flight_number if deal.flight_number else deal.accommodation_name
        if key not in best_deals or deal.price_eur < best_deals[key].price_eur:
            best_deals[key] = deal

    final_deals = [deal.model_dump() for deal in best_deals.values()]
    redis_client.setex(cache_key, 900, json.dumps(final_deals))

    return {"deals": final_deals, "cached": False}
