import itertools
import re
from datetime import datetime, timedelta
from app.models import SearchQuery, TravelDeal

def extract_deal_date(deal: TravelDeal) -> str | None:
    text = f"{deal.matrix_context or ''} {deal.id}"
    m = re.search(r"(\d{4}-\d{2}-\d{2})", text)
    return m.group(1) if m else None

def expand_atomic_queries(query: SearchQuery) -> list[SearchQuery]:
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
    
    nights_list = list(range(query.nights, (query.max_nights or query.nights) + 1))

    atomic_queries = []
    for o, d, hc, dt, n in itertools.product(origins, destinations, hotel_cities, dates, nights_list):
        q = query.model_copy()
        q.origin = o or ""
        q.destination = d or ""
        q.hotel_city = hc
        q.date_from = dt
        q.date_to = None
        q.nights = n
        q.max_nights = n
        atomic_queries.append(q)
    return atomic_queries

def pair_round_trip_flights(
    outbound_deals: list[TravelDeal],
    return_deals: list[TravelDeal],
    query: SearchQuery
) -> list[TravelDeal]:
    returns_by_date: dict[str, list[TravelDeal]] = {}
    for r in return_deals:
        r_date = extract_deal_date(r)
        if r_date:
            returns_by_date.setdefault(r_date, []).append(r)

    combined_rt: list[TravelDeal] = []
    for out in outbound_deals:
        out_date_str = extract_deal_date(out)
        if not out_date_str:
            continue
        try:
            out_dt = datetime.strptime(out_date_str, "%Y-%m-%d")
            ret_date_str = (out_dt + timedelta(days=query.nights)).strftime("%Y-%m-%d")
        except Exception:
            continue

        matching_returns = returns_by_date.get(ret_date_str, [])
        for ret in matching_returns:
            tot_price = round(out.price_eur + ret.price_eur, 2)
            if query.max_price_eur and tot_price > query.max_price_eur:
                continue

            rt_id = f"RT_{out.id}_{ret.id}"
            out_carrier = out.sub_provider or "Carrier"
            ret_carrier = ret.sub_provider or "Carrier"
            sub_p = f"{out_carrier} + {ret_carrier}" if out_carrier != ret_carrier else out_carrier

            rt_ctx = f"{out_date_str} ➔ {ret_date_str} ({query.nights}N A/R)"
            
            combined_rt.append(TravelDeal(
                id=rt_id,
                provider="Direct Carriers A/R (0% Markup)",
                sub_provider=sub_p,
                deal_type="flight",
                trip_type="round_trip",
                matrix_context=rt_ctx,
                price_eur=tot_price,
                required_vpn_country=out.required_vpn_country,
                flight_number=f"Andata: {out.flight_number or 'Volo'}",
                departure_time=out.departure_time,
                deep_link=out.deep_link,
                return_flight_number=f"Ritorno: {ret.flight_number or 'Volo'}",
                return_departure_time=ret.departure_time,
                return_deep_link=ret.deep_link,
                return_sub_provider=ret_carrier,
                package_details={
                    "outbound": out.model_dump(),
                    "return": ret.model_dump(),
                    "outbound_price": out.price_eur,
                    "return_price": ret.price_eur,
                    "outbound_link": out.deep_link,
                    "return_link": ret.deep_link,
                    "total_price": tot_price,
                    "nights": query.nights
                }
            ))

    combined_rt.sort(key=lambda x: x.price_eur)
    return combined_rt

def extract_deal_nights(deal: TravelDeal, fallback: int = 1) -> int:
    if deal.package_details and "nights" in deal.package_details:
        return int(deal.package_details["nights"])
    text = f"{deal.matrix_context or ''} {deal.id}"
    m = re.search(r"\(?(\d+)N\)?", text)
    if m:
        return int(m.group(1))
    return fallback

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

        for fl in date_flights:
            fl_nights = extract_deal_nights(fl, fallback=query.nights)
            for ht in date_hotels:
                ht_nights = extract_deal_nights(ht, fallback=query.nights)
                
                # Se il volo è A/R, verificare che la durata del volo coincida con quella dell'hotel
                if fl.trip_type == "round_trip" and fl_nights != ht_nights:
                    continue

                if query.max_price_hotel_eur and ht.price_eur > query.max_price_hotel_eur:
                    continue

                pkg_nights = ht_nights if fl.trip_type == "round_trip" else ht_nights
                tot_price = round(fl.price_eur + ht.price_eur, 2)

                pkg_id = f"PKG_{dt}_{pkg_nights}N_{fl.id}_{ht.id}"
                f_ctx = fl.matrix_context.split(" | ")[-1] if " | " in (fl.matrix_context or "") else (fl.flight_number or "Flight")
                h_name = ht.accommodation_name or "Hotel"

                tag_rt = " (A/R)" if fl.trip_type == "round_trip" else " (One-Way)"
                pkg_ctx = f"{dt} ({pkg_nights}N){tag_rt} | {f_ctx} + {h_name}"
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
                    trip_type=fl.trip_type,
                    matrix_context=pkg_ctx,
                    price_eur=tot_price,
                    required_vpn_country=fl.required_vpn_country,
                    flight_number=fl.flight_number,
                    departure_time=fl.departure_time,
                    accommodation_name=h_name,
                    deep_link=fl.deep_link,
                    airbnb_deep_link=ht.airbnb_deep_link,
                    return_flight_number=fl.return_flight_number,
                    return_departure_time=fl.return_departure_time,
                    return_deep_link=fl.return_deep_link,
                    return_sub_provider=fl.return_sub_provider,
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
                        "return_flight_link": fl.return_deep_link,
                        "hotel_link": ht.deep_link,
                        "airbnb_link": ht.airbnb_deep_link,
                        "total_price": tot_price,
                        "nights": pkg_nights,
                        "is_round_trip": fl.trip_type == "round_trip"
                    }
                ))

    package_deals.sort(key=lambda p: p.price_eur)
    return package_deals
