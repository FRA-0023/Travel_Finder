import json
from curl_cffi.requests import AsyncSession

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
                cached_str = cached.decode('utf-8') if isinstance(cached, bytes) else cached
                data = json.loads(cached_str)
                return data.get("dest_id"), data.get("dest_type", "city")
        except Exception as e:
            print(f"Redis location cache read error: {e}")

    # Not cached: query RapidAPI Booking locations
    loc_url = f"https://{host}/v1/hotels/locations"
    loc_params = {"name": search_target, "locale": "en-gb"}
    
    try:
        loc_resp = await session.get(loc_url, params=loc_params, headers=headers)
        loc_resp.raise_for_status()
        loc_data = loc_resp.json()

        if not loc_data:
            print(f"Booking.com: No location found for {search_target}")
            return None, None

        dest_id = loc_data[0].get("dest_id")
        dest_type = loc_data[0].get("dest_type", "city")

        # Save to Redis with 60 days TTL
        try:
            val_to_cache = json.dumps({"dest_id": dest_id, "dest_type": dest_type})
            if hasattr(redis_client, 'setex'):
                redis_client.setex(redis_key, 60 * 86400, val_to_cache)
            elif hasattr(redis_client, 'set'):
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
