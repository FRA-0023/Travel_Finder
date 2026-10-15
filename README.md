# ✈️ Travel Finder: Deterministic Travel Arbitrage & Matrix Engine

[![Language](https://img.shields.io/badge/Language-Python%203.11+-3776AB?style=flat&logo=python)](https://www.python.org/)
[![Framework](https://img.shields.io/badge/Framework-FastAPI-009688?logo=fastapi)](https://fastapi.tiangolo.com/)
[![Cache](https://img.shields.io/badge/Cache-Redis%20AOF-DC382D?logo=redis)](https://redis.io/)
[![Container](https://img.shields.io/badge/Container-Docker%20Compose-2496ED?logo=docker)](https://www.docker.com/)
[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=github-actions)](https://github.com/FRA-0023/Travel_Finder/actions)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> Deterministic multi-date travel comparison, combinatorial arbitrage, and direct carrier checkout engine bypassing OTA markups with zero commission leakage.

---

## 🎯 Executive Summary

Online Travel Agencies (OTAs) and commercial metasearch portals intentionally distort travel procurement: they enforce rigid single-date queries, hide point-to-point price arbitrage across flexible calendar windows, inject opaque commission markups, and route direct flights through inefficient intermediate layovers to inflate margins.

**Travel Finder** eliminates intermediary capture through algorithmic disintermediation. The platform computes atomic permutations across flexible departure windows (up to 15 days), queries RapidAPI Booking.com under strict quota preservation guards (530 req/month budget), maps metropolitan area hubs (e.g., expanding MIL into MXP, LIN, and BGY), executes geo-arbitrage point-of-sale selection (simulating foreign markets via localized POS parameters to capture regional discounts), and bypasses aggregate checkouts by generating direct carrier deep-links (Ryanair, EasyJet, Wizz Air, Emirates) at 0% markup.

All search states and multi-date matrices are persisted in an append-only Redis store with deterministic signature deduplication, served via a sub-millisecond Alpine.js/Tailwind CSS responsive dashboard.

---

## 🏗️ System Architecture

`
                       TRAVEL FINDER ENGINE PIPELINE
                                     │
                 Client UI (Alpine.js + Tailwind CSS Dashboard)
               [Compact 90% View, Dark Mode, i18n IT/EN, History]
                                     │
                                     ▼
                ┌──────────────────────────────────────────┐
                │   FastAPI Gateway & Route Orchestrator   │
                │        (app/main.py, app/models.py)      │
                └──────────────────────────────────────────┘
                                     │
                 ┌───────────────────┴───────────────────┐
                 ▼                                       ▼
    ┌──────────────────────────┐            ┌──────────────────────────┐
    │ Multi-Date Permutation   │            │ Redis AOF State Store    │
    │      Matrix Engine       │            │  - SHA-256 Deduplication │
    │ (Atomic One-Way & Nights)│            │  - Search History Drawer │
    └──────────────────────────┘            └──────────────────────────┘
                 │                                       │
                 ▼                                       ▼
    ┌──────────────────────────┐            ┌──────────────────────────┐
    │ RapidAPI Booking.com API │            │ Carrier Direct Checkout  │
    │ - Strict Direct Filter   │            │ - Ryanair (FR)           │
    │ - Metropolitan Hubs      │            │ - EasyJet (U2)           │
    │ - Hotel Amenity Facets   │            │ - Wizz Air (W6)          │
    │ - Multi-Hotel Output     │            │ - Emirates (EK)          │
    └──────────────────────────┘            └──────────────────────────┘
`

---

## ⚙️ Core Technical Modules & Capabilities

### Modular Architecture
- **API Gateway & Fast Controller ([app/main.py](app/main.py)):** Asynchronous FastAPI controller managing endpoint routing, search queries, multi-slot return flight deduplication, and Redis persistence across flight, accommodation, and smart-pairing modes.
- **Micro-Services Layer ([app/services/](app/services/)):**
  - **Matrix Permutations & Pairing Engine ([app/services/matrix.py](app/services/matrix.py)):** Generates atomic one-way and round-trip permutations across dates and stay duration windows (`min_nights` to `max_nights`), computing Cartesian packages with lowest net cost.
  - **RapidAPI Quota Shield ([app/services/quota.py](app/services/quota.py)):** Atomic Redis counter tracking monthly API usage (`GET /api/v1/quota/`) against the 530 requests/month baseline to prevent quota exhaustion.
  - **Location Cache Service ([app/services/locations.py](app/services/locations.py)):** Persistent Redis cache (60-day TTL) resolving city destination IDs (`dest_id`) to eliminate redundant RapidAPI calls.
  - **Canonical History Service ([app/services/history.py](app/services/history.py)):** Manages search history with semantic SHA fingerprinting to prevent duplicate record proliferation.
- **Flight Adapter & Deep-Link Engine ([app/adapters/flights.py](app/adapters/flights.py)):** Interrogates RapidAPI Booking.com flight endpoints, enforces strict direct-flight filtering (`direct_flights_only`), parses metro hubs (`MIL` -> `MIL.CITY`), and constructs zero-markup deep-links to carrier engines.
- **Accommodation Adapter ([app/adapters/accommodations.py](app/adapters/accommodations.py)):** Resolves destination IDs, queries live availability across dynamically generated check-in/check-out dates, handles rich hotel facets (stars, breakfast, distance to center, bed types), and generates direct Booking.com checkout links.
- **Pydantic Validation Contracts ([app/models.py](app/models.py)):** Strongly-typed request/response models (`SearchQuery`, `TravelDeal`) enforcing schema hygiene, date range validation, and independent flight/hotel budget capping (`max_price_eur`, `max_price_hotel_eur`).
- **Settings & Environment Isolation ([app/config.py](app/config.py)):** Centralized environment configuration loader with Zero-Trust secrets hygiene.
- **Responsive Web Dashboard ([app/static/index.html](app/static/index.html)):** Ultra-dense, 90% scaled UI built with Alpine.js and Tailwind CSS featuring dark mode with 3D gradient depth, dual-language internationalization (IT/EN), interactive search history drawer, date-of-week badges, segmented time slot filters, zero-wrap precision timing and airport route alignment (`BGY ➔ CRL`), and balanced specs/budget layout.
- **Headless Desktop Automation ([avvia_Travel_Finder.vbs](avvia_Travel_Finder.vbs), [start_travel_finder.bat](start_travel_finder.bat)):** Zero-console Windows automation script featuring non-blocking launch, auto-closing feedback notification, Docker daemon readiness polling, and immediate browser opening on `http://localhost:8000/ui/`.
- **Integration Test Suite ([app/tests/test_integration.py](app/tests/test_integration.py)):** End-to-end test coverage for API routing, search execution, history deduplication, quota monitoring, Pydantic validation, mode-segmented query retrieval, and route sanitization.

---

## 📊 Empirical Capabilities & Quality Gates

| Metric / Capability | Implementation Details | Verification Status |
| :--- | :--- | :--- |
| **Direct Carrier Checkout** | Deep-links with physical route parameters to Ryanair, EasyJet, Wizz Air, Emirates | ✅ Verified (0% OTA Markup) |
| **Multi-Date Matrix Engine** | Computes up to 30 atomic permutations across flexible departure & night spans | ✅ Verified (Full Multi-Option List) |
| **Stay Duration Arbitrage** | Permutes min-to-max nights to spot negative-cost extended stays and multi-night packages | ✅ Verified (Duration Opportunity Banner) |
| **RapidAPI Quota Shield** | Live Redis counter preventing overages with reactive visual status badge | ✅ Verified (`GET /api/v1/quota/`) |
| **Independent Outbound & Return Filters** | Independent morning, afternoon, and evening time slot filtering for outbound & return | ✅ Verified |
| **Dual Budget Capping** | Independent max flight price and max hotel price filters | ✅ Verified (`max_price_eur`, `max_price_hotel_eur`) |
| **Metropolitan Hub Routing** | Automatic expansion of metro codes (e.g., MIL -> MXP, LIN, BGY) | ✅ Verified |
| **Strict Direct Flight Filter** | Eliminates layovers and indirect stopover noise | ✅ Verified |
| **Geo-Arbitrage & Point of Sale** | VPN simulation across US, GB, PL, ES, DE, TR & auto-detect destination to bypass price discrimination | ✅ Verified (Tailored Deep Links) |
| **Airbnb Benchmark Comparator** | Zero-quota parameterized deep link to Airbnb apartments for identical dates & guest count | ✅ Verified (0 API Quota Cost) |
| **Precision Timing & Route Grid** | Centered 5-tier vertical stack (`AND [time]`, `[ORIGIN] ➔ [DEST]`, `RIT [time]`, `[DEST] ➔ [ORIGIN]`, `🏨 N Notti`) with zero line-wrapping | ✅ Verified |
| **Redis History & Deduplication** | Canonical semantic signature prevents redundant storage on navigation | ✅ Verified |
| **Dual Runtime & Desktop Automation** | Headless VBS launcher + Docker health-check polling + standalone Python support | ✅ Verified |
| **Automated CI Pipeline** | GitHub Actions workflow executing full integration test suite on Python 3.11/3.12 | ✅ 19/19 Tests Passing (100%) |

---

## 🚀 Production Quickstart

### 1. Environment Setup & RapidAPI Configuration
Clone the repository and prepare the configuration template:
```powershell
git clone https://github.com/FRA-0023/Travel_Finder.git
cd Travel_Finder
cp .env.example .env
```

#### Obtaining the RapidAPI Key
Travel Finder utilizes the Booking.com API through the RapidAPI marketplace:
1. **Register / Sign In:** Create an account on [RapidAPI](https://rapidapi.com/signup).
2. **Access the API:** Navigate directly to the [Booking.com API on RapidAPI](https://rapidapi.com/tipsters/api/booking-com).
3. **Subscribe to a Plan:** Go to the **Pricing** tab and subscribe to the Free/Basic plan (or higher based on volume).
4. **Retrieve Credentials:** Under the **Endpoints** tab or inside your [RapidAPI Developer Dashboard](https://rapidapi.com/developer/dashboard), locate your application and copy the `X-RapidAPI-Key`.
5. **Configure `.env`:** Open your `.env` file and set the key:
   ```bash
   RAPIDAPI_KEY="your_actual_rapidapi_key_here"
   ```

### 2. Launch with Docker Compose (Recommended)
Launch the FastAPI application and the Redis AOF cache container:
```powershell
docker-compose up -d --build
```
Access the interactive web dashboard at http://localhost:8000/ui/.

### 3. Local Standalone Execution
`powershell
# Install dependencies
pip install -r requirements.txt

# Run integration test suite
pytest

# Start development server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
`

---

## 🧪 Automated Testing

Execute the test suite locally with coverage across API endpoints and deduplication logic:
`powershell
pytest app/tests/ -v
`

---

**Author:** Francesco Colombini  
[GitHub Profile](https://github.com/FRA-0023) • [LinkedIn](https://www.linkedin.com/in/francescocolombini/)
