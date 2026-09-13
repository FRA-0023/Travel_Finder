from pydantic import BaseModel
from typing import List, Optional

class SearchQuery(BaseModel):
    mode: str  # FLIGHT_ONLY, ACCOMMODATION_ONLY, COMBINED
    origin: str
    destination: str
    date: str
    return_date: Optional[str] = None
    adults: int = 1
    # Filtri Hotel
    min_stars: Optional[int] = None
    max_price_eur: Optional[float] = None

class TravelDeal(BaseModel):
    id: str
    provider: str
    price_eur: float
    required_vpn_country: Optional[str] = None
    flight_number: Optional[str] = None
    accommodation_name: Optional[str] = None
    deep_link: str
