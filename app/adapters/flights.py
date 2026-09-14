from app.models import SearchQuery, TravelDeal
from app.config import settings
from app.services.quota import increment_quota
from datetime import datetime, timedelta
import asyncio
from curl_cffi.requests import AsyncSession

KNOWN_METRO_CODES = {"MIL", "ROM", "LON", "PAR", "NYC", "BER", "WAS", "CHI", "TYO", "STO", "MOW", "RIO", "SAO", "BUE"}

CARRIER_METRO_HUBS = {
    "ryanair": {"MIL": "BGY", "ROM": "CIA", "LON": "STN", "PAR": "BVA"},
    "easyjet": {"MIL": "MXP", "ROM": "FCO", "LON": "LGW", "PAR": "CDG"},
    "wizz":    {"MIL": "MXP", "ROM": "FCO", "LON": "LTN", "PAR": "ORY"}
}

def sanitize_iata(code: str, airline_key: str) -> tuple[str, bool]:
    clean = code.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
    is_metro = clean in KNOWN_METRO_CODES
    if is_metro and airline_key in CARRIER_METRO_HUBS:
        mapped = CARRIER_METRO_HUBS[airline_key].get(clean)
        if mapped:
            return mapped, False
    return clean, is_metro

def build_direct_airline_link(airline: str, origin: str, destination: str, date: str, adults: int, flight_number: str = "", is_direct: bool = True) -> str:
    air_low = str(airline or "").lower()
    fn_low = str(flight_number or "").lower()
    
    # Rilevamento Gruppo Ryanair (inclusi Malta Air e Buzz con codici FR, AL, RR)
    is_ryanair = "ryanair" in air_low or "malta air" in air_low or "buzz" in air_low or fn_low.startswith("fr") or fn_low.startswith("al")
    # Rilevamento Gruppo EasyJet (EZY, U2, EJU)
    is_easyjet = "easyjet" in air_low or fn_low.startswith("u2") or fn_low.startswith("ezy")
    # Rilevamento Gruppo Wizz Air (W6, W4, W9)
    is_wizz = "wizz" in air_low or fn_low.startswith("w6") or fn_low.startswith("w4")
    # Rilevamento Emirates (EK)
    is_emirates = "emirates" in air_low or fn_low.startswith("ek")
    # Rilevamento American Airlines (AA)
    is_aa = "american" in air_low or fn_low.startswith("aa")
    # Rilevamento Finnair (AY)
    is_finnair = "finnair" in air_low or fn_low.startswith("ay")
    # Rilevamento ITA Airways (AZ)
    is_ita = "ita airways" in air_low or "alitalia" in air_low or fn_low.startswith("az")
    # Rilevamento TAP Portugal (TP)
    is_tap = "tap" in air_low or fn_low.startswith("tp")
    # Rilevamento British Airways (BA)
    is_ba = "british" in air_low or fn_low.startswith("ba")
    # Rilevamento Iberia (IB)
    is_iberia = "iberia" in air_low or fn_low.startswith("ib")
    # Rilevamento Air Serbia (JU)
    is_ju = "serbia" in air_low or fn_low.startswith("ju")

    if is_ryanair:
        o_clean, o_metro = sanitize_iata(origin, "ryanair")
        d_clean, d_metro = sanitize_iata(destination, "ryanair")
        if o_metro or d_metro:
            qualifier = "nonstop" if is_direct else "oneway"
            return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}"
        return (
            f"https://www.ryanair.com/it/it/trip/flights/select?"
            f"originIata={o_clean}&destinationIata={d_clean}&dateOut={date}&adults={adults}"
            f"&isConnectedFlight=false&isReturn=false&discount=0"
            f"&tpStartDate={date}&tpAdults={adults}&tpOriginIata={o_clean}&tpDestinationIata={d_clean}"
            f"&tpIsConnectedFlight=false&tpIsReturn=false"
        )
    elif is_easyjet:
        o_clean, o_metro = sanitize_iata(origin, "easyjet")
        d_clean, d_metro = sanitize_iata(destination, "easyjet")
        if o_metro or d_metro:
            qualifier = "nonstop" if is_direct else "oneway"
            return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}"
        return f"https://www.easyjet.com/it/buy/flights?origin={o_clean}&destination={d_clean}&outboundDate={date}&adults={adults}"
    elif is_wizz:
        o_clean, o_metro = sanitize_iata(origin, "wizz")
        d_clean, d_metro = sanitize_iata(destination, "wizz")
        if o_metro or d_metro:
            qualifier = "nonstop" if is_direct else "oneway"
            return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}"
        return f"https://wizzair.com/it-it/booking/select-flight/{o_clean}/{d_clean}/{date}/null/{adults}/0/0/null"
    elif is_emirates:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        return f"https://www.emirates.com/it/italian/book/?from={o_clean}&to={d_clean}&departureDate={date}"
    elif is_aa:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        return f"https://www.aa.com/booking/find-flights?tripType=oneWay&originAirport={o_clean}&destinationAirport={d_clean}&departDate={date}&adults={adults}"
    elif is_finnair:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        return f"https://www.finnair.com/it-it/prenota-un-volo?origin={o_clean}&destination={d_clean}&departureDate={date}"
    elif is_ita:
        return "https://www.ita-airways.com/it_it"
    elif is_tap:
        return "https://www.flytap.com/it-it"
    elif is_ba:
        return "https://www.britishairways.com/travel/home/public/it_it"
    elif is_iberia:
        return "https://www.iberia.com/it/"
    elif is_ju:
        return "https://www.airserbia.com/it"
    else:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        qualifier = "nonstop" if is_direct else "oneway"
        return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}"

COMMON_CITY_TO_IATA = {
    "MILANO": "MIL", "MILAN": "MIL",
    "ROMA": "ROM", "ROME": "ROM",
    "LONDRA": "LON", "LONDON": "LON",
    "PARIGI": "PAR", "PARIS": "PAR",
    "NEW YORK": "NYC", "NEWYORK": "NYC", "NEW-YORK": "NYC",
    "BERLINO": "BER", "BERLIN": "BER",
    "BARCELLONA": "BCN", "BARCELONA": "BCN",
    "MADRID": "MAD",
    "AMSTERDAM": "AMS",
    "LISBONA": "LIS", "LISBON": "LIS",
    "DUBLINO": "DUB", "DUBLIN": "DUB",
    "VIENNA": "VIE",
    "BRUXELLES": "BRU", "BRUSSELS": "BRU",
    "MONACO": "MUC", "MUNICH": "MUC",
    "FRANCOFORTE": "FRA", "FRANKFURT": "FRA",
    "TOKYO": "TYO",
    "DUBAI": "DXB",
    "ZURIGO": "ZRH", "ZURICH": "ZRH",
    "GINEVRA": "GVA", "GENEVA": "GVA",
    "VENEZIA": "VCE", "VENICE": "VCE",
    "NAPOLI": "NAP", "NAPLES": "NAP",
    "TORINO": "TRN", "TURIN": "TRN",
    "BOLOGNA": "BLQ",
    "PALERMO": "PMO",
    "CATANIA": "CTA",
    "BARI": "BRI"
}

def format_location_code(raw_code: str) -> str:
    c = (raw_code or "").strip().upper()
    if not c:
        return ""
    if "." in c:
        return c
    if c in COMMON_CITY_TO_IATA:
        c = COMMON_CITY_TO_IATA[c]
    if c in KNOWN_METRO_CODES:
        return f"{c}.CITY"
    return f"{c}.AIRPORT"

class FlightAdapter:
    async def _fetch_single_leg(
        self,
        origin: str,
        destination: str,
        date_from: str,
        query: SearchQuery,
        redis_client=None
    ) -> list[TravelDeal]:
        if not settings.rapidapi_key:
            await asyncio.sleep(0.1)
            o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "")
            d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "")
            return [TravelDeal(
                id=f"MOCK_{date_from}_{o_clean}_{d_clean}_1",
                provider="Direct Carrier (0% Markup)",
                sub_provider="Ryanair",
                deal_type="flight",
                matrix_context=f"{date_from} | {o_clean} -> {d_clean}",
                price_eur=45.50,
                flight_number="Ryanair FR1234",
                departure_time="09:15",
                deep_link=build_direct_airline_link("Ryanair", o_clean, d_clean, date_from, query.adults, is_direct=True)
            )]

        headers = {
            "X-RapidAPI-Key": settings.rapidapi_key,
            "X-RapidAPI-Host": settings.rapidapi_booking_host
        }
        
        try:
            async with AsyncSession(impersonate="chrome110") as session:
                url = f"https://{settings.rapidapi_booking_host}/v1/flights/search"
                
                from_code = format_location_code(origin)
                to_code = format_location_code(destination)

                # Se l'utente richiede 'Voli Diretti (Anti-Scali)', ordiniamo con BEST (che privilegia i diretti)
                # per evitare che Booking API esaurisca i risultati con voli a 1-2 scali.
                # Se l'utente accetta anche scali, ordiniamo con CHEAPEST per estrarre la tariffa minima assoluta.
                is_direct_requested = getattr(query, "direct_flights_only", True)
                order_by_val = "BEST" if is_direct_requested else "CHEAPEST"

                search_params = {
                    "depart_date": date_from,
                    "from_code": from_code,
                    "to_code": to_code,
                    "locale": "en-gb",
                    "page_number": "0",
                    "currency": "EUR",
                    "adults": str(query.adults),
                    "order_by": order_by_val,
                    "flight_type": "ONEWAY",
                    "cabin_class": "ECONOMY"
                }
                
                response = await session.get(url, params=search_params, headers=headers)
                response.raise_for_status()

                if redis_client:
                    increment_quota(redis_client, 1)

                data = response.json()
                deals = []
                for offer in data.get("flightOffers", [])[:30]:
                    try:
                        price = offer["priceBreakdown"]["total"]["units"] + (offer["priceBreakdown"]["total"]["nanos"] / 1e9)
                        if price <= 0:
                            continue
                        if query.max_price_eur and price > query.max_price_eur:
                            continue
                            
                        seg = offer.get("segments", [{}])[0]
                        legs = seg.get("legs", [])
                        if not legs:
                            continue
                        first_leg = legs[0]
                        last_leg = legs[-1]
                        is_direct = len(legs) == 1
                        
                        if is_direct_requested and not is_direct:
                            continue
                        
                        carriers = first_leg.get("carriersData", [{}])
                        airline = carriers[0].get("name") if carriers and carriers[0].get("name") else "Airline"
                        flight_num = first_leg.get("flightInfo", {}).get("flightNumber", f"FLIGHT-{str(offer.get('token'))[:5]}")
                        depart_time = first_leg.get("departureTime", "")[:16].split("T")[-1] if "T" in first_leg.get("departureTime", "") else ""
                        
                        actual_dep = first_leg.get("departureAirport", {}).get("code") or origin.replace(".AIRPORT", "").replace(".CITY", "")
                        actual_arr = last_leg.get("arrivalAirport", {}).get("code") or destination.replace(".AIRPORT", "").replace(".CITY", "")
                        
                        stops_str = ""
                        if not is_direct:
                            stop_airports = [l.get("arrivalAirport", {}).get("code") for l in legs[:-1] if l.get("arrivalAirport", {}).get("code")]
                            stop_label = f" via {', '.join(stop_airports)}" if stop_airports else ""
                            stops_str = f" ({len(legs)-1} scalo{stop_label})"
                        
                        direct_link = build_direct_airline_link(airline, actual_dep, actual_arr, date_from, query.adults, flight_num, is_direct=is_direct)
                        ctx = f"{date_from} | {actual_dep} -> {actual_arr}"
                        
                        deals.append(TravelDeal(
                            id=offer.get("token", f"{date_from}_{actual_dep}_{actual_arr}_{flight_num}"),
                            provider="Direct Carrier (0% Markup)",
                            sub_provider=airline,
                            deal_type="flight",
                            trip_type="oneway",
                            matrix_context=ctx,
                            price_eur=float(price),
                            flight_number=f"{airline} {flight_num}{stops_str}",
                            departure_time=depart_time,
                            deep_link=direct_link
                        ))
                    except Exception as ex:
                        print(f"Error parsing flight offer: {ex}")
                return deals
        except Exception as e:
            print(f"Booking Flights API Error: {e}")
            return []

    async def fetch_skyscanner(self, query: SearchQuery, redis_client=None) -> list[TravelDeal]:
        outbound_deals = await self._fetch_single_leg(
            query.origin,
            query.destination,
            query.date_from,
            query,
            redis_client=redis_client
        )

        if getattr(query, "trip_type", "ONEWAY") == "ROUND_TRIP":
            try:
                start_dt = datetime.strptime(query.date_from, "%Y-%m-%d")
                ret_dt = start_dt + timedelta(days=query.nights)
                ret_date = ret_dt.strftime("%Y-%m-%d")
            except Exception:
                ret_date = query.date_from

            return_deals = await self._fetch_single_leg(
                query.destination,
                query.origin,
                ret_date,
                query,
                redis_client=redis_client
            )
            
            from app.services.matrix import pair_round_trip_flights
            return pair_round_trip_flights(outbound_deals, return_deals, query)
        
        return outbound_deals
