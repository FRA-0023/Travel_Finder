from app.models import SearchQuery, TravelDeal
from app.config import settings
import asyncio
from curl_cffi.requests import AsyncSession

class AccommodationAdapter:
    async def fetch_booking(self, query: SearchQuery) -> list[TravelDeal]:
        if not settings.rapidapi_key:
            return []

        headers = {
            "X-RapidAPI-Key": settings.rapidapi_key,
            "X-RapidAPI-Host": settings.rapidapi_booking_host
        }
        
        # Step 1: Resolve Location (IATA/City to dest_id)
        # Booking.com requires internal IDs. We do a quick location lookup first.
        try:
            async with AsyncSession(impersonate="chrome110") as session:
                loc_url = f"https://{settings.rapidapi_booking_host}/v1/hotels/locations"
                loc_params = {"name": query.destination, "locale": "en-gb"}
                loc_resp = await session.get(loc_url, params=loc_params, headers=headers)
                loc_resp.raise_for_status()
                loc_data = loc_resp.json()
                
                if not loc_data:
                    print(f"Booking.com: No location found for {query.destination}")
                    return []
                
                # Prendi il primo risultato (città)
                dest_id = loc_data[0].get("dest_id")
                dest_type = loc_data[0].get("dest_type", "city")

                # Costruisci i filtri dinamici (stelle)
                cat_filters = []
                if query.min_stars:
                    # Mappa min_stars alle classi booking (es: class::3, class::4, class::5)
                    cat_filters = [f"class::{s}" for s in range(query.min_stars, 6)]
                
                categories_str = ",".join(cat_filters) if cat_filters else ""

                # Determina la data di checkout (se assente, +1 giorno)
                from datetime import datetime, timedelta
                checkin = query.date
                checkout = query.return_date
                if not checkout:
                    checkin_dt = datetime.strptime(checkin, "%Y-%m-%d")
                    checkout = (checkin_dt + timedelta(days=1)).strftime("%Y-%m-%d")

                search_params = {
                    "page_number": "0",
                    "dest_type": dest_type,
                    "dest_id": dest_id,
                    "units": "metric",
                    "checkin_date": checkin,
                    "checkout_date": checkout,
                    "room_number": "1",
                    "adults_number": str(query.adults),
                    "locale": "en-gb",
                    "filter_by_currency": "EUR",
                    "order_by": "popularity"
                }
                
                if categories_str:
                    search_params["categories_filter_ids"] = categories_str

                search_url = f"https://{settings.rapidapi_booking_host}/v1/hotels/search"
                search_resp = await session.get(search_url, params=search_params, headers=headers)
                search_resp.raise_for_status()
                
                results = search_resp.json().get("result", [])
                
                deals = []
                for hotel in results:
                    name = hotel.get("hotel_name")
                    price = float(hotel.get("min_total_price", 0))
                    
                    if not name or price <= 0:
                        continue
                    
                    # Filtra per prezzo massimo se impostato
                    if query.max_price_eur and price > query.max_price_eur:
                        continue
                        
                    deals.append(TravelDeal(
                        id=f"BKG_{hotel.get('hotel_id')}",
                        provider="Booking.com",
                        price_eur=price,
                        accommodation_name=name,
                        deep_link=hotel.get("url", "https://booking.com")
                    ))
                    
                    if len(deals) >= 10: # Limit to top 10
                        break
                
                return deals
        except Exception as e:
            print(f"Booking API Error: {e}")
            return []
