# Travel Finder

[![Language](https://img.shields.io/badge/Language-Python%203.11+-3776AB?style=flat&logo=python)](https://www.python.org/)
[![Framework](https://img.shields.io/badge/Framework-FastAPI-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Cache](https://img.shields.io/badge/Cache-Redis%20AOF-DC382D?logo=redis)](https://redis.io/)
[![Container](https://img.shields.io/badge/Container-Docker%20Compose-2496ED?logo=docker)](https://www.docker.com/)
[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=github-actions)](https://github.com/FRA-0023/Travel_Finder/actions)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Deterministic multi-date flight and accommodation search engine built with FastAPI, Redis AOF, and Docker, featuring direct carrier deep-links and RapidAPI quota guards.

## Architecture Overview

Travel Finder evaluates flexible travel windows across flights and accommodations, combines outbound/return legs and stays into ranked packages, and generates direct checkout URLs for airlines, Booking.com, and Airbnb.

```text
Client UI (Jinja2 + Alpine.js + Tailwind CSS)
  │  GET /  (templates: app/templates/index.html + components/)
  ▼
FastAPI Gateway (app/main.py, app/models.py)
  ├──► Matrix Engine (app/services/matrix.py)
  │      ├── Atomic date & dual-range permutation (capped at 14-day span, 30 combos)
  │      ├── Round-trip pairing & combined flight+accommodation packages
  │      └── Codeshare deduplication by route, date, and departure time
  ├──► Adapters
  │      ├── FlightAdapter (app/adapters/flights.py): Booking.com RapidAPI + carrier deep-links
  │      └── AccommodationAdapter (app/adapters/accommodations.py): Booking.com API + Airbnb SSR
  └──► Redis AOF State Store (fallback: in-memory DummyRedis)
         ├── Search & flight-leg cache (24h TTL)
         ├── Location & city-center cache (60-day TTL + static hub lookup + Nominatim fallback)
         ├── Monthly RapidAPI quota counter (app/services/quota.py, default 530 req/month)
         └── Deduplicated search history (app/services/history.py, max 50 items)
```

### Key Modules

- **API Gateway ([app/main.py](app/main.py)):** Serves the Jinja2 dashboard on `GET /` (with a 307 redirect from `/ui`), runs up to 2 concurrent upstream fetches via `asyncio.Semaphore(2)`, deduplicates codeshare flights, and exposes `/api/v1/search/`, `/api/v1/quota/`, and `/api/v1/history/`.
- **Validation Contracts ([app/models.py](app/models.py)):** Pydantic models (`SearchQuery`, `TravelDeal`) enforcing ISO date ordering, dual-range validation, and separate flight/hotel price caps (`max_price_eur`, `max_price_hotel_eur`).
- **Matrix & Pairing Engine ([app/services/matrix.py](app/services/matrix.py)):** Expands single dates, flexible windows, or dual outbound/return date ranges into atomic queries, pairs outbound and return legs, and builds `COMBINED` packages.
- **Flight Adapter ([app/adapters/flights.py](app/adapters/flights.py)):** Queries Booking.com RapidAPI flight endpoints, sanitizes metropolitan IATA codes (such as `MIL`, `ROM`, `LON`, `PAR`), applies point-of-sale parameters (`POS_CONFIG`), and builds direct carrier links (Ryanair, EasyJet, Wizz Air, Emirates, American Airlines, Finnair, and Google Flights fallback).
- **Accommodation Adapter ([app/adapters/accommodations.py](app/adapters/accommodations.py)):** Queries Booking.com hotel endpoints with star, distance, breakfast, bed-type, and facility filters, and fetches Airbnb listings via `curl_cffi` TLS impersonation (`AsyncSession(impersonate="chrome110")`) at zero RapidAPI quota cost.
- **Location & Urban Distance ([app/services/locations.py](app/services/locations.py)):** Resolves `dest_id` and city-center coordinates across a static hub table, Redis cache (60-day TTL), Booking.com Locations API, and OpenStreetMap Nominatim fallback, computing urban distance via Haversine with a 1.15 circuity factor.
- **Quota & History ([app/services/quota.py](app/services/quota.py), [app/services/history.py](app/services/history.py)):** Tracks monthly RapidAPI usage in Redis (blocking live upstream calls with HTTP 429 once exhausted while keeping cached searches active) and stores canonical colon-delimited search signatures for history replay.
- **Web Dashboard ([app/templates/index.html](app/templates/index.html), [app/static/](app/static/)):** Modular Jinja2 templates with Alpine.js state management, Tailwind CSS styling, IT/EN internationalization, search history drawer, and quick filters.
- **Windows Launchers ([avvia_Travel_Finder.vbs](avvia_Travel_Finder.vbs), [start_travel_finder.bat](start_travel_finder.bat)):** Starts Docker Desktop if needed, launches `docker compose up -d`, polls `http://localhost:8000/api/v1/quota/`, and opens `http://localhost:8000/`.

## Quickstart

### 1. Clone and Prepare Environment

```powershell
git clone https://github.com/FRA-0023/Travel_Finder.git
cd Travel_Finder
cp .env.example .env
```

### 2. Docker Compose (Recommended)

Launch the FastAPI container and Redis AOF container:

```powershell
docker compose up -d --build
```

Open the dashboard at `http://localhost:8000/`.

On Windows, you can also run [start_travel_finder.bat](start_travel_finder.bat) or [avvia_Travel_Finder.vbs](avvia_Travel_Finder.vbs) to automate Docker startup and open the browser automatically.

### 3. Local Python Execution

Start a local Redis instance (or run without Redis to fall back to the in-memory `DummyRedis` store), then install dependencies and start Uvicorn:

```powershell
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Configuration

Environment variables are loaded by [app/config.py](app/config.py) from `.env` (see [.env.example](.env.example)) and standard process environment variables:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `RAPIDAPI_KEY` | `""` | RapidAPI key for Booking.com API endpoints. When empty, flight search returns a mock deal and Booking hotel search returns an empty list. |
| `RAPIDAPI_BOOKING_HOST` | `booking-com.p.rapidapi.com` | RapidAPI host for flights, locations, and hotels. |
| `RAPIDAPI_SKYSCANNER_HOST` | `skyscanner-api.p.rapidapi.com` | Reserved host configuration in `.env.example`. |
| `PROXY_URL` | `None` | Optional proxy URL configuration. |
| `REDIS_HOST` | `localhost` | Redis hostname (`redis` inside `docker-compose.yml`). |
| `REDIS_PORT` | `6379` | Redis port read by `app/main.py`. |
| `RAPIDAPI_MONTHLY_LIMIT` | `530` | Monthly request limit enforced by `app/services/quota.py`. |
| `RAPIDAPI_INITIAL_BASELINE` | `0` | Initial monthly usage offset for quota tracking. |

To obtain a `RAPIDAPI_KEY`, register on [RapidAPI](https://rapidapi.com/signup), subscribe to a plan on the [Booking.com API](https://rapidapi.com/tipsters/api/booking-com), and copy the `X-RapidAPI-Key` value into `.env`.

## Testing

The test configuration in [pytest.ini](pytest.ini) targets [app/tests/](app/tests/). Run the integration suite locally:

```powershell
python -m pytest app/tests/ -v
```

CI runs the same test suite on Python 3.11 with a Redis service container via [.github/workflows/ci.yml](.github/workflows/ci.yml).

## License

Released under the [MIT License](LICENSE).

Author: Francesco Colombini ([GitHub](https://github.com/FRA-0023), [LinkedIn](https://www.linkedin.com/in/francescocolombini/))
