from pydantic import BaseModel, Field, model_validator
from typing import List, Optional
from datetime import datetime

class SearchQuery(BaseModel):
    mode: str  # FLIGHT_ONLY, ACCOMMODATION_ONLY, COMBINED
    trip_type: str = "ONEWAY"  # ONEWAY, ROUND_TRIP
    origin: Optional[str] = ""
    destination: Optional[str] = ""
    hotel_city: Optional[str] = None
    date_from: str
    date_from_end: Optional[str] = None
    date_to: Optional[str] = None
    date_to_end: Optional[str] = None
    flexible_dates: bool = False
    nights: int = Field(default=1, ge=1)
    max_nights: Optional[int] = Field(default=None, ge=1)
    adults: int = Field(default=1, ge=1)
    min_stars: Optional[int] = None
    max_price_eur: Optional[float] = None
    max_price_hotel_eur: Optional[float] = None
    max_distance_km: Optional[float] = None
    breakfast_included: bool = False
    bed_type: Optional[str] = None  # double, twin, single
    facilities: Optional[List[str]] = None  # wifi, parking, ac, pool, fitness
    order_by: Optional[str] = "popularity"
    rooms: Optional[int] = Field(default=1, ge=1)
    direct_flights_only: bool = True
    vpn_country: Optional[str] = "AUTO"  # AUTO, IT, DEST, US, GB, ES, PL, DE, TR

    @model_validator(mode="after")
    def validate_dates(self):
        # Optional date_from_end/date_to_end keep single-date queries backward compatible while rejecting inverted bounds.
        d_from = None
        if self.date_from:
            self.date_from = self.date_from.strip()
            try:
                d_from = datetime.strptime(self.date_from, "%Y-%m-%d")
            except ValueError as err:
                raise ValueError("date_from must follow YYYY-MM-DD format") from err

        if self.date_from_end:
            self.date_from_end = self.date_from_end.strip()
            try:
                d_from_end = datetime.strptime(self.date_from_end, "%Y-%m-%d")
            except ValueError as err:
                raise ValueError("date_from_end must follow YYYY-MM-DD format") from err
            if d_from and d_from_end < d_from:
                raise ValueError("date_from_end cannot be earlier than date_from")
        
        d_to = None
        if self.date_to:
            self.date_to = self.date_to.strip()
            try:
                d_to = datetime.strptime(self.date_to, "%Y-%m-%d")
            except ValueError as err:
                raise ValueError("date_to must follow YYYY-MM-DD format") from err
            
            if d_from and d_to < d_from:
                raise ValueError("date_to cannot be earlier than date_from")

        if self.date_to_end:
            self.date_to_end = self.date_to_end.strip()
            try:
                d_to_end = datetime.strptime(self.date_to_end, "%Y-%m-%d")
            except ValueError as err:
                raise ValueError("date_to_end must follow YYYY-MM-DD format") from err
            if d_to and d_to_end < d_to:
                raise ValueError("date_to_end cannot be earlier than date_to")

        if self.max_nights is not None:
            if self.max_nights < self.nights:
                self.max_nights = self.nights
            # Cap single-range night sweeps to +5 nights so combinatorial matrix expansion stays within RapidAPI quota.
            if not self.date_to_end and (self.max_nights - self.nights > 5):
                self.max_nights = self.nights + 5

        return self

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
    deal_type: str = "single"  # single, flight, accommodation, package
    trip_type: str = "single"  # single, oneway, round_trip, package
    distance_to_center_km: Optional[float] = None
    stars: Optional[float] = None
    has_breakfast: Optional[bool] = None
    review_score: Optional[float] = None
    package_details: Optional[dict] = None
    origin: Optional[str] = None
    destination: Optional[str] = None
    return_flight_number: Optional[str] = None
    return_departure_time: Optional[str] = None
    return_deep_link: Optional[str] = None
    return_sub_provider: Optional[str] = None
    return_origin: Optional[str] = None
    return_destination: Optional[str] = None
    airbnb_deep_link: Optional[str] = None


