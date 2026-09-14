from app.models import SearchQuery, TravelDeal
from app.config import settings
from app.services.quota import increment_quota
from app.services.locations import resolve_booking_location
import asyncio
from datetime import datetime, timedelta
from curl_cffi.requests import AsyncSession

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

class AccommodationAdapter:
    async def fetch_booking(self, query: SearchQuery, redis_client=None) -> list[TravelDeal]:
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
            async with AsyncSession(impersonate="chrome110") as session:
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
                search_resp = await session.get(search_url, params=search_params, headers=headers)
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
                    
                    deals.append(TravelDeal(
                        id=f"BKG_{hotel.get('hotel_id')}_{checkin}_{query.nights}N",
                        provider="Booking.com Hotels",
                        deal_type="accommodation",
                        trip_type="single",
                        matrix_context=ctx,
                        price_eur=price,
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
