from app.models import SearchQuery, TravelDeal
from app.config import settings
import asyncio
from curl_cffi.requests import AsyncSession

def build_direct_airline_link(airline: str, origin: str, destination: str, date: str, adults: int) -> str:
    o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
    d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
    air_low = (airline or "").lower()
    
    if "ryanair" in air_low:
        return (
            f"https://www.ryanair.com/it/it/trip/flights/select?"
            f"originIata={o_clean}&destinationIata={d_clean}&dateOut={date}&adults={adults}"
            f"&isConnectedFlight=false&isReturn=false&discount=0"
            f"&tpStartDate={date}&tpAdults={adults}&tpOriginIata={o_clean}&tpDestinationIata={d_clean}"
            f"&tpIsConnectedFlight=false&tpIsReturn=false"
        )
    elif "easyjet" in air_low:
        return f"https://www.easyjet.com/it/buy/flights?origin={o_clean}&destination={d_clean}&outboundDate={date}&adults={adults}"
    elif "wizz" in air_low:
        return f"https://wizzair.com/it-it/booking/select-flight/{o_clean}/{d_clean}/{date}/null/{adults}/0/0/null"
    elif "emirates" in air_low:
        return f"https://www.emirates.com/it/italian/book/?from={o_clean}&to={d_clean}&departureDate={date}"
    else:
        # Per tutti gli altri vettori: Google Flights diretto senza markup OTA
        return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20oneway"

KNOWN_METRO_CODES = {"MIL", "ROM", "LON", "PAR", "NYC", "BER", "WAS", "CHI", "TYO", "STO", "MOW", "RIO", "SAO", "BUE"}

def format_location_code(raw_code: str) -> str:
    c = raw_code.strip().upper()
    if "." in c:
        return c
    if c in KNOWN_METRO_CODES:
        return f"{c}.CITY"
    return f"{c}.AIRPORT"

class FlightAdapter:
    async def fetch_skyscanner(self, query: SearchQuery) -> list[TravelDeal]:
        if not settings.rapidapi_key:
            await asyncio.sleep(0.4)
            return [TravelDeal(
                id="SKY_F_1", provider="Skyscanner (Mock)", deal_type="flight", price_eur=45.50,
                flight_number="FR1234", deep_link="https://skyscanner.net/..."
            )]

        headers = {
            "X-RapidAPI-Key": settings.rapidapi_key,
            "X-RapidAPI-Host": settings.rapidapi_booking_host
        }
        
        try:
            async with AsyncSession(impersonate="chrome110") as session:
                url = f"https://{settings.rapidapi_booking_host}/v1/flights/search"
                
                origin = format_location_code(query.origin)
                destination = format_location_code(query.destination)

                search_params = {
                    "depart_date": query.date_from,
                    "from_code": origin,
                    "to_code": destination,
                    "locale": "en-gb",
                    "page_number": "0",
                    "currency": "EUR",
                    "adults": str(query.adults),
                    "order_by": "BEST",
                    "flight_type": "ONEWAY",
                    "cabin_class": "ECONOMY"
                }
                
                response = await session.get(url, params=search_params, headers=headers)
                response.raise_for_status()
                data = response.json()
                
                deals = []
                for offer in data.get("flightOffers", [])[:15]:
                    try:
                        price = offer["priceBreakdown"]["total"]["units"] + (offer["priceBreakdown"]["total"]["nanos"] / 1e9)
                        if price <= 0:
                            continue
                        if query.max_price_eur and price > query.max_price_eur:
                            continue
                            
                        seg = offer.get("segments", [{}])[0]
                        legs = seg.get("legs", [{}])
                        leg = legs[0] if legs else {}
                        
                        # Filtro Anti-Scali: se l'utente vuole voli diretti, scarta chi ha più tratte (es. scali a Dubai)
                        if getattr(query, "direct_flights_only", True) and len(legs) > 1:
                            continue
                        
                        carriers = leg.get("carriersData", [{}])
                        airline = carriers[0].get("name") if carriers and carriers[0].get("name") else "Airline"
                        flight_num = leg.get("flightInfo", {}).get("flightNumber", f"FLIGHT-{str(offer.get('token'))[:5]}")
                        depart_time = leg.get("departureTime", "")[:16].split("T")[-1] if "T" in leg.get("departureTime", "") else ""
                        
                        # Rileva aeroporti effettivi di decollo e atterraggio (fondamentale per codici metro come MIL o LON)
                        actual_dep = leg.get("departureAirport", {}).get("code") or origin.replace(".AIRPORT", "").replace(".CITY", "")
                        actual_arr = leg.get("arrivalAirport", {}).get("code") or destination.replace(".AIRPORT", "").replace(".CITY", "")
                        
                        # Link diretto al sito del vettore (0% commissioni Booking) usando gli aeroporti fisici
                        direct_link = build_direct_airline_link(airline, actual_dep, actual_arr, query.date_from, query.adults)
                            
                        ctx = f"{query.date_from} | {actual_dep} -> {actual_arr}"
                        
                        deals.append(TravelDeal(
                            id=offer.get("token", f"{query.date_from}_{actual_dep}_{actual_arr}_{flight_num}"),
                            provider="Direct Carrier (0% Markup)",
                            sub_provider=airline,
                            deal_type="flight",
                            matrix_context=ctx,
                            price_eur=float(price),
                            flight_number=f"{airline} {flight_num}",
                            departure_time=depart_time,
                            deep_link=direct_link
                        ))
                    except Exception as ex:
                        print(f"Error parsing flight offer: {ex}")
                return deals
        except Exception as e:
            print(f"Booking Flights API Error: {e}")
            return []

    async def fetch_google_flights(self, query: SearchQuery) -> list[TravelDeal]:
        async with AsyncSession(impersonate="chrome110") as session:
            await asyncio.sleep(0.5)
            return [TravelDeal(
                id="GF_F_1", provider="Google Flights", price_eur=39.99,
                flight_number="FR1234", deep_link="https://google.com/flights/..."
            )]
