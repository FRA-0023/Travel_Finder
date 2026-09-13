from app.models import SearchQuery, TravelDeal
from app.config import settings
import asyncio
from curl_cffi.requests import AsyncSession

class FlightAdapter:
    async def fetch_skyscanner(self, query: SearchQuery) -> list[TravelDeal]:
        if not settings.rapidapi_key:
            # Fallback mock for local development without credentials
            await asyncio.sleep(0.4)
            return [TravelDeal(
                id="SKY_F_1", provider="Skyscanner (Mock)", price_eur=45.50,
                flight_number="FR1234", deep_link="https://skyscanner.net/..."
            )]

        headers = {
            "X-RapidAPI-Key": settings.rapidapi_key,
            "X-RapidAPI-Host": settings.rapidapi_booking_host # Riusiamo lo stesso host di Booking!
        }
        
        try:
            async with AsyncSession(impersonate="chrome110") as session:
                url = f"https://{settings.rapidapi_booking_host}/v1/flights/search"
                
                # Booking API richiede il suffisso .AIRPORT o .CITY per la location (es. MXP.AIRPORT)
                origin = query.origin if "." in query.origin else f"{query.origin}.AIRPORT"
                destination = query.destination if "." in query.destination else f"{query.destination}.AIRPORT"

                search_params = {
                    "depart_date": query.date,
                    "from_code": origin,
                    "to_code": destination,
                    "locale": "en-gb",
                    "page_number": "0",
                    "currency": "EUR",
                    "adults": str(query.adults),
                    "order_by": "BEST",
                    "flight_type": "ONEWAY" if not query.return_date else "ROUNDTRIP"
                }
                
                if query.return_date:
                    search_params["return_date"] = query.return_date

                response = await session.get(url, params=search_params, headers=headers)
                response.raise_for_status()
                data = response.json()
                
                # Parsing basilare della risposta dei voli di Booking
                deals = []
                results = data.get("flightOffers", []) if isinstance(data, dict) else []
                for flight in results[:10]:
                    price_info = flight.get("priceBreakdown", {}).get("total", {})
                    price = float(price_info.get("units", 0)) + float(price_info.get("nanos", 0)) / 1_000_000_000
                    
                    if price <= 0:
                        continue
                        
                    # Estrae il nome o codice volo base se disponibile
                    segments = flight.get("segments", [{}])
                    flight_num = segments[0].get("flightNumber", f"FLIGHT-{flight.get('token', 'UKN')[:5]}")
                    
                    deals.append(TravelDeal(
                        id=flight.get("token", "UKN"),
                        provider="Booking.com Flights",
                        price_eur=price,
                        flight_number=str(flight_num),
                        deep_link=f"https://booking.com"  # O link diretto se fornito da API
                    ))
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
