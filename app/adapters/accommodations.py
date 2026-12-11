from app.models import SearchQuery, TravelDeal
from app.config import settings
from app.services.quota import increment_quota
from app.services.locations import resolve_booking_location, resolve_city_center_coordinates, calculate_urban_distance_km
import json
import re
import base64
from urllib.parse import quote
from datetime import datetime, timedelta
from contextlib import asynccontextmanager
from curl_cffi.requests import AsyncSession


@asynccontextmanager
async def _use_or_create_session(http_session: AsyncSession | None = None):
    if http_session is not None:
        yield http_session
    else:
        async with AsyncSession(impersonate="chrome110") as local_session:
            yield local_session


def build_booking_hotel_link(base_url: str | None, dest_id: str | None, dest_type: str | None, checkin: str, checkout: str, adults: int = 1, rooms: int = 1) -> str:
    params = f"checkin={checkin}&checkout={checkout}&group_adults={adults}&no_rooms={rooms or 1}&group_children=0&selected_currency=EUR"
    if base_url:
        clean_url = base_url.split("?")[0]
        return f"{clean_url}?{params}"
    d_id = dest_id or "-1"
    d_type = dest_type or "city"
    return f"https://www.booking.com/searchresults.html?dest_id={d_id}&dest_type={d_type}&{params}"

def build_airbnb_benchmark_link(city: str, checkin: str, checkout: str, adults: int = 1) -> str:
    from urllib.parse import quote
    clean_city = quote(city.strip())
    return f"https://www.airbnb.it/s/{clean_city}/homes?checkin={checkin}&checkout={checkout}&adults={adults}&currency=EUR"

IATA_TO_CITY = {
    # Benelux / Francia
    "CRL": "Brussels", "BRU": "Brussels", "CDG": "Paris", "ORY": "Paris", "BVA": "Paris", "PAR": "Paris",
    "AMS": "Amsterdam", "EIN": "Eindhoven", "LUX": "Luxembourg",
    # Italia
    "BGY": "Bergamo", "MXP": "Milano", "LIN": "Milano", "MIL": "Milano", "FCO": "Roma", "CIA": "Roma", "ROM": "Roma",
    "NAP": "Napoli", "VCE": "Venezia", "BLQ": "Bologna", "CTA": "Catania", "PMO": "Palermo", "TRN": "Torino", "FLR": "Firenze", "PSA": "Pisa",
    # UK / Irlanda
    "LHR": "London", "LGW": "London", "STN": "London", "LTN": "London", "LON": "London", "MAN": "Manchester", "EDI": "Edinburgh", "DUB": "Dublin",
    # Spagna / Portogallo
    "BCN": "Barcelona", "MAD": "Madrid", "VLC": "Valencia", "AGP": "Malaga", "SVQ": "Sevilla", "IBZ": "Ibiza", "PMI": "Palma de Mallorca",
    "LIS": "Lisbon", "OPO": "Porto", "FAO": "Faro",
    # Germania / Austria / Svizzera
    "BER": "Berlin", "FRA": "Frankfurt", "MUC": "Munich", "HAM": "Hamburg", "VIE": "Vienna", "ZRH": "Zurich", "GVA": "Geneva",
    # USA
    "JFK": "New York", "EWR": "New York", "LGA": "New York", "NYC": "New York", "MIA": "Miami", "LAX": "Los Angeles", "SFO": "San Francisco", "ORD": "Chicago", "BOS": "Boston",
    # Europa Est / Turchia / UAE
    "WAW": "Warsaw", "KRK": "Krakow", "PRG": "Prague", "BUD": "Budapest", "ATH": "Athens", "IST": "Istanbul", "SAW": "Istanbul", "DXB": "Dubai"
}

CITY_TO_COUNTRY = {
    # Belgio / Benelux
    "ghent": "BE", "gent": "BE", "brussels": "BE", "bruxelles": "BE", "antwerp": "BE", "anversa": "BE", "bruges": "BE", "liege": "BE",
    "amsterdam": "NL", "rotterdam": "NL", "eindhoven": "NL", "utrecht": "NL", "luxembourg": "LU",
    # Francia
    "paris": "FR", "nice": "FR", "lyon": "FR", "marseille": "FR", "bordeaux": "FR", "toulouse": "FR",
    # UK / Irlanda
    "london": "GB", "manchester": "GB", "edinburgh": "GB", "birmingham": "GB", "dublin": "IE",
    # Spagna / Portogallo
    "barcelona": "ES", "madrid": "ES", "valencia": "ES", "sevilla": "ES", "malaga": "ES", "ibiza": "ES", "palma": "ES",
    "lisbon": "PT", "porto": "PT", "faro": "PT",
    # Germania / Austria / Svizzera
    "berlin": "DE", "munich": "DE", "frankfurt": "DE", "hamburg": "DE", "vienna": "AT", "zurich": "CH", "geneva": "CH",
    # Italia
    "rome": "IT", "roma": "IT", "milan": "IT", "milano": "IT", "bergamo": "IT", "naples": "IT", "napoli": "IT",
    "venice": "IT", "venezia": "IT", "florence": "IT", "firenze": "IT", "bologna": "IT", "catania": "IT", "palermo": "IT", "turin": "IT", "torino": "IT",
    # Europa Est / Turchia
    "warsaw": "PL", "krakow": "PL", "prague": "CZ", "budapest": "HU", "athens": "GR", "istanbul": "TR",
    # USA / Altro
    "new york": "US", "miami": "US", "los angeles": "US", "san francisco": "US", "chicago": "US", "boston": "US", "dubai": "AE"
}

def resolve_accommodation_vpn(target: str, raw_vpn: str = "AUTO") -> str:
    user_vpn = (raw_vpn or "AUTO").strip().upper()
    if user_vpn not in ("AUTO", "DEST") and user_vpn != "IT":
        return user_vpn
    clean = (target or "").strip().lower()
    c = CITY_TO_COUNTRY.get(clean)
    if not c:
        for k, v in CITY_TO_COUNTRY.items():
            if k in clean:
                c = v
                break
    if c and c != "IT":
        return c
    elif c == "IT":
        # Soggiorno in Italia: consiglia US per sbloccare promozioni internazionali o sconti booking esteri
        return "US"
    return "US"

class AccommodationAdapter:
    async def fetch_booking(
        self,
        query: SearchQuery,
        redis_client=None,
        http_session: AsyncSession | None = None,
    ) -> list[TravelDeal]:
        if not settings.rapidapi_key:
            return []

        headers = {
            "X-RapidAPI-Key": settings.rapidapi_key,
            "X-RapidAPI-Host": settings.rapidapi_booking_host
        }
        
        clean_dest = (query.destination or "").strip().upper()
        search_target = query.hotel_city if query.hotel_city else IATA_TO_CITY.get(clean_dest, query.destination)
        if not search_target:
            return []

        try:
            async with _use_or_create_session(http_session) as session:
                # Step 1: Resolve Location with Redis persistent cache
                dest_id, dest_type = await resolve_booking_location(
                    search_target,
                    session,
                    headers,
                    settings.rapidapi_booking_host,
                    redis_client
                )

                if not dest_id:
                    return []

                # Step 2: Build dynamic filter categories
                cat_filters = []
                if query.min_stars:
                    cat_filters.extend([f"class::{s}" for s in range(query.min_stars, 6)])
                
                if query.max_distance_km is not None:
                    if query.max_distance_km <= 1.0:
                        cat_filters.append("distance::1000")
                    elif query.max_distance_km <= 3.0:
                        cat_filters.append("distance::3000")
                    elif query.max_distance_km <= 5.0:
                        cat_filters.append("distance::5000")

                if query.breakfast_included:
                    cat_filters.append("mealplan::1")

                if query.bed_type:
                    b_clean = query.bed_type.strip().lower()
                    if b_clean in ["double", "twin", "single"]:
                        cat_filters.append(f"bed_preference::{b_clean}")

                facility_mapping = {
                    "wifi": ["facility::107", "free_wifi::1"],
                    "parking": ["facility::2", "free_parking::1"],
                    "ac": ["facility::16"],
                    "pool": ["facility::433"],
                    "fitness": ["facility::11"]
                }
                if query.facilities:
                    for f_key in query.facilities:
                        mapped = facility_mapping.get(f_key.lower().strip())
                        if mapped:
                            cat_filters.extend(mapped)

                categories_str = ",".join(cat_filters) if cat_filters else ""

                checkin = query.date_from
                checkin_dt = datetime.strptime(checkin, "%Y-%m-%d")
                checkout = (checkin_dt + timedelta(days=query.nights)).strftime("%Y-%m-%d")

                search_params = {
                    "page_number": "0",
                    "dest_type": dest_type,
                    "dest_id": dest_id,
                    "units": "metric",
                    "checkin_date": checkin,
                    "checkout_date": checkout,
                    "room_number": str(query.rooms) if query.rooms else "1",
                    "adults_number": str(query.adults),
                    "locale": "en-gb",
                    "filter_by_currency": "EUR",
                    "order_by": query.order_by if query.order_by else "popularity"
                }
                
                if categories_str:
                    search_params["categories_filter_ids"] = categories_str

                search_url = f"https://{settings.rapidapi_booking_host}/v1/hotels/search"
                search_resp = await session.get(search_url, params=search_params, headers=headers, timeout=15)
                search_resp.raise_for_status()

                if redis_client:
                    increment_quota(redis_client, 1)
                
                results = search_resp.json().get("result", [])
                
                deals = []
                for hotel in results:
                    name = hotel.get("hotel_name")
                    price = float(hotel.get("min_total_price", 0))
                    
                    if not name or price <= 0:
                        continue
                    
                    hotel_budget = query.max_price_hotel_eur if query.max_price_hotel_eur is not None else (query.max_price_eur if query.mode == "ACCOMMODATION_ONLY" else None)
                    if hotel_budget and price > hotel_budget:
                        continue

                    raw_dist = hotel.get("distance_to_cc") or hotel.get("distance")
                    distance_km = float(raw_dist) if raw_dist is not None else None
                    if query.max_distance_km is not None and distance_km is not None:
                        if distance_km > query.max_distance_km:
                            continue

                    has_bf = bool(hotel.get("hotel_include_breakfast") == 1)
                    if not has_bf:
                        benefits = hotel.get("composite_price_breakdown", {}).get("benefits", [])
                        for b in benefits:
                            if "breakfast" in str(b.get("name", "")).lower():
                                has_bf = True
                                break

                    facilities_str = str(hotel.get("hotel_facilities") or "")
                    facilities_set = set(facilities_str.split(",")) if facilities_str else set()
                    facility_ids = {
                        "wifi": "107",
                        "parking": "2",
                        "ac": "16",
                        "pool": "433",
                        "fitness": "11"
                    }
                    if query.facilities and facilities_set:
                        skip_hotel = False
                        for req_f in query.facilities:
                            fid = facility_ids.get(req_f.lower().strip())
                            if fid and fid not in facilities_set:
                                skip_hotel = True
                                break
                        if skip_hotel:
                            continue

                    stars = float(hotel.get("class") or 0.0) if hotel.get("class") else None
                    review_score = float(hotel.get("review_score") or 0.0) if hotel.get("review_score") else None
                    dist_formatted = hotel.get("distance_to_cc_formatted") or (f"{distance_km:.1f} km" if distance_km is not None else "")
                    
                    raw_url = hotel.get("url") or hotel.get("link")
                    url = build_booking_hotel_link(raw_url, dest_id, dest_type, checkin, checkout, query.adults, query.rooms)
                    
                    ctx_base = f"{checkin} to {checkout} | {search_target.capitalize()} ({query.nights}N)"
                    ctx_meta = []
                    if dist_formatted:
                        ctx_meta.append(f"{dist_formatted} to center")
                    if stars:
                        ctx_meta.append(f"{stars:g}★")
                    if review_score:
                        ctx_meta.append(f"Score {review_score}")
                    if has_bf:
                        ctx_meta.append("Breakfast")

                    ctx = f"{ctx_base} • {' • '.join(ctx_meta)}" if ctx_meta else ctx_base
                    hotel_vpn = resolve_accommodation_vpn(search_target, getattr(query, 'vpn_country', 'AUTO'))
                    deals.append(TravelDeal(
                        id=f"BKG_{hotel.get('hotel_id')}_{checkin}_{query.nights}N",
                        provider="Booking.com Hotels",
                        deal_type="accommodation",
                        trip_type="single",
                        matrix_context=ctx,
                        price_eur=price,
                        required_vpn_country=hotel_vpn,
                        accommodation_name=name,
                        deep_link=url,
                        airbnb_deep_link=build_airbnb_benchmark_link(search_target, checkin, checkout, query.adults),
                        distance_to_center_km=distance_km,
                        stars=stars,
                        has_breakfast=True if query.breakfast_included else has_bf,
                        review_score=review_score
                    ))

                    if len(deals) >= 15:
                        break
                
                return deals
        except Exception as e:
            print(f"Booking API Error: {e}")
            return []

    async def fetch_airbnb(
        self,
        query: SearchQuery,
        redis_client=None,
        http_session: AsyncSession | None = None,
    ) -> list[TravelDeal]:
        """
        # ARCHITETTURA: Estrazione deterministica e diretta degli alloggi Airbnb reali tramite scraping
        # HTTP client-side con impersonazione TLS Chrome (curl_cffi AsyncSession).
        # Bypassa le barriere anti-bot estraendo l'albero di stato SSR hydration
        # (<script id="data-deferred-state-0">) garantendo parità semantica completa verso Booking.
        #
        # PERFORMANCE: Cache Redis persistente (TTL 24h = 86400s) a livello di chiave di ricerca:
        # airbnb:cache:v2:{città}:{checkin}:{checkout}:{adulti}:{camere}.
        #
        # TRADE-OFF: L'inferenza delle coordinate geografiche da SSR Airbnb può essere approssimata,
        # ma i dati critici di acquisto (prezzo totale in EUR, titolo alloggio, rating normalizzato /10,
        # e deep link diretto alla room) sono garantiti al 100%.
        #
        # STATISTICA: Normalizzazione del punteggio recensioni Airbnb da scala 5.0 a scala decimale 10.0
        # (r * 2.0) per permettere l'arbitraggio di valore e ranking comparabile cross-provider contro Booking.
        """
        clean_dest = (query.destination or "").strip().upper()
        search_target = query.hotel_city if query.hotel_city else IATA_TO_CITY.get(clean_dest, query.destination)
        if not search_target:
            return []

        # ARCHITETTURA: Rispetto deterministico dei vincoli alberghieri restrittivi.
        # Se l'utente richiede esplicitamente la colazione inclusa o stelle alberghiere minime,
        # gli appartamenti Airbnb vengono esclusi per garantire aderenza rigorosa ai filtri.
        if query.breakfast_included:
            return []

        if query.min_stars and query.min_stars > 0:
            return []


        checkin = query.date_from
        try:
            checkin_dt = datetime.strptime(checkin, "%Y-%m-%d")
            checkout = (checkin_dt + timedelta(days=query.nights)).strftime("%Y-%m-%d")
        except Exception:
            return []

        adults = max(1, query.adults or 1)
        rooms = max(1, query.rooms or 1)
        cache_key = f"airbnb:cache:v2:{search_target.lower().strip()}:{checkin}:{checkout}:{adults}:{rooms}"

        # 1. Verifica Cache Redis
        if redis_client:
            try:
                cached_data = redis_client.get(cache_key)
                if cached_data:
                    cached_list = json.loads(cached_data)
                    deals = [TravelDeal(**d) for d in cached_list]
                    hotel_budget = query.max_price_hotel_eur if query.max_price_hotel_eur is not None else (query.max_price_eur if query.mode == "ACCOMMODATION_ONLY" else None)
                    if hotel_budget:
                        deals = [d for d in deals if d.price_eur <= hotel_budget]
                    if query.max_distance_km is not None:
                        deals = [d for d in deals if d.distance_to_center_km is not None and d.distance_to_center_km <= query.max_distance_km]
                    return deals
            except Exception as e:
                print(f"Redis Airbnb cache read error: {e}")

        # 2. Scrape live con curl_cffi AsyncSession
        deals = []
        center_lat, center_lng = await resolve_city_center_coordinates(
            search_target,
            redis_client=redis_client,
            session=http_session,
        )
        try:
            clean_city = quote(search_target.strip())
            url = f"https://www.airbnb.it/s/{clean_city}/homes?checkin={checkin}&checkout={checkout}&adults={adults}&currency=EUR"
            if rooms > 1:
                url += f"&min_bedrooms={rooms}"

            headers = {
                "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }

            async with _use_or_create_session(http_session) as session:
                resp = await session.get(url, headers=headers, timeout=15)
                if resp.status_code != 200:
                    print(f"Airbnb scraper returned HTTP {resp.status_code}")
                    return []

                # Parsing SSR Hydration Script
                match = re.search(r'<script\b[^>]*id=["\']data-deferred-state-0["\'][^>]*>(.*?)</script>', resp.text, re.DOTALL)
                if not match:
                    match = re.search(r'<script\b[^>]*>(.*?niobeClientData.*?)</script>', resp.text, re.DOTALL)
                if not match:
                    return []

                raw_json = json.loads(match.group(1))
                client_data = raw_json.get("niobeClientData", [])

                # Navigazione deterministica dell'albero SSR
                search_results = []
                for entry in client_data:
                    if isinstance(entry, list) and len(entry) > 1 and isinstance(entry[1], dict):
                        payload = entry[1]
                        pres = payload.get("data", {}).get("presentation", {})
                        if isinstance(pres, dict) and "staysSearch" in pres:
                            results = pres["staysSearch"].get("results", {})
                            if isinstance(results, dict) and "searchResults" in results:
                                search_results = results.get("searchResults", [])
                                if search_results:
                                    break

                # Fallback ricorsivo se Airbnb muta i livelli intermedi
                if not search_results:
                    def find_results_recursive(obj):
                        if isinstance(obj, dict):
                            if "searchResults" in obj and isinstance(obj["searchResults"], list) and obj["searchResults"]:
                                return obj["searchResults"]
                            for v in obj.values():
                                res = find_results_recursive(v)
                                if res:
                                    return res
                        elif isinstance(obj, list):
                            for item in obj:
                                res = find_results_recursive(item)
                                if res:
                                    return res
                        return []
                    search_results = find_results_recursive(client_data)

                for item in search_results:
                    dsl = item.get("demandStayListing") or {}
                    raw_id = dsl.get("id") or ""
                    disp_price = item.get("structuredDisplayPrice") or {}
                    primary = disp_price.get("primaryLine") or {}
                    p_str = primary.get("price") or ""

                    # Se il prezzo non è in primaryLine, cerca in explanationData
                    if not p_str and "explanationData" in disp_price:
                        exp = disp_price.get("explanationData") or {}
                        for group in exp.get("priceDetails", []):
                            for g_item in group.get("items", []):
                                if g_item.get("description") == "Totale" or "Totale" in str(g_item.get("description")):
                                    p_str = g_item.get("priceString") or ""
                                    break

                    if not raw_id or not p_str:
                        continue

                    # Decodifica ID stanza da Base64 (DemandStayListing:123456)
                    try:
                        decoded = base64.b64decode(raw_id).decode("utf-8", errors="ignore")
                        room_id = decoded.split(":")[-1]
                    except Exception:
                        room_id = raw_id

                    # Estrazione e pulizia del prezzo numerico
                    p_digits = re.sub(r"[^\d,\.]", "", p_str).replace(".", "").replace(",", ".")
                    try:
                        price = float(p_digits)
                    except Exception:
                        continue

                    if price <= 0:
                        continue

                    # Filtro budget
                    hotel_budget = query.max_price_hotel_eur if query.max_price_hotel_eur is not None else (query.max_price_eur if query.mode == "ACCOMMODATION_ONLY" else None)
                    if hotel_budget and price > hotel_budget:
                        continue

                    # ARCHITETTURA: Estrazione coordinate native dell'annuncio e calcolo distanza sferica.
                    # STATISTICA: Integrazione del circuity factor (+15%) per stimare la distanza stradale effettiva.
                    dsl_loc = (item.get("demandStayListing") or {}).get("location") or {}
                    coord = dsl_loc.get("coordinate") or {}
                    item_lat = coord.get("latitude")
                    item_lng = coord.get("longitude")
                    if item_lat is None or item_lng is None:
                        fb_coord = (item.get("listing") or {}).get("coordinate") or item.get("coordinate") or {}
                        item_lat = fb_coord.get("latitude")
                        item_lng = fb_coord.get("longitude")

                    dist_km = None
                    if center_lat is not None and center_lng is not None and item_lat is not None and item_lng is not None:
                        try:
                            raw_dist = calculate_urban_distance_km(
                                center_lat, center_lng, float(item_lat), float(item_lng), circuity_factor=1.15
                            )
                            dist_km = round(raw_dist, 2)
                        except Exception:
                            dist_km = None

                    # ARCHITETTURA: Filtraggio deterministico per raggio chilometrico massimo dal centro urbano.
                    # Se l'utente specifica max_distance_km, gli annunci oltre soglia o privi di coordinate
                    # vengono esclusi per eliminare falsi positivi periferici.
                    if query.max_distance_km is not None:
                        if dist_km is None or dist_km > query.max_distance_km:
                            continue

                    # Estrazione nome / titolo
                    name = ""
                    name_loc = item.get("nameLocalized")
                    if isinstance(name_loc, dict):
                        name = name_loc.get("localizedStringWithTranslationPreference") or ""
                    if not name:
                        name = item.get("title") or f"Airbnb in {search_target}"

                    # Normalizzazione rating a scala decimale (1.0 - 10.0)
                    rating_str = item.get("avgRatingLocalized") or ""
                    r_score = None
                    if rating_str:
                        m_score = re.search(r"([\d,\.]+)", rating_str)
                        if m_score:
                            try:
                                r_val = float(m_score.group(1).replace(",", "."))
                                r_score = round(r_val * 2.0, 1) if r_val <= 5.0 else round(r_val, 1)
                            except Exception:
                                pass

                    # Dettagli camere e letti
                    deep_link = f"https://www.airbnb.it/rooms/{room_id}?check_in={checkin}&check_out={checkout}&adults={adults}"
                    
                    ctx_base = f"{checkin} to {checkout} | {search_target.capitalize()} ({query.nights}N) • Airbnb"
                    ctx_meta = []
                    if dist_km is not None:
                        ctx_meta.append(f"{dist_km:.1f} km to center")
                    if r_score:
                        ctx_meta.append(f"Score {r_score}")
                    ctx = f"{ctx_base} • {' • '.join(ctx_meta)}" if ctx_meta else ctx_base
                    airbnb_vpn = resolve_accommodation_vpn(search_target, getattr(query, 'vpn_country', 'AUTO'))
                    deals.append(TravelDeal(
                        id=f"ABNB_{room_id}_{checkin}_{query.nights}N",
                        provider="Airbnb Homes",
                        deal_type="accommodation",
                        trip_type="single",
                        matrix_context=ctx,
                        price_eur=price,
                        required_vpn_country=airbnb_vpn,
                        accommodation_name=name,
                        deep_link=deep_link,
                        airbnb_deep_link=deep_link,
                        distance_to_center_km=dist_km,
                        stars=None,
                        has_breakfast=False,
                        review_score=r_score
                    ))

                    if len(deals) >= 15:
                        break

            # 3. Salvataggio in Redis per 24 ore
            if deals and redis_client:
                try:
                    serialized = json.dumps([d.model_dump() for d in deals])
                    if hasattr(redis_client, "setex"):
                        redis_client.setex(cache_key, 86400, serialized)
                except Exception as e:
                    print(f"Redis Airbnb cache write error: {e}")

            return deals
        except Exception as e:
            print(f"Airbnb Scraper Error: {e}")
            return []

