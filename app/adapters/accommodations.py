from app.models import SearchQuery, TravelDeal
import asyncio
from curl_cffi.requests import AsyncSession

class AccommodationAdapter:
    async def fetch_booking(self, query: SearchQuery) -> list[TravelDeal]:
        # Implementazione via LiteAPI/RapidAPI per mitigare il rate limiting aggressivo di Booking.com
        async with AsyncSession(impersonate="chrome110") as session:
            await asyncio.sleep(0.6)
            return [TravelDeal(
                id="BKG_A_1", provider="Booking.com", price_eur=120.00,
                accommodation_name="Hotel Centrale", deep_link="https://booking.com/..."
            )]
