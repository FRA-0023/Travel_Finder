# System Architecture

Travel Finder is a FastAPI and Redis AOF service designed to execute flexible multi-date travel matrix searches within strict third-party API quota limits while routing users directly to airline and accommodation checkout pages.

## 1. Request Lifecycle and Concurrency Topology

```mermaid
flowchart TD
    UI["Jinja2 + Alpine.js UI (GET /)"] -->|"POST /api/v1/search/"| GW["FastAPI Gateway (app/main.py)"]
    GW -->|"Pydantic Validation"| VAL["SearchQuery Contract (app/models.py)"]
    VAL -->|"Date & Route Expansion"| MAT["Matrix Engine (app/services/matrix.py)"]
    MAT -->|"Check v7 Search Cache"| RED[("Redis AOF / DummyRedis")]
    MAT -->|"Cache Miss: Quota Check"| QTA["Quota Circuit Breaker (app/services/quota.py)"]
    QTA -->|"Remaining == 0"| E429["HTTP 429 (Cached Queries Stay Active)"]
    QTA -->|"Remaining > 0 (Semaphore = 2)"| ADP["Concurrent Fetchers"]
    ADP --> FLT["FlightAdapter (app/adapters/flights.py)"]
    ADP --> BKG["Booking Hotels (app/adapters/accommodations.py)"]
    ADP --> ABN["Airbnb SSR Scraper (curl_cffi chrome110)"]
    FLT -->|"24h Leg Cache (flight_leg:v2)"| RED
    BKG -->|"60d Location Cache"| LOC["Locations & Haversine (app/services/locations.py)"]
    ABN -->|"24h Listing Cache (airbnb:cache:v2)"| RED
    ADP --> DEDUP["Codeshare Deduplication & Package Pairing"]
    DEDUP -->|"300-Item Capped Response"| UI
```

### Key Execution Invariants
1. **Shared TLS Session Lifespan (`app/main.py`):** A single `curl_cffi.requests.AsyncSession(impersonate="chrome110")` instance is created in the FastAPI lifespan context and shared across adapters to reuse TLS connections.
2. **Bounded Upstream Concurrency (`asyncio.Semaphore(2)`):** Live upstream fetches are capped at 2 concurrent workers with a `0.25s` inter-batch delay when multiple uncached queries run, preventing burst throttling from RapidAPI.
3. **Zero-Dependency Local Fallback (`DummyRedis`):** At startup, the service attempts 3 short-timeout Redis pings (`0.5s` connect, `1.5s` socket). When Redis is unreachable (offline Windows runs or isolated CI/tests), it falls back transparently to an in-memory `DummyRedis` implementation supporting `get`, `set`, `setex`, `incrby`, `lpush`, `rpush`, `lrange`, `ltrim`, and `delete`.

---

## 2. Combinatorial Matrix & `O(N + M)` Leg Caching

Naive metasearch implementations query full round-trip combinations across `N` outbound dates and `M` return dates, requiring `N * M` upstream calls (for example, 6 outbound dates paired with 6 return dates generate 36 round-trip searches).

Travel Finder decouples flight acquisition into independent one-way legs inside `FlightAdapter` and `matrix.py`:

* **Leg-Level Cache Key (`flight_leg:v2`):** Each outbound and return leg is cached in Redis for **24 hours (`86400s`)** under `flight_leg:v2:{from_code}:{to_code}:{date_from}:A{adults}:D{direct}:VPN{active_vpn}`. Querying 6 outbound dates and 6 return dates executes `6 + 6 = 12` upstream leg calls, then `pair_round_trip_flights()` assembles valid return pairings locally in memory.
* **Window & Combination Bounds (`app/models.py`, `app/services/matrix.py`):**
  * Single-range night sweeps (`max_nights - nights`) are capped at **+5 nights** inside `SearchQuery.validate_dates()`.
  * Both dual-range windows (`date_from_end`, `date_to_end`) and legacy flexible windows are capped at **14 days**.
  * Dual-range date combinations are capped at **30 pairs**; when a sweep exceeds 30 combinations, `expand_atomic_queries()` ranks pairs by proximity to the mean stay duration to retain core calendar coverage.
* **Codeshare & Response Budget (`app/main.py`):** Flights sharing route, date, and departure/return timestamps are collapsed into the lowest fare while preserving partner carrier names in `sub_provider`. In `COMBINED` mode, the 300-item response cap is split evenly (`150` ranked packages + `150` single deals) so single-leg flights cannot crowd out multi-leg packages.

---

## 3. Redis Keyspace & Quota Circuit Breaker

| Key Pattern | TTL | Purpose |
| :--- | :--- | :--- |
| `search:v7:{mode}:{trip_type}:...` | `86400s` (24h) | Full filter-aware query result cache (includes mode, route, hotel city, POS, dates, passengers, price/distance/star/facility/bed/breakfast filters) |
| `flight_leg:v2:{from}:{to}:{date}:...` | `86400s` (24h) | Reusable one-way flight leg cache across round-trip and matrix combinations |
| `airbnb:cache:v2:{city}:{in}:{out}:{a}:{r}` | `86400s` (24h) | Cached Airbnb SSR listings with post-filter evaluation on price and urban distance |
| `travel:location_cache:{target}` | `5184000s` (60d) | Booking.com `dest_id`, `dest_type`, and city-center coordinates |
| `travel:rapidapi:monthly_usage:{YYYY-MM}` | Persistent (AOF) | Monthly API counter keyed by calendar month for automatic rollover (`RAPIDAPI_MONTHLY_LIMIT`, default `530`, plus `RAPIDAPI_INITIAL_BASELINE`) |
| `travel:search_history` | Persistent (AOF) | Deduplicated FIFO list capped at `50` items using canonical colon-delimited signatures (`get_query_signature`) |

When `remaining <= 0`, `POST /api/v1/search/` returns **HTTP 429** for uncached queries while continuing to serve all Redis-cached searches with zero upstream calls.

---

## 4. Multi-Source Acquisition & Zero-Quota Airbnb

1. **Booking.com Flights & Hotels (`app/adapters/flights.py`, `app/adapters/accommodations.py`):** Queries RapidAPI endpoints under `RAPIDAPI_BOOKING_HOST`. When `direct_flights_only=True`, flight queries request `order_by="BEST"` because Booking's `CHEAPEST` sort fills page 0 with multi-stop itineraries and hides nonstop flights.
2. **Airbnb SSR Hydration (`fetch_airbnb`):** Fetches `https://www.airbnb.it/s/{city}/homes` via `curl_cffi` (`impersonate="chrome110"`) and parses `<script id="data-deferred-state-0">` (falling back to `niobeClientData`) at zero RapidAPI quota cost. Listings resolve base64 `DemandStayListing` IDs, extract total prices (including `explanationData` fallbacks), normalize 5-point ratings to Booking.com's 10-point scale, and are excluded automatically when strict hotel filters (`min_stars > 0` or `breakfast_included=True`) are active.

---

## 5. Geocoding Waterfall & Urban Distance

`resolve_city_center_coordinates()` (`app/services/locations.py`) resolves city-center coordinates across four tiers before computing distance:

1. **Static Hub Table (`KNOWN_CITY_CENTERS`):** Instant zero-network lookup covering major European and US hubs (for example, Dam Square for Amsterdam, Duomo for Milan, Grand Place for Brussels).
2. **Redis Cache (`travel:location_cache:{target}`):** 60-day TTL lookup.
3. **Booking.com Locations API (`/v1/hotels/locations`):** Populates both `dest_id` and coordinates in Redis.
4. **OpenStreetMap Nominatim Fallback:** Free geocoding query cached for 60 days when Booking coordinates are unavailable.

`calculate_urban_distance_km()` scales great-circle Haversine distance (`R = 6371.0 km`) by a **1.15 urban circuity factor** to approximate real street-grid distance rather than straight-line air miles.

---

## 6. Direct Carrier Deep-Links & Point-of-Sale Routing

`build_direct_airline_link()` (`app/adapters/flights.py`) generates direct booking URLs parameterized by carrier market (`POS_CONFIG`) for Ryanair, EasyJet, Wizz Air, Emirates, American Airlines, Finnair, ITA Airways, TAP, British Airways, Iberia, and Air Serbia, falling back to Google Flights for uncovered carriers.

Because low-cost booking engines reject generic metropolitan IATA codes (`MIL`, `ROM`, `LON`, `PAR`), `sanitize_iata()` maps them to carrier-specific hubs (`CARRIER_METRO_HUBS`: e.g., Ryanair `MIL -> BGY`, `LON -> STN`; EasyJet `MIL -> MXP`, `LON -> LGW`) or routes the query to Google Flights with the active `gl`/`hl` locale parameters. For domestic Italian itineraries under `AUTO`/`DEST` POS mode, flight searches default to `ES` POS and accommodation searches default to `US` POS to surface non-domestic market pricing.
