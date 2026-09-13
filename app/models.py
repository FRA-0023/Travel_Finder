from pydantic import BaseModel
from typing import List, Optional

class SearchQuery(BaseModel):
    mode: str  # FLIGHT_ONLY, ACCOMMODATION_ONLY, COMBINED
    origin: str
    destination: str
    hotel_city: Optional[str] = None
    date_from: str
    date_to: Optional[str] = None
    nights: int = 1
    adults: int = 1
    # Filtri Hotel
    min_stars: Optional[int] = None
    max_price_eur: Optional[float] = None
    order_by: Optional[str] = "popularity"
    rooms: Optional[int] = 1
    direct_flights_only: bool = True

class TravelDeal(BaseModel):
    id: str
    provider: str
    sub_provider: Optional[str] = None
    matrix_context: Optional[str] = None
    price_eur: float
    required_vpn_country: Optional[str] = None
    flight_number: Optional[str] = None
    departure_time: Optional[str] = None
    accommodation_name: Optional[str] = None
    deep_link: str
