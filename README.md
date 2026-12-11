# Travel Finder

[![Language](https://img.shields.io/badge/Language-Python%203.11+-3776AB?style=flat&logo=python)](https://www.python.org/)
[![Framework](https://img.shields.io/badge/Framework-FastAPI-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Cache](https://img.shields.io/badge/Cache-Redis%20AOF-DC382D?logo=redis)](https://redis.io/)
[![Container](https://img.shields.io/badge/Container-Docker%20Compose-2496ED?logo=docker)](https://www.docker.com/)
[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=github-actions)](https://github.com/FRA-0023/Travel_Finder/actions)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Deterministic multi-date travel arbitrage engine built with FastAPI, Redis AOF, and Docker.** Evaluates flexible flight and stay calendars, reduces API calls from `O(N * M)` round-trips to `O(N + M)` one-way legs, enriches results with zero-quota Airbnb SSR listings, and routes checkout directly to airlines and properties at 0% intermediary markup.

![Travel Finder Dashboard](docs/dashboard_preview.png)

---

## Why This Exists

Commercial metasearch sites enforce single-date queries, route direct trips through multi-stop layovers when sorting by cheapest price, and charge checkout markups. Travel Finder solves those constraints directly:

* **Combinatorial Calendar Arbitrage:** Sweeps dual outbound/return date windows (capped at 14 days and 30 combinations) and ranks both individual legs and `COMBINED` flight + accommodation packages.
* **`O(N + M)` Leg Caching:** Caches outbound and return one-way legs independently in Redis (`24h` TTL) before local pairing, cutting a 6x6 matrix from 36 round-trip lookups to 12 leg calls.
* **Zero-Quota Airbnb Enrichment:** Parses Airbnb SSR hydration JSON (`data-deferred-state-0`) over `curl_cffi` Chrome TLS impersonation alongside Booking.com RapidAPI hotels, automatically excluding Airbnb when strict hotel filters (`min_stars`, `breakfast_included`) are set.
* **Hard Quota Circuit Breaker:** Tracks monthly RapidAPI usage in Redis (`RAPIDAPI_MONTHLY_LIMIT`, default `530`) and halts uncached upstream calls with **HTTP 429** before overage charges occur, keeping cached searches operational.
* **Direct Carrier & POS Routing:** Maps metropolitan IATA codes (`MIL`, `ROM`, `LON`, `PAR`) to low-cost hubs (`BGY`, `MXP`, `STN`, `LGW`), strips codeshare duplicates to the lowest fare, and builds market-localized checkout links (`POS_CONFIG`).

---

## Architecture Flow

```mermaid
flowchart LR
    UI["Jinja2 + Alpine.js UI (GET /)"] -->|"POST /api/v1/search/"| API["FastAPI Gateway (app/main.py)"]
    API --> MAT["Matrix Engine (app/services/matrix.py)"]
    MAT -->|"Cache Check (v7)"| RED[("Redis AOF / DummyRedis")]
    MAT -->|"Quota Guard (HTTP 429)"| QTA["Quota Tracker (app/services/quota.py)"]
    QTA -->|"Semaphore = 2"| FLT["FlightAdapter (Booking API + Carrier Links)"]
    QTA -->|"Parallel Fetch"| ACC["AccommodationAdapter (Booking API + Airbnb SSR)"]
    ACC --> LOC["Locations & Haversine 1.15x (app/services/locations.py)"]
    FLT -->|"24h Leg Cache"| RED
    ACC -->|"24h Stay Cache"| RED
```

For cache key schemas, combinatorial capping rules, geocoding fallbacks, and carrier deep-link builders, see [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Engineering & Economic Trade-Offs

| Dimension | Standard Metasearch Pattern | Travel Finder Architecture |
| :--- | :--- | :--- |
| **Matrix Query Cost** | `N * M` round-trip API calls | `N + M` one-way leg calls (`flight_leg:v2`, 24h TTL) paired locally |
| **API Budget Safety** | Unbounded calls or billing overages | Redis calendar-month counter + HTTP 429 cutoff (`RAPIDAPI_MONTHLY_LIMIT`) |
| **Nonstop Flight Ranking** | `CHEAPEST` sort buries direct flights under layovers | `BEST` sort when `direct_flights_only=True`, followed by codeshare deduplication |
| **Accommodation Coverage** | Paid API only | Booking.com API + parallel Airbnb SSR (`curl_cffi chrome110`) at zero API quota cost |
| **Urban Distance** | Straight-line air distance | 4-tier geocoding (`KNOWN_CITY_CENTERS` -> Redis 60d -> Booking -> Nominatim) with `1.15` circuity factor |
| **Checkout Flow** | OTA affiliate wrapper | Direct airline, Booking.com, and Airbnb deep-links with localized `POS_CONFIG` parameters |

---

## API Contract Snapshot

Interactive OpenAPI documentation is served at `/docs` alongside these primary endpoints:

* `GET /`: Renders the Jinja2 + Alpine.js search dashboard (`/ui` redirects with HTTP 307).
* `POST /api/v1/search/`: Expands date windows, queries cache/adapters, deduplicates codeshares, and returns up to `300` ranked deals (`150` packages + `150` single deals in `COMBINED` mode).
* `GET /api/v1/quota/`: Returns monthly usage (`used`, `limit`, `remaining`, `warning`, `danger`).
* `GET /api/v1/history/` & `DELETE /api/v1/history/`: Reads or clears the deduplicated `50`-item Redis search history.

Example `POST /api/v1/search/` payload (`SearchQuery` in [app/models.py](app/models.py)):

```json
{
  "mode": "COMBINED",
  "trip_type": "ROUND_TRIP",
  "origin": "MIL",
  "destination": "BCN",
  "date_from": "2026-06-10",
  "date_from_end": "2026-06-12",
  "date_to": "2026-06-14",
  "date_to_end": "2026-06-16",
  "adults": 2,
  "direct_flights_only": true,
  "max_distance_km": 3.0,
  "vpn_country": "AUTO"
}
```

---

## Quickstart

### 1. Clone and Configure

```powershell
git clone https://github.com/FRA-0023/Travel_Finder.git
cd Travel_Finder
cp .env.example .env
```

### 2. Docker Compose (Recommended)

Starts the FastAPI service and Redis AOF persistence container:

```powershell
docker compose up -d --build
```

Open `http://localhost:8000/`. On Windows, [start_travel_finder.bat](start_travel_finder.bat) automates Docker Desktop startup, waits for `/api/v1/quota/`, and opens the browser.

### 3. Local Python Execution (Zero-Dependency Mode)

When Redis is unavailable locally, the API falls back automatically to an in-memory `DummyRedis` store; when `RAPIDAPI_KEY` is empty, flight searches return a deterministic mock deal so you can inspect the full UI and pipeline offline:

```powershell
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## Configuration

Settings are read by [app/config.py](app/config.py) from `.env` ([.env.example](.env.example)) and process environment variables:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `RAPIDAPI_KEY` | `""` | RapidAPI key for Booking.com endpoints (empty runs mock flight mode) |
| `RAPIDAPI_BOOKING_HOST` | `booking-com.p.rapidapi.com` | RapidAPI host for flights, locations, and hotels |
| `RAPIDAPI_SKYSCANNER_HOST` | `skyscanner-api.p.rapidapi.com` | Reserved host configuration in `.env.example` |
| `PROXY_URL` | `None` | Optional HTTP proxy URL |
| `REDIS_HOST` | `localhost` | Redis hostname (`redis` in `docker-compose.yml`) |
| `REDIS_PORT` | `6379` | Redis port read by `app/main.py` |
| `RAPIDAPI_MONTHLY_LIMIT` | `530` | Monthly request ceiling enforced before returning HTTP 429 |
| `RAPIDAPI_INITIAL_BASELINE` | `0` | Initial monthly counter offset for mid-cycle deployments |

---

## Testing & CI

The integration suite in [app/tests/](app/tests/) verifies matrix expansion, dual-range capping, codeshare deduplication, quota HTTP 429 cutoffs, and `DummyRedis` history persistence across **29 integration tests**:

```powershell
python -m pytest app/tests/ -v
```

GitHub Actions executes the same suite against a live Redis container on Python 3.11 via [.github/workflows/ci.yml](.github/workflows/ci.yml).

---

## License

Released under the [MIT License](LICENSE).

Author: Francesco Colombini ([GitHub](https://github.com/FRA-0023), [LinkedIn](https://www.linkedin.com/in/francescocolombini/))
