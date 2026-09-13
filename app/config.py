from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    rapidapi_key: str = ""
    rapidapi_skyscanner_host: str = "skyscanner-api.p.rapidapi.com"
    rapidapi_booking_host: str = "booking-com.p.rapidapi.com"
    
    proxy_url: Optional[str] = None
    redis_host: str = "localhost"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
