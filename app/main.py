from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from typing import List, Optional
import json
import os
import redis
import asyncio
import sys

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.models import SearchQuery, TravelDeal
from app.adapters.flights import FlightAdapter, build_direct_airline_link
from app.adapters.accommodations import AccommodationAdapter, build_booking_hotel_link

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

flight_adapter = FlightAdapter()
accommodation_adapter = AccommodationAdapter()

import itertools
import re
from datetime import datetime, timedelta

def get_query_signature(q: dict | SearchQuery) -> str:
    if isinstance(q, SearchQuery):
        data = q.model_dump()
    else:
        data = q or {}
    m = data.get("mode") or ""
    orig = (data.get("origin") or "").strip().upper()
    dest = (data.get("destination") or "").strip().upper()
    city = (data.get("hotel_city") or "").strip().lower()
    d_from = data.get("date_from") or ""
    d_to = data.get("date_to") or ""
    nights = data.get("nights") or 1
    adults = data.get("adults") or 1
    rooms = data.get("rooms") or 1
    direct = 1 if data.get("direct_flights_only", True) else 0
    stars = data.get("min_stars") or 0
    max_p = int(data.get("max_price_eur") or 0)
    max_d = int((data.get("max_distance_km") or 0) * 10)
    bf = 1 if data.get("breakfast_included") else 0
    bed = (data.get("bed_type") or "").lower()
    fac_list = data.get("facilities") or []
    fac = "-".join(sorted([f.lower().strip() for f in fac_list]))
    return f"{m}:{orig}:{dest}:{city}:{d_from}:{d_to}:N{nights}:A{adults}:R{rooms}:D{direct}:S{stars}:P{max_p}:DK{max_d}:BF{bf}:BT{bed}:F{fac}"

def extract_deal_date(deal: TravelDeal) -> str | None:
    text = f"{deal.matrix_context or ''} {deal.id}"
    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else None

def generate_combined_packages(deals: list[TravelDeal], query: SearchQuery) -> list[TravelDeal]:
    flights = [d for d in deals if d.deal_type == "flight" or d.flight_number]
    hotels = [d for d in deals if d.deal_type == "accommodation" or d.accommodation_name]

    flights_by_date: dict[str, list[TravelDeal]] = {}
    for f in flights:
        f_date = extract_deal_date(f)
        if f_date:
            flights_by_date.setdefault(f_date, []).append(f)

    hotels_by_date: dict[str, list[TravelDeal]] = {}
    for h in hotels:
        h_date = extract_deal_date(h)
        if h_date:
            hotels_by_date.setdefault(h_date, []).append(h)

    package_deals = []
    common_dates = set(flights_by_date.keys()).intersection(set(hotels_by_date.keys()))

    for dt in common_dates:
        date_flights = flights_by_date[dt]
        date_hotels = hotels_by_date[dt]

        date_packages = []
        for fl in date_flights:
            for ht in date_hotels:
                tot_price = round(fl.price_eur + ht.price_eur, 2)
                if query.max_price_eur and tot_price > query.max_price_eur:
                    continue

                pkg_id = f"PKG_{dt}_{fl.id}_{ht.id}"
                f_ctx = fl.matrix_context.split(" | ")[-1] if " | " in (fl.matrix_context or "") else (fl.flight_number or "Flight")
                h_name = ht.accommodation_name or "Hotel"

                pkg_ctx = f"{dt} ({query.nights}N) | {f_ctx} + {h_name}"
                if ht.distance_to_center_km is not None:
                    pkg_ctx += f" • {ht.distance_to_center_km:.1f}km center"
                if ht.stars:
                    pkg_ctx += f" • {ht.stars:g}★"
                if ht.has_breakfast:
                    pkg_ctx += " • Breakfast"

                package_deals.append(TravelDeal(
                    id=pkg_id,
                    provider="Combined Smart Package",
                    sub_provider=f"{fl.sub_provider or 'Flight'} + {h_name}",
                    deal_type="package",
                    matrix_context=pkg_ctx,
                    price_eur=tot_price,
                    flight_number=fl.flight_number,
                    departure_time=fl.departure_time,
                    accommodation_name=h_name,
                    deep_link=fl.deep_link,
                    distance_to_center_km=ht.distance_to_center_km,
                    stars=ht.stars,
                    has_breakfast=ht.has_breakfast,
                    review_score=ht.review_score,
                    package_details={
                        "flight": fl.model_dump(),
                        "hotel": ht.model_dump(),
                        "flight_price": fl.price_eur,
                        "hotel_price": ht.price_eur,
                        "flight_link": fl.deep_link,
                        "hotel_link": ht.deep_link,
                        "total_price": tot_price,
                        "nights": query.nights
                    }
                ))

    package_deals.sort(key=lambda p: p.price_eur)
    return package_deals

@app.post("/api/v1/search/", response_model=dict)
async def search(query: SearchQuery, save_history: bool = True):
    origins = [x.strip() for x in query.origin.split(",") if x.strip()]
    if not origins and query.mode == "ACCOMMODATION_ONLY":
        origins = [None]
        
    destinations = [x.strip() for x in query.destination.split(",") if x.strip()]
    if not destinations and query.hotel_city:
        destinations = [query.hotel_city]
    elif not destinations:
        destinations = [None]
        
    hotel_cities = [x.strip() for x in query.hotel_city.split(",") if x.strip()] if query.hotel_city else [None]
    
    # Costruzione Finestra Temporale (supporta fino a 30 giorni)
    dates = []
    if query.date_to:
        start_dt = datetime.strptime(query.date_from, "%Y-%m-%d")
        end_dt = datetime.strptime(query.date_to, "%Y-%m-%d")
        if (end_dt - start_dt).days > 30:
            end_dt = start_dt + timedelta(days=30)
        curr = start_dt
        while curr <= end_dt:
            dates.append(curr.strftime("%Y-%m-%d"))
            curr += timedelta(days=1)
    else:
        dates = [x.strip() for x in query.date_from.split(",") if x.strip()]
    
    atomic_queries = []
    for o, d, hc, dt in itertools.product(origins, destinations, hotel_cities, dates):
        q = query.model_copy()
        q.origin = o or ""
        q.destination = d or ""
        q.hotel_city = hc
        q.date_from = dt
        q.date_to = None
        atomic_queries.append(q)

    all_deals = []
    queries_to_fetch = []

    # 1. Verifica granulare della cache Redis v6 per singola permutazione con tutti i filtri
    for atomic_q in atomic_queries:
        d_flag = 1 if getattr(atomic_q, "direct_flights_only", True) else 0
        m_flag = int(atomic_q.max_price_eur or 0)
        s_flag = atomic_q.min_stars or 0
        dk_flag = int(atomic_q.max_distance_km * 10) if atomic_q.max_distance_km else 0
        bf_flag = 1 if atomic_q.breakfast_included else 0
        bt_flag = (atomic_q.bed_type or "any").lower()
        fac_flag = "-".join(sorted([f.lower().strip() for f in atomic_q.facilities])) if atomic_q.facilities else "none"
        hc_flag = (atomic_q.hotel_city or "").upper()
        
        cache_key = (
            f"search:v6:{atomic_q.mode}:{atomic_q.origin or 'ANY'}:{atomic_q.destination or 'ANY'}:{hc_flag}:"
            f"{atomic_q.date_from}:N{atomic_q.nights}:A{atomic_q.adults}:R{atomic_q.rooms}:"
            f"D{d_flag}:M{m_flag}:S{s_flag}:DK{dk_flag}:BF{bf_flag}:BT{bt_flag}:F{fac_flag}"
        )

        cached_data = redis_client.get(cache_key)
        if cached_data:
            try:
                cached_list = json.loads(cached_data)
                upgraded = False
                for d in cached_list:
                    link = d.get("deep_link") or ""
                    # Upgrade legacy Ryanair links
                    if "ryanair.com" in link and "dateOut=" not in link:
                        d_origin = (atomic_q.origin or "").replace(".AIRPORT", "").replace(".CITY", "").strip()
                        d_dest = (atomic_q.destination or "").replace(".AIRPORT", "").replace(".CITY", "").strip()
                        d["deep_link"] = build_direct_airline_link("Ryanair", d_origin, d_dest, atomic_q.date_from, atomic_q.adults)
                        upgraded = True
                    # Upgrade Booking.com links with exact checkin/checkout dates
                    if "booking.com" in link and "checkin=" not in link:
                        checkin = atomic_q.date_from
                        cin_dt = datetime.strptime(checkin, "%Y-%m-%d")
                        checkout = (cin_dt + timedelta(days=atomic_q.nights)).strftime("%Y-%m-%d")
                        d["deep_link"] = build_booking_hotel_link(link, None, None, checkin, checkout, atomic_q.adults, atomic_q.rooms)
                        upgraded = True
                    
                    if d.get("package_details") and isinstance(d["package_details"], dict):
                        f_link = d["package_details"].get("flight_link") or ""
                        if "ryanair.com" in f_link and "dateOut=" not in f_link:
                            d_origin = (atomic_q.origin or "").replace(".AIRPORT", "").replace(".CITY", "").strip()
                            d_dest = (atomic_q.destination or "").replace(".AIRPORT", "").replace(".CITY", "").strip()
                            d["package_details"]["flight_link"] = build_direct_airline_link("Ryanair", d_origin, d_dest, atomic_q.date_from, atomic_q.adults)
                            upgraded = True
                        h_link = d["package_details"].get("hotel_link") or ""
                        if "booking.com" in h_link and "checkin=" not in h_link:
                            checkin = atomic_q.date_from
                            cin_dt = datetime.strptime(checkin, "%Y-%m-%d")
                            checkout = (cin_dt + timedelta(days=atomic_q.nights)).strftime("%Y-%m-%d")
                            d["package_details"]["hotel_link"] = build_booking_hotel_link(h_link, None, None, checkin, checkout, atomic_q.adults, atomic_q.rooms)
                            upgraded = True
                            
                if upgraded:
                    redis_client.setex(cache_key, 86400, json.dumps(cached_list))
                all_deals.extend([TravelDeal(**d) for d in cached_list])
            except Exception:
                queries_to_fetch.append((atomic_q, cache_key))
        else:
            queries_to_fetch.append((atomic_q, cache_key))

    cached_flag = len(queries_to_fetch) == 0

    # 2. Esecuzione sequenziale controllata (0.5s di delay) per non incorrere in 429 e raccogliere TUTTI i giorni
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

        # Salva in Redis ESCLUSIVAMENTE i risultati di QUESTA specifica data/tratta con chiave atomica v6
        if fresh_deals:
            try:
                serialized = json.dumps([d.model_dump() for d in fresh_deals])
                redis_client.setex(c_key, 86400, serialized)
            except Exception as e:
                print(f"Redis save error: {e}")

        all_deals.extend(fresh_deals)
        await asyncio.sleep(0.5)

    # 3. Deduplicazione reale: NON eliminare date diverse! Elimina solo duplicati esatti su stessa data, ora e vettore
    unique_deals = {}
    for d in all_deals:
        key = f"{d.id}_{d.matrix_context}_{d.flight_number}_{d.departure_time}_{d.price_eur}_{d.accommodation_name}"
        if key not in unique_deals:
            unique_deals[key] = d

    # 4. Ordina i risultati atomici per prezzo crescente
    sorted_atomic = sorted(unique_deals.values(), key=lambda x: x.price_eur)

    # 5. Se modalità COMBINED, calcola i pacchetti ottimali Volo + Alloggio
    if query.mode == "COMBINED":
        packages = generate_combined_packages(list(unique_deals.values()), query)
        final_deals = [p.model_dump() for p in packages[:150]] + [d.model_dump() for d in sorted_atomic[:150]]
    else:
        final_deals = [deal.model_dump() for deal in sorted_atomic[:300]]

    # 6. Salva la query e metadati nella cronologia Redis (con deduplicazione)
    if save_history:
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

            best_price = min([d["price_eur"] for d in final_deals]) if final_deals else None
            history_item = {
                "id": f"hist_{int(datetime.now().timestamp() * 1000)}",
                "timestamp": datetime.now().isoformat()[:19],
                "query": query.model_dump(),
                "deals_count": len(final_deals),
                "best_price": best_price
            }
            all_to_store = [json.dumps(history_item)] + clean_items[:49]
            redis_client.delete("travel:search_history")
            redis_client.rpush("travel:search_history", *all_to_store)
        except Exception as ex:
            print(f"Failed to record search history: {ex}")

    return {"deals": final_deals, "cached": cached_flag}


@app.get("/api/v1/history/", response_model=dict)
def get_search_history(mode: Optional[str] = None):
    try:
        items = redis_client.lrange("travel:search_history", 0, 49)
        history = [json.loads(item.decode('utf-8') if isinstance(item, bytes) else item) for item in items]
        if mode and mode != "ALL":
            history = [h for h in history if h.get("query", {}).get("mode") == mode]
        return {"history": history}
    except Exception as e:
        return {"history": [], "error": str(e)}


@app.delete("/api/v1/history/", response_model=dict)
def clear_search_history():
    try:
        redis_client.delete("travel:search_history")
        return {"success": True}
    except Exception as e:
        return {"success": False, "error": str(e)}
