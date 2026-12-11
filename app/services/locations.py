import json
import math
from curl_cffi.requests import AsyncSession

# ARCHITETTURA: Tabella statica a zero overhead per i centri urbani degli hub IATA principali.
# Fornisce coordinate di riferimento immediate (piazza centrale / stazione centrale) azzerando chiamate di rete.
KNOWN_CITY_CENTERS: dict[str, tuple[float, float]] = {
    # Benelux
    "amsterdam": (52.3731, 4.8926),      # Dam Square
    "rotterdam": (51.9244, 4.4777),      # Centraal
    "eindhoven": (51.4416, 5.4697),      # 18 Septemberplein
    "utrecht": (52.0907, 5.1214),        # Domtoren
    "brussels": (50.8467, 4.3528),       # Grand Place
    "bruxelles": (50.8467, 4.3528),
    "antwerp": (51.2194, 4.4025),        # Grote Markt
    "anversa": (51.2194, 4.4025),
    "ghent": (51.0543, 3.7174),          # Korenmarkt
    "gent": (51.0543, 3.7174),
    "bruges": (51.2093, 3.2247),         # Markt
    "luxembourg": (49.6116, 6.1319),     # Place Guillaume II
    # Francia
    "paris": (48.8566, 2.3522),          # Hotel de Ville
    "nice": (43.7031, 7.2661),           # Place Massena
    "lyon": (45.7640, 4.8357),           # Place Bellecour
    "marseille": (43.2965, 5.3698),      # Vieux-Port
    "bordeaux": (44.8378, -0.5792),      # Place de la Bourse
    "toulouse": (43.6047, 1.4442),       # Place du Capitole
    # UK / Irlanda
    "london": (51.5074, -0.1278),        # Trafalgar Square
    "manchester": (53.4808, -2.2426),    # St Peter's Square
    "edinburgh": (55.9533, -3.1883),     # Princes Street
    "birmingham": (52.4862, -1.8904),    # Victoria Square
    "dublin": (53.3498, -6.2603),        # Spire of Dublin
    # Italia
    "rome": (41.9028, 12.4964),          # Piazza Venezia / Termini
    "roma": (41.9028, 12.4964),
    "milan": (45.4642, 9.1900),          # Duomo di Milano
    "milano": (45.4642, 9.1900),
    "bergamo": (45.6983, 9.6773),        # Porta Nuova / Centro
    "florence": (43.7696, 11.2558),      # Piazza del Duomo
    "firenze": (43.7696, 11.2558),
    "venice": (45.4408, 12.3155),        # Piazza San Marco
    "venezia": (45.4408, 12.3155),
    "bologna": (44.4949, 11.3426),       # Piazza Maggiore
    "naples": (40.8518, 14.2681),        # Piazza Plebiscito
    "napoli": (40.8518, 14.2681),
    "turin": (45.0703, 7.6869),          # Piazza Castello
    "torino": (45.0703, 7.6869),
    "catania": (37.5079, 15.0873),       # Piazza del Duomo
    "palermo": (38.1157, 13.3615),       # Quattro Canti
    "pisa": (43.7228, 10.4017),          # Campo dei Miracoli
    # Spagna / Portogallo
    "barcelona": (41.3851, 2.1734),      # Plaça de Catalunya
    "madrid": (40.4168, -3.7038),        # Puerta del Sol
    "valencia": (39.4699, -0.3763),      # Plaça de l'Ajuntament
    "sevilla": (37.3891, -5.9845),       # Plaza Nueva
    "malaga": (36.7213, -4.4214),        # Calle Larios
    "ibiza": (38.9067, 1.4206),
    "palma": (39.5696, 2.6502),          # Plaza Mayor
    "lisbon": (38.7223, -9.1393),        # Praça do Comércio
    "porto": (41.1579, -8.6291),         # Praça da Liberdade
    "faro": (37.0179, -7.9308),
    # Germania / Austria / Svizzera
    "berlin": (52.5200, 13.4050),        # Alexanderplatz
    "munich": (48.1351, 11.5820),        # Marienplatz
    "frankfurt": (50.1109, 8.6821),      # Römerberg
    "hamburg": (53.5511, 9.9937),        # Rathausmarkt
    "vienna": (48.2082, 16.3738),        # Stephansplatz
    "zurich": (47.3769, 8.5417),         # Bürkliplatz
    "geneva": (46.2044, 6.1432),         # Place du Molard
    # Europa Est / Altro
    "warsaw": (52.2297, 21.0122),        # Plac Defilad
    "krakow": (50.0647, 19.9450),        # Rynek Główny
    "prague": (50.0755, 14.4378),        # Staroměstské náměstí
    "budapest": (47.4979, 19.0402),      # Deák Ferenc tér
    "athens": (37.9838, 23.7275),        # Syntagma Square
    "istanbul": (41.0082, 28.9784),      # Sultanahmet
    "dubai": (25.2048, 55.2708),         # Burj Khalifa / Downtown
    # USA
    "new york": (40.7128, -74.0060),     # City Hall
    "miami": (25.7617, -80.1918),
    "los angeles": (34.0522, -118.2437),
    "san francisco": (37.7749, -122.4194),
    "chicago": (41.8781, -87.6298),
    "boston": (42.3601, -71.0589)
}

def calculate_urban_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    circuity_factor: float = 1.15
) -> float:
    # ARCHITETTURA: Calcolo ortodromico sferico con formula dell'emisenoverso (Haversine).
    # STATISTICA: Applicazione del coefficiente empirico di circuità viaria (+15%, fattore 1.15)
    # per riflettere i cambi di direzione e percorsi reali pedonali o stradali urbani.
    # PERFORMANCE: Esecuzione analitica pura in CPU a latenza inferiore a un microsecondo.
    radius_earth_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    a = (math.sin(delta_phi / 2.0) ** 2 +
         math.cos(phi1) * math.cos(phi2) * (math.sin(delta_lambda / 2.0) ** 2))
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    haversine_distance = radius_earth_km * c
    return haversine_distance * circuity_factor

async def resolve_city_center_coordinates(
    search_target: str,
    redis_client=None,
    session: AsyncSession | None = None,
    headers: dict | None = None,
    host: str | None = None
) -> tuple[float | None, float | None]:
    # ARCHITETTURA: Risoluzione gerarchica a 4 livelli per coordinate del centro urbano:
    # Livello 1: Lookup statico O(1) in KNOWN_CITY_CENTERS (zero latenza, zero chiamate).
    # Livello 2: Cache persistente Redis su chiave travel:location_cache:{city}.
    # Livello 3: Coordinate fornite da Booking API (/v1/hotels/locations).
    # Livello 4: Fallback resiliente OpenStreetMap Nominatim con cache di 60 giorni.
    if not search_target:
        return None, None

    clean_target = search_target.strip().lower()

    # Livello 1: Lookup statico immediato
    if clean_target in KNOWN_CITY_CENTERS:
        return KNOWN_CITY_CENTERS[clean_target]
    for k, coords in KNOWN_CITY_CENTERS.items():
        if k in clean_target or clean_target in k:
            return coords

    # Livello 2: Cache Redis
    redis_key = f"travel:location_cache:{clean_target}"
    if redis_client:
        try:
            cached = redis_client.get(redis_key)
            if cached:
                cached_str = cached.decode("utf-8") if isinstance(cached, bytes) else cached
                data = json.loads(cached_str)
                lat = data.get("latitude")
                lng = data.get("longitude")
                if lat is not None and lng is not None:
                    return float(lat), float(lng)
        except Exception as e:
            print(f"Redis coordinates cache read error: {e}")

    # Livello 3: Booking API live (se session e host sono passati)
    if session and headers and host:
        try:
            dest_id, dest_type = await resolve_booking_location(search_target, session, headers, host, redis_client)
            if redis_client:
                cached = redis_client.get(redis_key)
                if cached:
                    cached_str = cached.decode("utf-8") if isinstance(cached, bytes) else cached
                    data = json.loads(cached_str)
                    lat = data.get("latitude")
                    lng = data.get("longitude")
                    if lat is not None and lng is not None:
                        return float(lat), float(lng)
        except Exception as e:
            print(f"Booking coordinates resolution error: {e}")

    # Livello 4: Fallback pubblico OpenStreetMap Nominatim (gratuito, zero chiavi API)
    try:
        nom_url = "https://nominatim.openstreetmap.org/search"
        nom_params = {"q": search_target, "format": "json", "limit": "1"}
        nom_headers = {"User-Agent": "TravelFinder/2.0 (travel-bot-service)"}

        async def _query_osm():
            if session:
                return await session.get(nom_url, params=nom_params, headers=nom_headers, timeout=5)
            async with AsyncSession(impersonate="chrome110") as temp_sess:
                return await temp_sess.get(nom_url, params=nom_params, headers=nom_headers, timeout=5)

        nom_resp = await _query_osm()
        if nom_resp.status_code == 200:
            nom_data = nom_resp.json()
            if nom_data and isinstance(nom_data, list):
                lat = float(nom_data[0].get("lat"))
                lng = float(nom_data[0].get("lon"))
                if redis_client:
                    try:
                        val_to_cache = json.dumps({"latitude": lat, "longitude": lng})
                        if hasattr(redis_client, "setex"):
                            redis_client.setex(redis_key, 60 * 86400, val_to_cache)
                        elif hasattr(redis_client, "set"):
                            redis_client.set(redis_key, val_to_cache)
                    except Exception:
                        pass
                return lat, lng
    except Exception as e:
        print(f"OSM Nominatim resolution fallback error: {e}")

    return None, None

# Persistent location resolution with Redis cache (TTL: 60 days)
async def resolve_booking_location(
    search_target: str,
    session: AsyncSession,
    headers: dict,
    host: str,
    redis_client
) -> tuple[str | None, str | None]:
    if not search_target:
        return None, None

    clean_target = search_target.strip().lower()
    redis_key = f"travel:location_cache:{clean_target}"

    # Check Redis cache first
    if redis_client:
        try:
            cached = redis_client.get(redis_key)
            if cached:
                cached_str = cached.decode("utf-8") if isinstance(cached, bytes) else cached
                data = json.loads(cached_str)
                return data.get("dest_id"), data.get("dest_type", "city")
        except Exception as e:
            print(f"Redis location cache read error: {e}")

    # Not cached: query RapidAPI Booking locations
    loc_url = f"https://{host}/v1/hotels/locations"
    loc_params = {"name": search_target, "locale": "en-gb"}
    
    try:
        loc_resp = await session.get(loc_url, params=loc_params, headers=headers, timeout=15)
        loc_resp.raise_for_status()
        loc_data = loc_resp.json()

        if not loc_data:
            print(f"Booking.com: No location found for {search_target}")
            return None, None

        dest_id = loc_data[0].get("dest_id")
        dest_type = loc_data[0].get("dest_type", "city")
        latitude = loc_data[0].get("latitude")
        longitude = loc_data[0].get("longitude")

        # Save to Redis with 60 days TTL, compreso di coordinate se fornite dall'API
        try:
            cache_payload = {"dest_id": dest_id, "dest_type": dest_type}
            if latitude is not None and longitude is not None:
                cache_payload["latitude"] = float(latitude)
                cache_payload["longitude"] = float(longitude)
            val_to_cache = json.dumps(cache_payload)
            if hasattr(redis_client, "setex"):
                redis_client.setex(redis_key, 60 * 86400, val_to_cache)
            elif hasattr(redis_client, "set"):
                redis_client.set(redis_key, val_to_cache)
        except Exception as e:
            print(f"Redis location cache save error: {e}")

        # Also increment quota count for the live location lookup
        from app.services.quota import increment_quota
        increment_quota(redis_client, 1)

        return dest_id, dest_type
    except Exception as e:
        print(f"Error querying Booking location for {search_target}: {e}")
        return None, None
