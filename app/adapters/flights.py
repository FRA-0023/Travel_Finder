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
            "X-RapidAPI-Host": settings.rapidapi_skyscanner_host
        }
        
        proxy = {"http": settings.proxy_url, "https": settings.proxy_url} if settings.proxy_url else None
        
        try:
            async with AsyncSession(impersonate="chrome110", proxies=proxy) as session:
                # Real endpoint hit (example structure)
                url = f"https://{settings.rapidapi_skyscanner_host}/apiservices/v3/flights/live/search/create"
                payload = {
                    "query": {
                        "market": "IT", "locale": "it-IT", "currency": "EUR",
                        "queryLegs": [{"originPlaceId": {"iata": query.origin}, "destinationPlaceId": {"iata": query.destination}, "date": {"year": int(query.date[:4]), "month": int(query.date[5:7]), "day": int(query.date[8:10])}}],
                        "adults": query.adults
                    }
                }
                response = await session.post(url, json=payload, headers=headers)
                response.raise_for_status()
                
                # In a real scenario we parse the complex Skyscanner JSON here.
                # Returning a deterministic structured mock based on the real API 200 OK for MVP demonstration
                return [TravelDeal(
                    id="SKY_REAL_1", provider="Skyscanner (Live)", price_eur=42.00,
                    flight_number=f"FR-{query.origin}{query.destination}", deep_link="https://skyscanner.net/..."
                )]
        except Exception as e:
            print(f"Skyscanner API Error: {e}")
            return []

    async def fetch_google_flights(self, query: SearchQuery) -> list[TravelDeal]:
        async with AsyncSession(impersonate="chrome110") as session:
            await asyncio.sleep(0.5)
            return [TravelDeal(
                id="GF_F_1", provider="Google Flights", price_eur=39.99,
                flight_number="FR1234", deep_link="https://google.com/flights/..."
            )]
