import asyncio
import httpx
from datetime import datetime
from app.main import app, generate_combined_packages
from app.models import SearchQuery, TravelDeal

def run_async(coro):
    return asyncio.run(coro)

def test_search_flight_only():
    from unittest.mock import patch

    async def _test():
        with patch("app.adapters.flights.settings.rapidapi_key", ""):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                payload = {
                    "mode": "FLIGHT_ONLY",
                    "origin": "MXP",
                    "destination": "JFK",
                    "date_from": "2026-10-15"
                }
                response = await client.post("/api/v1/search/", json=payload)
                assert response.status_code == 200
                data = response.json()
                assert "deals" in data
                assert isinstance(data["deals"], list)
                assert "cached" in data
                if data["deals"]:
                    d = data["deals"][0]
                    assert "price_eur" in d
                    assert "provider" in d
                    assert d["deal_type"] == "flight"
    run_async(_test())

def test_search_accommodation_with_advanced_filters():
    from unittest.mock import AsyncMock, patch

    async def _test():
        with patch("app.adapters.accommodations.settings.rapidapi_key", ""), \
             patch("app.main.accommodation_adapter.fetch_airbnb", new=AsyncMock(return_value=[])):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                payload = {
                    "mode": "ACCOMMODATION_ONLY",
                    "origin": "MXP",
                    "destination": "BGY",
                    "hotel_city": "Bergamo",
                    "date_from": "2026-10-15",
                    "nights": 2,
                    "adults": 2,
                    "rooms": 1,
                    "min_stars": 4,
                    "max_distance_km": 3.0,
                    "breakfast_included": True,
                    "bed_type": "double",
                    "facilities": ["wifi", "parking"]
                }
                response = await client.post("/api/v1/search/", json=payload)
                assert response.status_code == 200
                data = response.json()
                assert "deals" in data
                assert isinstance(data["deals"], list)
                for d in data["deals"]:
                    assert d["deal_type"] == "accommodation"
                    if d.get("distance_to_center_km") is not None:
                        assert d["distance_to_center_km"] <= 3.0
                    if d.get("has_breakfast") is not None:
                        assert d["has_breakfast"] is True
    run_async(_test())

def test_pairing_algorithm_combined():
    query = SearchQuery(
        mode="COMBINED",
        origin="CRL",
        destination="BGY",
        hotel_city="Bergamo",
        date_from="2026-10-15",
        nights=2,
        adults=1
    )

    flight_deal_1 = TravelDeal(
        id="FL_1",
        provider="Direct Carrier (0% Markup)",
        sub_provider="Ryanair",
        deal_type="flight",
        matrix_context="2026-10-15 | CRL -> BGY",
        price_eur=30.0,
        flight_number="Ryanair FR4474",
        departure_time="08:30",
        deep_link="https://ryanair.com/..."
    )
    flight_deal_2 = TravelDeal(
        id="FL_2",
        provider="Direct Carrier (0% Markup)",
        sub_provider="Ryanair",
        deal_type="flight",
        matrix_context="2026-10-15 | CRL -> BGY",
        price_eur=50.0,
        flight_number="Ryanair FR4476",
        departure_time="18:00",
        deep_link="https://ryanair.com/..."
    )
    hotel_deal_1 = TravelDeal(
        id="HT_1",
        provider="Booking.com Hotels",
        accommodation_name="Mercure Bergamo",
        deal_type="accommodation",
        matrix_context="2026-10-15 to 2026-10-17 | Bergamo (2N)",
        price_eur=120.0,
        deep_link="https://booking.com/...",
        distance_to_center_km=0.4,
        stars=4.0,
        has_breakfast=True
    )
    hotel_deal_2 = TravelDeal(
        id="HT_2",
        provider="Booking.com Hotels",
        accommodation_name="B&B Hotel Bergamo",
        deal_type="accommodation",
        matrix_context="2026-10-15 to 2026-10-17 | Bergamo (2N)",
        price_eur=90.0,
        deep_link="https://booking.com/...",
        distance_to_center_km=0.8,
        stars=3.0,
        has_breakfast=False
    )

    all_deals = [flight_deal_1, flight_deal_2, hotel_deal_1, hotel_deal_2]
    packages = generate_combined_packages(all_deals, query)

    assert len(packages) == 4
    best_pkg = packages[0]
    assert best_pkg.price_eur == 120.0
    assert best_pkg.deal_type == "package"
    assert "FL_1_HT_2" in best_pkg.id
    assert "2026-10-15" in best_pkg.id
    assert best_pkg.package_details is not None
    assert best_pkg.package_details["flight_price"] == 30.0
    assert best_pkg.package_details["hotel_price"] == 90.0
    assert best_pkg.package_details["flight_link"] == "https://ryanair.com/..."
    assert best_pkg.package_details["hotel_link"] == "https://booking.com/..."

def test_search_missing_required_fields():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            payload = {
                "mode": "FLIGHT_ONLY",
            }
            response = await client.post("/api/v1/search/", json=payload)
            assert response.status_code == 422
    run_async(_test())

def test_search_history_endpoints():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. Get history
            res_get = await client.get("/api/v1/history/")
            assert res_get.status_code == 200
            assert "history" in res_get.json()

            # 2. Delete history
            res_del = await client.delete("/api/v1/history/")
            assert res_del.status_code == 200
            assert res_del.json().get("success") is True
    run_async(_test())

def test_build_booking_hotel_link():
    from app.adapters.accommodations import build_booking_hotel_link
    url = build_booking_hotel_link(
        "https://www.booking.com/hotel/it/mercure-bergamo.it.html?aid=304142",
        "123",
        "city",
        "2026-10-15",
        "2026-10-18",
        adults=2,
        rooms=1
    )
    assert "checkin=2026-10-15" in url
    assert "checkout=2026-10-18" in url
    assert "group_adults=2" in url
    assert "no_rooms=1" in url
    assert "selected_currency=EUR" in url

def test_build_airbnb_benchmark_link():
    from app.adapters.accommodations import build_airbnb_benchmark_link
    url = build_airbnb_benchmark_link("Bergamo", "2026-10-15", "2026-10-18", adults=2)
    assert "https://www.airbnb.it/s/Bergamo/homes" in url
    assert "checkin=2026-10-15" in url
    assert "checkout=2026-10-18" in url
    assert "adults=2" in url
    assert "currency=EUR" in url

def test_search_accommodation_multi_date_and_history():
    from unittest.mock import AsyncMock, patch

    async def _test():
        with patch("app.adapters.accommodations.settings.rapidapi_key", ""), \
             patch("app.main.accommodation_adapter.fetch_airbnb", new=AsyncMock(return_value=[])):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                payload = {
                    "mode": "ACCOMMODATION_ONLY",
                    "hotel_city": "Bergamo",
                    "date_from": "2026-10-15",
                    "date_to": "2026-10-17",
                    "nights": 2,
                    "adults": 2,
                    "rooms": 1
                }
                res = await client.post("/api/v1/search/", json=payload)
                assert res.status_code == 200
                data = res.json()
                assert "deals" in data

                # Check history recorded the search
                hist_res = await client.get("/api/v1/history/")
                assert hist_res.status_code == 200
                hist = hist_res.json().get("history", [])
                assert len(hist) > 0
                latest = hist[0]
                assert latest["query"]["hotel_city"] == "Bergamo"
                assert latest["query"]["date_from"] == "2026-10-15"
                assert latest["query"]["date_to"] == "2026-10-17"
    run_async(_test())

def test_history_deduplication_and_mode_filtering():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # Svuota cronologia per isolare il test
            await client.delete("/api/v1/history/")

            hotel_payload = {
                "mode": "ACCOMMODATION_ONLY",
                "hotel_city": "Bergamo",
                "date_from": "2026-10-15",
                "nights": 2,
                "adults": 2,
                "rooms": 1
            }

            # 1. Prima ricerca hotel (salva in cronologia)
            res1 = await client.post("/api/v1/search/?save_history=true", json=hotel_payload)
            assert res1.status_code == 200

            hist1 = (await client.get("/api/v1/history/")).json().get("history", [])
            assert len(hist1) == 1

            # 2. Seconda ricerca IDENTICA (deve deduplicare, non aggiungere doppione)
            res2 = await client.post("/api/v1/search/?save_history=true", json=hotel_payload)
            assert res2.status_code == 200

            hist2 = (await client.get("/api/v1/history/")).json().get("history", [])
            assert len(hist2) == 1, "La cronologia non deve duplicare ricerche identiche"

            # 3. Terza ricerca con save_history=false (click da cronologia: non salva nulla)
            res3 = await client.post("/api/v1/search/?save_history=false", json=hotel_payload)
            assert res3.status_code == 200

            hist3 = (await client.get("/api/v1/history/")).json().get("history", [])
            assert len(hist3) == 1, "save_history=false non deve toccare la cronologia"

            # 4. Ricerca Volo (modalità differente)
            flight_payload = {
                "mode": "FLIGHT_ONLY",
                "origin": "MXP",
                "destination": "JFK",
                "date_from": "2026-10-15"
            }
            res_fl = await client.post("/api/v1/search/?save_history=true", json=flight_payload)
            assert res_fl.status_code == 200

            hist_all = (await client.get("/api/v1/history/")).json().get("history", [])
            assert len(hist_all) == 2

            # 5. Filtro per modalità via query param mode
            hist_fl = (await client.get("/api/v1/history/?mode=FLIGHT_ONLY")).json().get("history", [])
            assert len(hist_fl) == 1
            assert hist_fl[0]["query"]["mode"] == "FLIGHT_ONLY"

            hist_ht = (await client.get("/api/v1/history/?mode=ACCOMMODATION_ONLY")).json().get("history", [])
            assert len(hist_ht) == 1
            assert hist_ht[0]["query"]["mode"] == "ACCOMMODATION_ONLY"

            hist_comb = (await client.get("/api/v1/history/?mode=COMBINED")).json().get("history", [])
            assert len(hist_comb) == 0
    run_async(_test())




def test_pydantic_date_range_validation():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. date_to earlier than date_from must return 422
            payload_invalid = {
                "mode": "FLIGHT_ONLY",
                "origin": "MXP",
                "destination": "JFK",
                "date_from": "2026-10-20",
                "date_to": "2026-10-15"
            }
            res_inv = await client.post("/api/v1/search/", json=payload_invalid)
            assert res_inv.status_code == 422
            assert "date_to" in str(res_inv.json())

            # 2. date_to >= date_from must return 200
            payload_valid = {
                "mode": "FLIGHT_ONLY",
                "origin": "MXP",
                "destination": "JFK",
                "date_from": "2026-10-15",
                "date_to": "2026-10-16"
            }
            res_val = await client.post("/api/v1/search/", json=payload_valid)
            assert res_val.status_code == 200
    run_async(_test())

def test_quota_endpoint_and_increment():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/api/v1/quota/")
            assert res.status_code == 200
            data = res.json()
            assert "used" in data
            assert "limit" in data
            assert data["limit"] == 530
            assert "remaining" in data
            assert data["used"] >= 0
            assert data["remaining"] == max(0, 530 - data["used"])
    run_async(_test())

def test_round_trip_flight_pairing():
    from app.services.matrix import pair_round_trip_flights

    query = SearchQuery(
        mode="FLIGHT_ONLY",
        trip_type="ROUND_TRIP",
        origin="CRL",
        destination="BGY",
        date_from="2026-10-15",
        nights=2,
        adults=1
    )

    outbound = [
        TravelDeal(
            id="OUT_1",
            provider="Direct Carrier (0% Markup)",
            sub_provider="Ryanair",
            deal_type="flight",
            matrix_context="2026-10-15 | CRL -> BGY",
            price_eur=30.0,
            flight_number="FR4474",
            departure_time="08:30",
            deep_link="https://ryanair.com/out"
        )
    ]

    inbound = [
        TravelDeal(
            id="RET_1",
            provider="Direct Carrier (0% Markup)",
            sub_provider="Ryanair",
            deal_type="flight",
            matrix_context="2026-10-17 | BGY -> CRL",
            price_eur=35.0,
            flight_number="FR4475",
            departure_time="20:15",
            deep_link="https://ryanair.com/ret"
        )
    ]

    paired = pair_round_trip_flights(outbound, inbound, query)
    assert len(paired) == 1
    rt = paired[0]
    assert rt.trip_type == "round_trip"
    assert rt.price_eur == 65.0
    assert "RT_OUT_1_RET_1" in rt.id
    assert rt.return_flight_number == "Ritorno: FR4475"
    assert rt.return_deep_link == "https://ryanair.com/ret"
    assert rt.package_details["total_price"] == 65.0

def test_metro_hub_deep_link_sanitization():
    from app.adapters.flights import build_direct_airline_link

    # 1. Ryanair with MIL metro code should map to BGY
    ryanair_link = build_direct_airline_link("Ryanair", "MIL", "CRL", "2026-10-15", 1)
    assert "originIata=BGY" in ryanair_link or "google.com/travel/flights" in ryanair_link
    assert "originIata=MIL" not in ryanair_link

    # 2. EasyJet with MIL should map to MXP
    easyjet_link = build_direct_airline_link("EasyJet", "MIL", "AMS", "2026-10-15", 1)
    assert "origin=MXP" in easyjet_link or "google.com/travel/flights" in easyjet_link
    assert "origin=MIL" not in easyjet_link

def test_location_service_redis_caching():
    async def _test():
        from app.services.locations import resolve_booking_location
        from app.main import redis_client
        import json

        # Pre-seed Redis cache
        cache_key = "travel:location_cache:paris"
        redis_client.set(cache_key, json.dumps({"dest_id": "-1456928", "dest_type": "city"}))

        dest_id, dest_type = await resolve_booking_location("Paris", None, {}, "fake_host", redis_client)
        assert dest_id == "-1456928"
        assert dest_type == "city"
    run_async(_test())


def test_geo_arbitrage_vpn_selection():
    from app.adapters.flights import build_direct_airline_link
    from app.models import SearchQuery
    from unittest.mock import patch

    # 1. Verify SearchQuery vpn_country default and custom values
    q_default = SearchQuery(mode="FLIGHT_ONLY", origin="BGY", destination="STN", date_from="2026-11-10")
    assert q_default.vpn_country == "AUTO"

    q_us = SearchQuery(mode="FLIGHT_ONLY", origin="BGY", destination="JFK", date_from="2026-11-10", vpn_country="US")
    assert q_us.vpn_country == "US"

    # 2. Verify Google Flights POS localized parameters
    link_it = build_direct_airline_link("Delta", "MXP", "JFK", "2026-11-10", 1, is_direct=True, vpn_country="IT")
    assert "gl=it" in link_it
    assert "hl=it" in link_it

    link_us = build_direct_airline_link("Delta", "MXP", "JFK", "2026-11-10", 1, is_direct=True, vpn_country="US")
    assert "gl=us" in link_us
    assert "hl=en" in link_us

    # 3. Verify Direct Carrier localization
    ryanair_pl = build_direct_airline_link("Ryanair", "WAW", "BGY", "2026-11-10", 1, is_direct=True, vpn_country="PL")
    assert "/pl/pl/" in ryanair_pl or "gl=pl" in ryanair_pl

    easyjet_gb = build_direct_airline_link("EasyJet", "LGW", "MXP", "2026-11-10", 1, is_direct=True, vpn_country="GB")
    assert "/en/" in easyjet_gb or "gl=gb" in easyjet_gb

    # 4. Verify API search sets required_vpn_country on deals (mocking rapidapi_key to avoid quota consumption)
    async def _test_api():
        with patch("app.adapters.flights.settings.rapidapi_key", ""):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                payload = {
                    "mode": "FLIGHT_ONLY",
                    "origin": "BGY",
                    "destination": "JFK",
                    "date_from": "2026-11-10",
                    "vpn_country": "US"
                }
                res = await client.post("/api/v1/search/?save_history=false&force_live=true", json=payload)
                assert res.status_code == 200
                deals = res.json().get("deals", [])
                assert len(deals) > 0
                assert deals[0]["required_vpn_country"] == "US"
                assert "gb/en" in deals[0]["deep_link"] or "gl=us" in deals[0]["deep_link"]

                # Auto-detect DEST point of sale (JFK -> US)
                payload_dest = {
                    "mode": "FLIGHT_ONLY",
                    "origin": "MXP",
                    "destination": "JFK",
                    "date_from": "2026-11-10",
                    "vpn_country": "DEST"
                }
                res_dest = await client.post("/api/v1/search/?save_history=false&force_live=true", json=payload_dest)
                assert res_dest.status_code == 200
                deals_dest = res_dest.json().get("deals", [])
                assert len(deals_dest) > 0
                assert deals_dest[0]["required_vpn_country"] == "US"
    run_async(_test_api())

def test_multi_night_expansion_and_pairing():
    from app.services.matrix import expand_atomic_queries, generate_combined_packages

    # 1. Test Atomic Query Expansion with max_nights
    q_flex = SearchQuery(
        mode="COMBINED",
        origin="BGY",
        destination="CRL",
        hotel_city="Brussels",
        date_from="2026-11-20",
        nights=2,
        max_nights=4,
        adults=1
    )
    expanded = expand_atomic_queries(q_flex)
    assert len(expanded) == 3
    nights_present = [eq.nights for eq in expanded]
    assert nights_present == [2, 3, 4]

    # 2. Test Package Pairing with Multi-night Stays
    rt_flight_2n = TravelDeal(
        id="RT_2N",
        provider="Direct Carriers A/R (0% Markup)",
        deal_type="flight",
        trip_type="round_trip",
        matrix_context="2026-11-20 ➔ 2026-11-22 (2N A/R)",
        price_eur=100.0,
        deep_link="https://ryanair.com/2n",
        package_details={"nights": 2}
    )
    rt_flight_3n = TravelDeal(
        id="RT_3N",
        provider="Direct Carriers A/R (0% Markup)",
        deal_type="flight",
        trip_type="round_trip",
        matrix_context="2026-11-20 ➔ 2026-11-23 (3N A/R)",
        price_eur=70.0,  # Cheaper flight for 3 nights (arbitrage opportunity!)
        deep_link="https://ryanair.com/3n",
        package_details={"nights": 3}
    )
    hotel_2n = TravelDeal(
        id="BKG_101_2026-11-20_2N",
        provider="Booking.com Hotels",
        accommodation_name="Brussels City Hotel",
        deal_type="accommodation",
        matrix_context="2026-11-20 to 2026-11-22 | Brussels (2N)",
        price_eur=150.0,
        deep_link="https://booking.com/2n"
    )
    hotel_3n = TravelDeal(
        id="BKG_101_2026-11-20_3N",
        provider="Booking.com Hotels",
        accommodation_name="Brussels City Hotel",
        deal_type="accommodation",
        matrix_context="2026-11-20 to 2026-11-23 | Brussels (3N)",
        price_eur=160.0,
        deep_link="https://booking.com/3n"
    )

    deals = [rt_flight_2n, rt_flight_3n, hotel_2n, hotel_3n]
    packages = generate_combined_packages(deals, q_flex)

    # Must pair 2N flight with 2N hotel, and 3N flight with 3N hotel (no mismatched pairings)
    assert len(packages) == 2
    pkg_2n = next(p for p in packages if p.package_details["nights"] == 2)
    pkg_3n = next(p for p in packages if p.package_details["nights"] == 3)

    assert pkg_2n.price_eur == 250.0  # 100 + 150
    assert pkg_3n.price_eur == 230.0  # 70 + 160 (cheaper total stay despite 1 more night!)
    assert "(3N)" in pkg_3n.matrix_context

def test_search_api_with_flexible_stay_duration():
    from unittest.mock import patch
    async def _test():
        with patch("app.adapters.flights.settings.rapidapi_key", ""), \
             patch("app.adapters.accommodations.settings.rapidapi_key", ""):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                payload = {
                    "mode": "FLIGHT_ONLY",
                    "origin": "BGY",
                    "destination": "CRL",
                    "date_from": "2026-11-20",
                    "trip_type": "ROUND_TRIP",
                    "nights": 1,
                    "max_nights": 3
                }
                res = await client.post("/api/v1/search/?save_history=false&force_live=true", json=payload)
                assert res.status_code == 200
                data = res.json()
                assert "deals" in data
    run_async(_test())

def test_airbnb_scraping_and_parsing():
    from app.adapters.accommodations import AccommodationAdapter
    import base64
    import json
    from unittest.mock import AsyncMock, patch, MagicMock

    adapter = AccommodationAdapter()
    q = SearchQuery(
        mode="ACCOMMODATION_ONLY",
        destination="BGY",
        hotel_city="Bergamo",
        date_from="2026-11-20",
        nights=2,
        adults=1
    )

    # Mock Airbnb SSR HTML
    encoded_id = base64.b64encode(b"DemandStayListing:987654321").decode()
    mock_payload = {
        "niobeClientData": [
            [
                "StaysSearch:{}",
                {
                    "data": {
                        "presentation": {
                            "staysSearch": {
                                "results": {
                                    "searchResults": [
                                        {
                                            "demandStayListing": {"id": encoded_id},
                                            "nameLocalized": {"localizedStringWithTranslationPreference": "Attico Panoramico Città Alta"},
                                            "structuredDisplayPrice": {
                                                "primaryLine": {"price": "125 € in totale"}
                                            },
                                            "avgRatingLocalized": "4,92 (48)",
                                            "structuredContent": {
                                                "primaryLine": [{"body": "2 camere"}, {"body": "1 bagno"}]
                                            }
                                        }
                                    ]
                                }
                            }
                        }
                    }
                }
            ]
        ]
    }

    mock_html = f'<html><head><script id="data-deferred-state-0">{json.dumps(mock_payload)}</script></head><body></body></html>'

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = mock_html

    mock_session = AsyncMock()
    mock_session.get.return_value = mock_resp
    mock_session.__aenter__.return_value = mock_session
    mock_session.__aexit__.return_value = None

    async def _test():
        with patch("app.adapters.accommodations.AsyncSession", return_value=mock_session):
            deals = await adapter.fetch_airbnb(q, redis_client=None)
            assert len(deals) == 1
            d = deals[0]
            assert d.id == "ABNB_987654321_2026-11-20_2N"
            assert d.provider == "Airbnb Homes"
            assert d.price_eur == 125.0
            assert d.accommodation_name == "Attico Panoramico Città Alta"
            assert d.review_score == 9.8  # 4.92 * 2 = 9.84 -> round 9.8
            assert "https://www.airbnb.it/rooms/987654321" in d.deep_link
            assert "check_in=2026-11-20" in d.deep_link
    run_async(_test())

def test_arbitrage_combined_packages_airbnb_vs_booking():
    q = SearchQuery(
        mode="COMBINED",
        origin="CRL",
        destination="BGY",
        hotel_city="Bergamo",
        date_from="2026-11-20",
        nights=2,
        adults=1
    )

    flight = TravelDeal(
        id="FL_1",
        provider="Ryanair",
        sub_provider="Ryanair",
        deal_type="flight",
        trip_type="single",
        matrix_context="2026-11-20 | CRL -> BGY",
        price_eur=30.0,
        deep_link="https://ryanair.com"
    )

    hotel_bkg = TravelDeal(
        id="BKG_101_2026-11-20_2N",
        provider="Booking.com Hotels",
        accommodation_name="Grand Hotel Bergamo",
        deal_type="accommodation",
        matrix_context="2026-11-20 to 2026-11-22 | Bergamo (2N)",
        price_eur=160.0,
        deep_link="https://booking.com/hotel101"
    )

    home_abnb = TravelDeal(
        id="ABNB_202_2026-11-20_2N",
        provider="Airbnb Homes",
        accommodation_name="Appartamento Piazza Vecchia",
        deal_type="accommodation",
        matrix_context="2026-11-20 to 2026-11-22 | Bergamo (2N) • Airbnb",
        price_eur=110.0,
        deep_link="https://airbnb.it/rooms/202"
    )

    deals = [flight, hotel_bkg, home_abnb]
    packages = generate_combined_packages(deals, q)

    assert len(packages) == 2
    # Best package must be Airbnb because 30 + 110 = 140 < 30 + 160 = 190
    best_pkg = packages[0]
    assert best_pkg.price_eur == 140.0
    assert best_pkg.package_details["hotel_name"] == "Appartamento Piazza Vecchia"
    assert best_pkg.package_details["accommodation_provider"] == "Airbnb"
    assert best_pkg.package_details["hotel_link"] == "https://airbnb.it/rooms/202"

    second_pkg = packages[1]
    assert second_pkg.price_eur == 190.0
    assert second_pkg.package_details["hotel_name"] == "Grand Hotel Bergamo"
    assert second_pkg.package_details["accommodation_provider"] == "Booking"
    assert second_pkg.package_details["hotel_link"] == "https://booking.com/hotel101"

def test_dual_range_expansion_and_pairing():
    # Dual-range mode must emit only combinations inside the explicit outbound (10-12) and return (20-22) windows.
    from app.services.matrix import expand_atomic_queries, pair_round_trip_flights
    query = SearchQuery(
        mode="FLIGHT_ONLY",
        trip_type="ROUND_TRIP",
        origin="MXP",
        destination="JFK",
        date_from="2026-10-10",
        date_from_end="2026-10-12",
        date_to="2026-10-20",
        date_to_end="2026-10-22",
        flexible_dates=True
    )
    atomic = expand_atomic_queries(query)
    # 3 outbound dates (10, 11, 12) * 3 return dates (20, 21, 22) = 9 combinations
    assert len(atomic) == 9
    for q in atomic:
        assert q.date_from in ["2026-10-10", "2026-10-11", "2026-10-12"]
        assert q.date_to in ["2026-10-20", "2026-10-21", "2026-10-22"]
        expected_nights = (datetime.strptime(q.date_to, "%Y-%m-%d") - datetime.strptime(q.date_from, "%Y-%m-%d")).days
        assert q.nights == expected_nights

    # Test dynamic pairing
    outbound = [
        TravelDeal(
            id="OUT_10", provider="Ryanair", deal_type="flight", matrix_context="2026-10-10 | MXP -> JFK",
            price_eur=100.0, flight_number="FR1", deep_link="link1"
        ),
        TravelDeal(
            id="OUT_11", provider="Ryanair", deal_type="flight", matrix_context="2026-10-11 | MXP -> JFK",
            price_eur=110.0, flight_number="FR2", deep_link="link2"
        )
    ]
    returns = [
        TravelDeal(
            id="RET_20", provider="Ryanair", deal_type="flight", matrix_context="2026-10-20 | JFK -> MXP",
            price_eur=120.0, flight_number="FR3", deep_link="link3"
        ),
        TravelDeal(
            id="RET_21", provider="Ryanair", deal_type="flight", matrix_context="2026-10-21 | JFK -> MXP",
            price_eur=130.0, flight_number="FR4", deep_link="link4"
        )
    ]
    paired = pair_round_trip_flights(outbound, returns, query)
    assert len(paired) == 4
    # All paired deals must have trip_type="round_trip" and nights between 9 and 11
    for p in paired:
        assert p.trip_type == "round_trip"
        assert p.package_details["nights"] in [9, 10, 11]

def test_dual_range_api_endpoint():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            payload = {
                "mode": "FLIGHT_ONLY",
                "trip_type": "ROUND_TRIP",
                "origin": "BGY",
                "destination": "STN",
                "date_from": "2026-11-10",
                "date_from_end": "2026-11-11",
                "date_to": "2026-11-20",
                "date_to_end": "2026-11-21",
                "flexible_dates": True
            }
            res = await client.post("/api/v1/search/", json=payload)
            assert res.status_code == 200
            data = res.json()
            assert "deals" in data
            assert isinstance(data["deals"], list)
    run_async(_test())

def test_dual_range_validation_errors():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. date_from_end < date_from -> 422
            p1 = {
                "mode": "FLIGHT_ONLY",
                "date_from": "2026-10-15",
                "date_from_end": "2026-10-10",
            }
            res1 = await client.post("/api/v1/search/", json=p1)
            assert res1.status_code == 422

            # 2. date_to_end < date_to -> 422
            p2 = {
                "mode": "FLIGHT_ONLY",
                "date_from": "2026-10-10",
                "date_to": "2026-10-25",
                "date_to_end": "2026-10-20",
            }
            res2 = await client.post("/api/v1/search/", json=p2)
            assert res2.status_code == 422
    run_async(_test())

def test_jinja2_template_rendering_and_assets():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/")
            assert res.status_code == 200
            html = res.text
            assert "Travel Matrix Engine" in html
            assert "x-data=\"travelApp()\"" in html
            assert "/static/css/custom.css" in html
            assert "/static/js/app.js" in html

            for asset in ["/static/css/custom.css", "/static/js/date-utils.js", "/static/js/i18n.js", "/static/js/app.js"]:
                res_asset = await client.get(asset)
                assert res_asset.status_code == 200, f"Asset {asset} must be served with 200 OK"
    run_async(_test())


def test_calculate_urban_distance_and_circuity():
    from app.services.locations import calculate_urban_distance_km

    # Distanza tra Piazza Dam ad Amsterdam (52.3731, 4.8926) e un punto a ~1 km in linea d'aria
    # Senza fattore di circuità (circuity_factor=1.0)
    haversine = calculate_urban_distance_km(52.3731, 4.8926, 52.36448, 4.85621, circuity_factor=1.0)
    # Con fattore di circuità (+15%, circuity_factor=1.15)
    urban_dist = calculate_urban_distance_km(52.3731, 4.8926, 52.36448, 4.85621, circuity_factor=1.15)

    assert round(urban_dist, 4) == round(haversine * 1.15, 4)
    assert urban_dist > haversine


def test_resolve_city_center_coordinates():
    from app.services.locations import resolve_city_center_coordinates

    async def _test():
        # Test lookup immediato per Amsterdam
        lat, lng = await resolve_city_center_coordinates("Amsterdam")
        assert lat == 52.3731
        assert lng == 4.8926

        # Test lookup case-insensitive per Parigi
        lat_p, lng_p = await resolve_city_center_coordinates("PARIS")
        assert lat_p == 48.8566
        assert lng_p == 2.3522
    run_async(_test())


def test_airbnb_max_distance_filtering():
    from app.adapters.accommodations import AccommodationAdapter
    import base64
    import json
    from unittest.mock import AsyncMock, patch, MagicMock

    adapter = AccommodationAdapter()
    q_filtered = SearchQuery(
        mode="ACCOMMODATION_ONLY",
        destination="AMS",
        hotel_city="Amsterdam",
        date_from="2026-11-20",
        nights=2,
        adults=1,
        max_distance_km=3.0
    )

    id_central = base64.b64encode(b"DemandStayListing:111111").decode()
    id_far = base64.b64encode(b"DemandStayListing:222222").decode()
    id_very_far = base64.b64encode(b"DemandStayListing:333333").decode()

    # Listing 1: Centrale (< 1 km da Piazza Dam)
    item_central = {
        "demandStayListing": {
            "id": id_central,
            "location": {"coordinate": {"latitude": 52.3704, "longitude": 4.8950}}
        },
        "nameLocalized": {"localizedStringWithTranslationPreference": "Appartamento Dam Square"},
        "structuredDisplayPrice": {"primaryLine": {"price": "150 € in totale"}},
        "avgRatingLocalized": "4,90 (50)"
    }
    # Listing 2: Periferico (~4.8 km con circuity factor 1.15 -> oltre il limite di 3 km)
    item_far = {
        "demandStayListing": {
            "id": id_far,
            "location": {"coordinate": {"latitude": 52.3855, "longitude": 4.8346}}
        },
        "nameLocalized": {"localizedStringWithTranslationPreference": "Hotel Periferico Amsterdam Ovest"},
        "structuredDisplayPrice": {"primaryLine": {"price": "110 € in totale"}},
        "avgRatingLocalized": "4,70 (20)"
    }
    # Listing 3: Fuori città (17 km -> Alloggi vicino ad Amsterdam)
    item_very_far = {
        "demandStayListing": {
            "id": id_very_far,
            "location": {"coordinate": {"latitude": 52.3000, "longitude": 4.7500}}
        },
        "nameLocalized": {"localizedStringWithTranslationPreference": "Alloggio vicino ad Amsterdam a 17km"},
        "structuredDisplayPrice": {"primaryLine": {"price": "80 € in totale"}},
        "avgRatingLocalized": "4,50 (10)"
    }

    mock_payload = {
        "niobeClientData": [
            [
                "StaysSearch:{}",
                {
                    "data": {
                        "presentation": {
                            "staysSearch": {
                                "results": {
                                    "searchResults": [item_central, item_far, item_very_far]
                                }
                            }
                        }
                    }
                }
            ]
        ]
    }

    mock_html = f'<html><head><script id="data-deferred-state-0">{json.dumps(mock_payload)}</script></head><body></body></html>'
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = mock_html

    mock_session = AsyncMock()
    mock_session.get.return_value = mock_resp
    mock_session.__aenter__.return_value = mock_session
    mock_session.__aexit__.return_value = None

    async def _test():
        with patch("app.adapters.accommodations.AsyncSession", return_value=mock_session):
            deals = await adapter.fetch_airbnb(q_filtered, redis_client=None)
            # Solo l'annuncio centrale (< 3km) deve sopravvivere; i due periferici devono essere scartati
            assert len(deals) == 1
            assert deals[0].accommodation_name == "Appartamento Dam Square"
            assert deals[0].distance_to_center_km is not None
            assert deals[0].distance_to_center_km <= 3.0
    run_async(_test())


def test_legacy_ui_redirect():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for path in ("/ui", "/ui/"):
                res = await client.get(path, follow_redirects=False)
                assert res.status_code == 307
                assert res.headers.get("location") == "/"
    run_async(_test())


def test_search_query_numeric_bounds():
    async def _test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for invalid_field in ({"adults": 0}, {"nights": 0}, {"rooms": 0}):
                payload = {
                    "mode": "FLIGHT_ONLY",
                    "origin": "MXP",
                    "destination": "JFK",
                    "date_from": "2026-10-15",
                    **invalid_field,
                }
                res = await client.post("/api/v1/search/", json=payload)
                assert res.status_code == 422
    run_async(_test())


def test_booking_adapter_parsing_and_context():
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.adapters.accommodations import AccommodationAdapter

    loc_resp = MagicMock()
    loc_resp.raise_for_status = MagicMock()
    loc_resp.json.return_value = [{"dest_id": "-1111", "dest_type": "city", "latitude": 45.69, "longitude": 9.67}]

    hotel_resp = MagicMock()
    hotel_resp.raise_for_status = MagicMock()
    hotel_resp.json.return_value = {
        "result": [
            {
                "hotel_id": 999,
                "hotel_name": "Hotel Test Bergamo",
                "min_total_price": 180.0,
                "distance_to_cc": 0.9,
                "class": 4,
                "review_score": 8.7,
                "hotel_include_breakfast": 1,
                "url": "https://www.booking.com/hotel/it/test.html",
            }
        ]
    }

    mock_session = AsyncMock()
    mock_session.get.side_effect = [loc_resp, hotel_resp]
    mock_session.__aenter__.return_value = mock_session
    mock_session.__aexit__.return_value = None

    adapter = AccommodationAdapter()
    q = SearchQuery(mode="ACCOMMODATION_ONLY", hotel_city="Bergamo", date_from="2026-10-15", nights=2, adults=2)

    async def _test():
        with patch("app.adapters.accommodations.settings.rapidapi_key", "dummy-key"), \
             patch("app.adapters.accommodations.AsyncSession", return_value=mock_session):
            deals = await adapter.fetch_booking(q, redis_client=None)
            assert len(deals) == 1
            assert deals[0].accommodation_name == "Hotel Test Bergamo"
            assert "Bergamo (2N)" in (deals[0].matrix_context or "")
            assert "Breakfast" in (deals[0].matrix_context or "")
    run_async(_test())


def test_osm_location_cache_does_not_break_booking_location():
    import json
    from unittest.mock import AsyncMock, MagicMock
    from app.main import redis_client
    from app.services.locations import resolve_booking_location

    async def _test():
        cache_key = "travel:location_cache:verona_audit_test"
        redis_client.set(cache_key, json.dumps({"latitude": 45.4384, "longitude": 10.9916}))

        loc_resp = MagicMock()
        loc_resp.raise_for_status = MagicMock()
        loc_resp.json.return_value = [
            {"dest_id": "-132083", "dest_type": "city", "latitude": 45.4384, "longitude": 10.9916}
        ]
        mock_session = AsyncMock()
        mock_session.get.return_value = loc_resp

        dest_id, dest_type = await resolve_booking_location(
            "verona_audit_test", mock_session, {}, "booking-com.p.rapidapi.com", redis_client
        )
        assert dest_id == "-132083"
        assert dest_type == "city"
        assert mock_session.get.await_count == 1
    run_async(_test())


def test_flight_and_airbnb_caches_store_unfiltered_deals():
    import base64
    import json
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.adapters.accommodations import AccommodationAdapter
    from app.adapters.flights import FlightAdapter
    from app.main import redis_client

    async def _test():
        flight_resp = MagicMock()
        flight_resp.raise_for_status = MagicMock()
        flight_resp.json.return_value = {
            "flightOffers": [
                {
                    "token": "T_CHEAP",
                    "priceBreakdown": {"total": {"units": 40, "nanos": 0}},
                    "segments": [{
                        "legs": [{
                            "carriersData": [{"name": "Ryanair"}],
                            "flightInfo": {"flightNumber": "FR100"},
                            "departureTime": "2026-12-01T08:00:00",
                            "departureAirport": {"code": "BGY"},
                            "arrivalAirport": {"code": "BCN"},
                        }]
                    }],
                },
                {
                    "token": "T_PRICEY",
                    "priceBreakdown": {"total": {"units": 120, "nanos": 0}},
                    "segments": [{
                        "legs": [{
                            "carriersData": [{"name": "Vueling"}],
                            "flightInfo": {"flightNumber": "VY200"},
                            "departureTime": "2026-12-01T14:00:00",
                            "departureAirport": {"code": "BGY"},
                            "arrivalAirport": {"code": "BCN"},
                        }]
                    }],
                },
            ]
        }
        flight_session = AsyncMock()
        flight_session.get.return_value = flight_resp

        fl_adapter = FlightAdapter()
        q_tight = SearchQuery(
            mode="FLIGHT_ONLY", origin="BGY", destination="BCN", date_from="2026-12-01", max_price_eur=60.0
        )
        q_wide = SearchQuery(
            mode="FLIGHT_ONLY", origin="BGY", destination="BCN", date_from="2026-12-01"
        )
        with patch("app.adapters.flights.settings.rapidapi_key", "dummy-key"):
            deals_tight = await fl_adapter._fetch_single_leg(
                "BGY", "BCN", "2026-12-01", q_tight, redis_client=redis_client, http_session=flight_session
            )
            deals_wide = await fl_adapter._fetch_single_leg(
                "BGY", "BCN", "2026-12-01", q_wide, redis_client=redis_client, http_session=flight_session
            )
        assert len(deals_tight) == 1
        assert len(deals_wide) == 2
        assert flight_session.get.await_count == 1

        id_1 = base64.b64encode(b"DemandStayListing:500001").decode()
        id_2 = base64.b64encode(b"DemandStayListing:500002").decode()
        mock_payload = {
            "niobeClientData": [[
                "StaysSearch:{}",
                {
                    "data": {
                        "presentation": {
                            "staysSearch": {
                                "results": {
                                    "searchResults": [
                                        {
                                            "demandStayListing": {
                                                "id": id_1,
                                                "location": {"coordinate": {"latitude": 52.3704, "longitude": 4.8950}},
                                            },
                                            "nameLocalized": {"localizedStringWithTranslationPreference": "Central Loft"},
                                            "structuredDisplayPrice": {"primaryLine": {"price": "90 € in totale"}},
                                        },
                                        {
                                            "demandStayListing": {
                                                "id": id_2,
                                                "location": {"coordinate": {"latitude": 52.3855, "longitude": 4.8346}},
                                            },
                                            "nameLocalized": {"localizedStringWithTranslationPreference": "West Studio"},
                                            "structuredDisplayPrice": {"primaryLine": {"price": "200 € in totale"}},
                                        },
                                    ]
                                }
                            }
                        }
                    }
                },
            ]]
        }
        abnb_resp = MagicMock()
        abnb_resp.status_code = 200
        abnb_resp.text = f'<html><script id="data-deferred-state-0">{json.dumps(mock_payload)}</script></html>'
        abnb_session = AsyncMock()
        abnb_session.get.return_value = abnb_resp

        acc_adapter = AccommodationAdapter()
        q_abnb_tight = SearchQuery(
            mode="ACCOMMODATION_ONLY",
            hotel_city="Amsterdam",
            date_from="2026-12-05",
            nights=2,
            max_price_hotel_eur=100.0,
            max_distance_km=2.0,
        )
        q_abnb_wide = SearchQuery(
            mode="ACCOMMODATION_ONLY",
            hotel_city="Amsterdam",
            date_from="2026-12-05",
            nights=2,
        )
        abnb_tight = await acc_adapter.fetch_airbnb(q_abnb_tight, redis_client=redis_client, http_session=abnb_session)
        abnb_wide = await acc_adapter.fetch_airbnb(q_abnb_wide, redis_client=redis_client, http_session=abnb_session)
        assert len(abnb_tight) == 1
        assert len(abnb_wide) == 2
        assert abnb_session.get.await_count == 1
    run_async(_test())


def test_word_boundary_city_and_vpn_matching():
    from unittest.mock import AsyncMock, MagicMock
    from app.adapters.accommodations import resolve_accommodation_vpn
    from app.services.locations import KNOWN_CITY_CENTERS, resolve_city_center_coordinates

    async def _test():
        # "Venice Mestre" must resolve to Venice, not Nice (which appears earlier in KNOWN_CITY_CENTERS).
        lat_v, lng_v = await resolve_city_center_coordinates("Venice Mestre")
        assert (lat_v, lng_v) == KNOWN_CITY_CENTERS["venice"]

        # "Agrigento" must not falsely match "gent" (Ghent, Belgium).
        nom_resp = MagicMock()
        nom_resp.status_code = 200
        nom_resp.json.return_value = []
        mock_session = AsyncMock()
        mock_session.get.return_value = nom_resp
        lat_a, lng_a = await resolve_city_center_coordinates("Agrigento", session=mock_session)
        assert (lat_a, lng_a) == (None, None)
        assert resolve_accommodation_vpn("Agrigento", "AUTO") != "BE"
    run_async(_test())


def test_flight_leg_inflight_deduplication():
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.adapters.flights import FlightAdapter
    from app.main import redis_client

    async def _test():
        call_count = 0

        async def slow_get(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(0.05)
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            resp.json.return_value = {
                "flightOffers": [{
                    "token": "T_DEDUP",
                    "priceBreakdown": {"total": {"units": 55, "nanos": 0}},
                    "segments": [{
                        "legs": [{
                            "carriersData": [{"name": "Ryanair"}],
                            "flightInfo": {"flightNumber": "FR777"},
                            "departureTime": "2026-12-10T09:00:00",
                            "departureAirport": {"code": "MXP"},
                            "arrivalAirport": {"code": "MAD"},
                        }]
                    }],
                }]
            }
            return resp

        mock_session = AsyncMock()
        mock_session.get.side_effect = slow_get
        adapter = FlightAdapter()
        q = SearchQuery(mode="FLIGHT_ONLY", origin="MXP", destination="MAD", date_from="2026-12-10")

        with patch("app.adapters.flights.settings.rapidapi_key", "dummy-key"):
            r1, r2 = await asyncio.gather(
                adapter._fetch_single_leg("MXP", "MAD", "2026-12-10", q, redis_client=redis_client, http_session=mock_session),
                adapter._fetch_single_leg("MXP", "MAD", "2026-12-10", q, redis_client=redis_client, http_session=mock_session),
            )
        assert len(r1) == 1 and len(r2) == 1
        assert call_count == 1
    run_async(_test())


def test_booking_adapter_survives_malformed_hotel_entry():
    from unittest.mock import AsyncMock, MagicMock, patch
    from app.adapters.accommodations import AccommodationAdapter

    loc_resp = MagicMock()
    loc_resp.raise_for_status = MagicMock()
    loc_resp.json.return_value = [{"dest_id": "-2222", "dest_type": "city", "latitude": 45.46, "longitude": 9.19}]

    hotel_resp = MagicMock()
    hotel_resp.raise_for_status = MagicMock()
    hotel_resp.json.return_value = {
        "result": [
            {"hotel_id": 1, "hotel_name": "Broken Price Hotel", "min_total_price": None},
            {
                "hotel_id": 2,
                "hotel_name": "Center Zero Dist Hotel",
                "min_total_price": 140.0,
                "distance_to_cc": 0,
                "class": 4,
                "review_score": 8.9,
            },
        ]
    }
    mock_session = AsyncMock()
    mock_session.get.side_effect = [loc_resp, hotel_resp]
    adapter = AccommodationAdapter()
    q = SearchQuery(mode="ACCOMMODATION_ONLY", hotel_city="Milano", date_from="2026-12-12", nights=2, adults=1)

    async def _test():
        with patch("app.adapters.accommodations.settings.rapidapi_key", "dummy-key"):
            deals = await adapter.fetch_booking(q, redis_client=None, http_session=mock_session)
            assert len(deals) == 1
            assert deals[0].accommodation_name == "Center Zero Dist Hotel"
            assert deals[0].distance_to_center_km == 0.0
    run_async(_test())


def test_null_origin_destination_and_codeshare_route_isolation():
    from unittest.mock import AsyncMock, patch

    async def _test():
        with patch("app.adapters.accommodations.settings.rapidapi_key", ""), \
             patch("app.main.accommodation_adapter.fetch_airbnb", new=AsyncMock(return_value=[])):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                res = await client.post(
                    "/api/v1/search/?save_history=false&force_live=true",
                    json={
                        "mode": "ACCOMMODATION_ONLY",
                        "origin": None,
                        "destination": None,
                        "hotel_city": "Bergamo",
                        "date_from": " 2026-12-15 ",
                        "nights": 2,
                    },
                )
                assert res.status_code == 200

        # Two round-trip flights from different airports (CRL vs BRU) at identical times must remain distinct.
        rt_crl = TravelDeal(
            id="RT_CRL",
            provider="Direct Carriers A/R (0% Markup)",
            sub_provider="Ryanair",
            deal_type="flight",
            trip_type="round_trip",
            matrix_context="2026-12-15 ➔ 2026-12-17 (2N A/R)",
            price_eur=60.0,
            departure_time="08:30",
            return_departure_time="20:15",
            origin="CRL",
            destination="BGY",
            return_origin="BGY",
            return_destination="CRL",
            deep_link="https://ryanair.com/crl",
        )
        rt_bru = TravelDeal(
            id="RT_BRU",
            provider="Direct Carriers A/R (0% Markup)",
            sub_provider="Brussels Airlines",
            deal_type="flight",
            trip_type="round_trip",
            matrix_context="2026-12-15 ➔ 2026-12-17 (2N A/R)",
            price_eur=90.0,
            departure_time="08:30",
            return_departure_time="20:15",
            origin="BRU",
            destination="BGY",
            return_origin="BGY",
            return_destination="BRU",
            deep_link="https://brusselsairlines.com/bru",
        )

        async def fake_fetch(atomic_q, redis_client=None, http_session=None):
            return [rt_crl] if atomic_q.origin == "CRL" else [rt_bru]

        with patch("app.main.flight_adapter.fetch_skyscanner", side_effect=fake_fetch):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                res = await client.post(
                    "/api/v1/search/?save_history=false&force_live=true",
                    json={
                        "mode": "FLIGHT_ONLY",
                        "trip_type": "ROUND_TRIP",
                        "origin": "CRL, BRU",
                        "destination": "BGY",
                        "date_from": "2026-12-15",
                        "nights": 2,
                    },
                )
                assert res.status_code == 200
                deals = res.json()["deals"]
                assert len(deals) == 2
                origins = {d["origin"] for d in deals}
                assert origins == {"CRL", "BRU"}
    run_async(_test())





