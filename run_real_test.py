import asyncio
import os
import sys

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from app.models import SearchQuery
from app.adapters.flights import FlightAdapter
from app.config import settings

async def run():
    print(f"--- TEST REALE MVP ---")
    print(f"Chiave RapidAPI caricata: {'[PRESENTE]' if settings.rapidapi_key else '[ASSENTE - Verrà usato il mock fallback]'}")
    print(f"Proxy configurato: {'[PRESENTE]' if settings.proxy_url else '[ASSENTE]'}\n")
    
    adapter = FlightAdapter()
    query = SearchQuery(mode="FLIGHT_ONLY", origin="MXP", destination="JFK", date="2026-10-15")
    
    print("Iniziando il fetching da Skyscanner API...")
    deals = await adapter.fetch_skyscanner(query)
    
    if deals:
        for d in deals:
            print(f"Trovato: {d.provider} | Prezzo: {d.price_eur} EUR | Volo: {d.flight_number}")
    else:
        print("Nessun deal trovato o errore API.")
        
    print("\nTest completato.")

if __name__ == "__main__":
    asyncio.run(run())
