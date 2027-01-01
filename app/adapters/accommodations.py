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
            if re.search(rf"\b{re.escape(k)}\b", clean):
                c = v
                break
    if c and c != "IT":
        return c
    elif c == "IT":
        # Domestic Italian stays fall back to US POS to surface international promotional rates.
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
                dest_id, dest_type = await resolve_booking_location(
                    search_target,
                    session,
                    headers,
                    settings.rapidapi_booking_host,
                    redis_client
                )

                if not dest_id:
                    return []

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
                    try:
                        name = hotel.get("hotel_name")
                        raw_price = hotel.get("min_total_price")
                        if not name or raw_price is None:
                            continue
                        price = float(raw_price)
                        if price <= 0:
                            continue
                        
                        hotel_budget = query.max_price_hotel_eur if query.max_price_hotel_eur is not None else (query.max_price_eur if query.mode == "ACCOMMODATION_ONLY" else None)
                        if hotel_budget and price > hotel_budget:
                            continue

                        raw_dist = hotel.get("distance_to_cc") if hotel.get("distance_to_cc") is not None else hotel.get("distance")
                        distance_km = None
                        if raw_dist is not None and str(raw_dist).strip() != "":
                            try:
                                distance_km = float(str(raw_dist).replace(",", "."))
                            except ValueError:
                                distance_km = None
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

                        raw_class = hotel.get("class")
                        stars = float(raw_class) if raw_class else None
                        raw_review = hotel.get("review_score")
                        review_score = float(raw_review) if raw_review else None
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
                    except Exception as ex:
                        print(f"Error parsing hotel offer: {ex}")
                        continue
                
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
        """Scrape Airbnb SSR hydration JSON via TLS Chrome impersonation to avoid RapidAPI quota usage,
        cache results in Redis for 24h, and scale 5-point ratings to 10-point parity with Booking.com."""
        clean_dest = (query.destination or "").strip().upper()
        search_target = query.hotel_city if query.hotel_city else IATA_TO_CITY.get(clean_dest, query.destination)
        if not search_target:
            return []

        # Airbnb listings lack standardized hotel star ratings and included breakfast, so strict hotel filters exclude them.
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

        hotel_budget = query.max_price_hotel_eur if query.max_price_hotel_eur is not None else (query.max_price_eur if query.mode == "ACCOMMODATION_ONLY" else None)

        def _filter_airbnb_deals(raw_deals: list[TravelDeal]) -> list[TravelDeal]:
            filtered = raw_deals
            if hotel_budget:
                filtered = [d for d in filtered if d.price_eur <= hotel_budget]
            if query.max_distance_km is not None:
                filtered = [
                    d for d in filtered
                    if d.distance_to_center_km is not None and d.distance_to_center_km <= query.max_distance_km
                ]
            return filtered[:15]

        if redis_client:
            try:
                cached_data = redis_client.get(cache_key)
                if cached_data:
                    cached_list = json.loads(cached_data)
                    return _filter_airbnb_deals([TravelDeal(**d) for d in cached_list])
            except Exception as e:
                print(f"Redis Airbnb cache read error: {e}")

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

                match = re.search(r'<script\b[^>]*id=["\']data-deferred-state-0["\'][^>]*>(.*?)</script>', resp.text, re.DOTALL)
                if not match:
                    match = re.search(r'<script\b[^>]*>(.*?niobeClientData.*?)</script>', resp.text, re.DOTALL)
                if not match:
                    return []

                raw_json = json.loads(match.group(1))
                client_data = raw_json.get("niobeClientData", [])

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

                # Fallback walk handles intermediate wrapper key shifts in Airbnb SSR payloads.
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

                    # Discounted or multi-night listings sometimes omit primaryLine.price and expose totals only in explanationData.
                    if not p_str and "explanationData" in disp_price:
                        exp = disp_price.get("explanationData") or {}
                        for group in exp.get("priceDetails", []):
                            for g_item in group.get("items", []):
                                if g_item.get("description") == "Totale" or "Totale" in str(g_item.get("description")):
                                    p_str = g_item.get("priceString") or ""
                                    break

                    if not raw_id or not p_str:
                        continue

                    # Listing IDs arrive Base64-encoded as "DemandStayListing:<room_id>".
                    try:
                        decoded = base64.b64decode(raw_id).decode("utf-8", errors="ignore")
                        room_id = decoded.split(":")[-1]
                    except Exception:
                        room_id = raw_id

                    p_digits = re.sub(r"[^\d,\.]", "", p_str).replace(".", "").replace(",", ".")
                    try:
                        price = float(p_digits)
                    except Exception:
                        continue

                    if price <= 0:
                        continue

                    # Scale Haversine distance by a 1.15 urban circuity factor so radius checks approximate street travel.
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

                    name = ""
                    name_loc = item.get("nameLocalized")
                    if isinstance(name_loc, dict):
                        name = name_loc.get("localizedStringWithTranslationPreference") or ""
                    if not name:
                        name = item.get("title") or f"Airbnb in {search_target}"

                    # Scale 5-point Airbnb scores to 10-point parity with Booking.com.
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

            # Persist unfiltered listings in Redis so restrictive budget/distance filters never poison subsequent searches.
            if deals and redis_client:
                try:
                    serialized = json.dumps([d.model_dump() for d in deals])
                    if hasattr(redis_client, "setex"):
                        redis_client.setex(cache_key, 86400, serialized)
                except Exception as e:
                    print(f"Redis Airbnb cache write error: {e}")

            return _filter_airbnb_deals(deals)
        except Exception as e:
            print(f"Airbnb Scraper Error: {e}")
            return []

