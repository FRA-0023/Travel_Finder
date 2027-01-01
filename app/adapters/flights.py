from app.models import SearchQuery, TravelDeal
from app.config import settings
from app.services.quota import increment_quota
from datetime import datetime, timedelta
import asyncio
import json
from contextlib import asynccontextmanager
from weakref import WeakKeyDictionary
from curl_cffi.requests import AsyncSession


@asynccontextmanager
async def _use_or_create_session(http_session: AsyncSession | None = None):
    if http_session is not None:
        yield http_session
    else:
        async with AsyncSession(impersonate="chrome110") as local_session:
            yield local_session

KNOWN_METRO_CODES = {"MIL", "ROM", "LON", "PAR", "NYC", "BER", "WAS", "CHI", "TYO", "STO", "MOW", "RIO", "SAO", "BUE"}

CARRIER_METRO_HUBS = {
    "ryanair": {"MIL": "BGY", "ROM": "CIA", "LON": "STN", "PAR": "BVA"},
    "easyjet": {"MIL": "MXP", "ROM": "FCO", "LON": "LGW", "PAR": "CDG"},
    "wizz":    {"MIL": "MXP", "ROM": "FCO", "LON": "LTN", "PAR": "ORY"}
}

def sanitize_iata(code: str, airline_key: str) -> tuple[str, bool]:
    clean = code.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
    is_metro = clean in KNOWN_METRO_CODES
    if is_metro and airline_key in CARRIER_METRO_HUBS:
        mapped = CARRIER_METRO_HUBS[airline_key].get(clean)
        if mapped:
            return mapped, False
    return clean, is_metro

AIRPORT_TO_COUNTRY = {
    # USA
    "JFK": "US", "EWR": "US", "LGA": "US", "NYC": "US", "MIA": "US", "LAX": "US", "SFO": "US", "ORD": "US", "BOS": "US", "WAS": "US",
    # UK
    "LHR": "GB", "LGW": "GB", "STN": "GB", "LTN": "GB", "LON": "GB", "MAN": "GB", "EDI": "GB",
    # Spagna
    "BCN": "ES", "MAD": "ES", "VLC": "ES", "AGP": "ES", "IBZ": "ES", "PMI": "ES", "SVQ": "ES",
    # Francia
    "CDG": "FR", "ORY": "FR", "BVA": "FR", "PAR": "FR", "NCE": "FR", "LYS": "FR", "MRS": "FR",
    # Germania
    "BER": "DE", "FRA": "DE", "MUC": "DE", "HAM": "DE", "DUS": "DE", "CGN": "DE",
    # Olanda / Belgio
    "AMS": "NL", "EIN": "NL", "BRU": "BE", "CRL": "BE",
    # Portogallo
    "LIS": "PT", "OPO": "PT", "FAO": "PT",
    # Irlanda / Austria / Svizzera
    "DUB": "IE", "VIE": "AT", "ZRH": "CH", "GVA": "CH",
    # Polonia
    "WAW": "PL", "KRK": "PL", "WRO": "PL", "GDN": "PL",
    # Grecia / Turchia
    "ATH": "GR", "SKG": "GR", "IST": "TR", "SAW": "TR", "AYT": "TR",
    # Emirati / Giappone
    "DXB": "AE", "AUH": "AE", "HND": "JP", "NRT": "JP", "KIX": "JP", "TYO": "JP",
    # Italia
    "BGY": "IT", "MXP": "IT", "LIN": "IT", "MIL": "IT", "FCO": "IT", "CIA": "IT", "ROM": "IT",
    "NAP": "IT", "VCE": "IT", "BLQ": "IT", "CTA": "IT", "PMO": "IT", "BRI": "IT", "TRN": "IT"
}

BOOKING_VALID_LOCALES = {
    'en-gb', 'en-us', 'de', 'nl', 'fr', 'es', 'es-ar', 'es-mx', 'ca', 'it',
    'pt-pt', 'pt-br', 'no', 'fi', 'sv', 'da', 'cs', 'hu', 'ro', 'ja', 'zh-cn',
    'zh-tw', 'pl', 'el', 'ru', 'tr', 'bg', 'ar', 'ko', 'he', 'lv', 'uk', 'id',
    'ms', 'th', 'et', 'hr', 'lt', 'sk', 'sr', 'sl', 'vi', 'tl', 'is'
}

POS_CONFIG = {
    "IT": {"locale": "it", "gl": "it", "hl": "it", "name": "Italia", "flag": "🇮🇹", "market_ryanair": "it/it", "market_easyjet": "it", "market_wizz": "it-it"},
    "US": {"locale": "en-us", "gl": "us", "hl": "en", "name": "Stati Uniti", "flag": "🇺🇸", "market_ryanair": "gb/en", "market_easyjet": "en", "market_wizz": "en-gb"},
    "GB": {"locale": "en-gb", "gl": "uk", "hl": "en-GB", "name": "Regno Unito", "flag": "🇬🇧", "market_ryanair": "gb/en", "market_easyjet": "en", "market_wizz": "en-gb"},
    "ES": {"locale": "es", "gl": "es", "hl": "es", "name": "Spagna", "flag": "🇪🇸", "market_ryanair": "es/es", "market_easyjet": "es", "market_wizz": "es-es"},
    "PL": {"locale": "pl", "gl": "pl", "hl": "pl", "name": "Polonia", "flag": "🇵🇱", "market_ryanair": "pl/pl", "market_easyjet": "en", "market_wizz": "pl-pl"},
    "DE": {"locale": "de", "gl": "de", "hl": "de", "name": "Germania", "flag": "🇩🇪", "market_ryanair": "de/de", "market_easyjet": "de", "market_wizz": "de-de"},
    "FR": {"locale": "fr", "gl": "fr", "hl": "fr", "name": "Francia", "flag": "🇫🇷", "market_ryanair": "fr/fr", "market_easyjet": "fr", "market_wizz": "fr-fr"},
    "BE": {"locale": "fr", "gl": "be", "hl": "fr", "name": "Belgio", "flag": "🇧🇪", "market_ryanair": "fr/be", "market_easyjet": "fr", "market_wizz": "en-gb"},
    "NL": {"locale": "nl", "gl": "nl", "hl": "nl", "name": "Paesi Bassi", "flag": "🇳🇱", "market_ryanair": "nl/nl", "market_easyjet": "nl", "market_wizz": "en-gb"},
    "AT": {"locale": "de", "gl": "at", "hl": "de", "name": "Austria", "flag": "🇦🇹", "market_ryanair": "de/at", "market_easyjet": "de", "market_wizz": "de-de"},
    "CH": {"locale": "de", "gl": "ch", "hl": "de", "name": "Svizzera", "flag": "🇨🇭", "market_ryanair": "de/ch", "market_easyjet": "de", "market_wizz": "de-de"},
    "IE": {"locale": "en-gb", "gl": "ie", "hl": "en", "name": "Irlanda", "flag": "🇮🇪", "market_ryanair": "en/ie", "market_easyjet": "en", "market_wizz": "en-gb"},
    "GR": {"locale": "el", "gl": "gr", "hl": "el", "name": "Grecia", "flag": "🇬🇷", "market_ryanair": "el/gr", "market_easyjet": "en", "market_wizz": "en-gb"},
    "RO": {"locale": "ro", "gl": "ro", "hl": "ro", "name": "Romania", "flag": "🇷🇴", "market_ryanair": "ro/ro", "market_easyjet": "en", "market_wizz": "en-gb"},
    "TR": {"locale": "tr", "gl": "tr", "hl": "tr", "name": "Turchia", "flag": "🇹🇷", "market_ryanair": "gb/en", "market_easyjet": "en", "market_wizz": "tr-tr"},
    "PT": {"locale": "pt-pt", "gl": "pt", "hl": "pt", "name": "Portogallo", "flag": "🇵🇹", "market_ryanair": "pt/pt", "market_easyjet": "pt", "market_wizz": "en-gb"}
}

def build_direct_airline_link(
    airline: str,
    origin: str,
    destination: str,
    date: str,
    adults: int,
    flight_number: str = "",
    is_direct: bool = True,
    vpn_country: str = "IT"
) -> str:
    air_low = str(airline or "").lower()
    fn_low = str(flight_number or "").lower()
    pos = POS_CONFIG.get(vpn_country.upper(), POS_CONFIG["IT"])

    # Direct carrier deep-links avoid OTA markups and preserve the active POS market/currency;
    # low-cost booking engines reject generic metro codes (MIL, ROM), so those map to carrier hubs or fall back to Google Flights.
    is_ryanair = "ryanair" in air_low or "malta air" in air_low or "buzz" in air_low or fn_low.startswith("fr") or fn_low.startswith("al")
    is_easyjet = "easyjet" in air_low or fn_low.startswith("u2") or fn_low.startswith("ezy")
    is_wizz = "wizz" in air_low or fn_low.startswith("w6") or fn_low.startswith("w4")
    is_emirates = "emirates" in air_low or fn_low.startswith("ek")
    is_aa = "american" in air_low or fn_low.startswith("aa")
    is_finnair = "finnair" in air_low or fn_low.startswith("ay")
    is_ita = "ita airways" in air_low or "alitalia" in air_low or fn_low.startswith("az")
    is_tap = "tap" in air_low or fn_low.startswith("tp")
    is_ba = "british" in air_low or fn_low.startswith("ba")
    is_iberia = "iberia" in air_low or fn_low.startswith("ib")
    is_ju = "serbia" in air_low or fn_low.startswith("ju")

    if is_ryanair:
        o_clean, o_metro = sanitize_iata(origin, "ryanair")
        d_clean, d_metro = sanitize_iata(destination, "ryanair")
        if o_metro or d_metro:
            qualifier = "nonstop" if is_direct else "oneway"
            return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}&gl={pos['gl']}&hl={pos['hl']}"
        m_ry = pos.get("market_ryanair", "it/it")
        return (
            f"https://www.ryanair.com/{m_ry}/trip/flights/select?"
            f"originIata={o_clean}&destinationIata={d_clean}&dateOut={date}&adults={adults}"
            f"&isConnectedFlight=false&isReturn=false&discount=0"
            f"&tpStartDate={date}&tpAdults={adults}&tpOriginIata={o_clean}&tpDestinationIata={d_clean}"
            f"&tpIsConnectedFlight=false&tpIsReturn=false"
        )
    elif is_easyjet:
        o_clean, o_metro = sanitize_iata(origin, "easyjet")
        d_clean, d_metro = sanitize_iata(destination, "easyjet")
        if o_metro or d_metro:
            qualifier = "nonstop" if is_direct else "oneway"
            return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}&gl={pos['gl']}&hl={pos['hl']}"
        m_ej = pos.get("market_easyjet", "it")
        return f"https://www.easyjet.com/{m_ej}/buy/flights?origin={o_clean}&destination={d_clean}&outboundDate={date}&adults={adults}"
    elif is_wizz:
        o_clean, o_metro = sanitize_iata(origin, "wizz")
        d_clean, d_metro = sanitize_iata(destination, "wizz")
        if o_metro or d_metro:
            qualifier = "nonstop" if is_direct else "oneway"
            return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}&gl={pos['gl']}&hl={pos['hl']}"
        m_wz = pos.get("market_wizz", "it-it")
        return f"https://wizzair.com/{m_wz}/booking/select-flight/{o_clean}/{d_clean}/{date}/null/{adults}/0/0/null"
    elif is_emirates:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        return f"https://www.emirates.com/{pos['gl']}/english/book/?from={o_clean}&to={d_clean}&departureDate={date}"
    elif is_aa:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        return f"https://www.aa.com/booking/find-flights?tripType=oneWay&originAirport={o_clean}&destinationAirport={d_clean}&departDate={date}&adults={adults}"
    elif is_finnair:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        return f"https://www.finnair.com/{pos['gl']}-{pos['hl']}/prenota-un-volo?origin={o_clean}&destination={d_clean}&departureDate={date}"
    elif is_ita:
        return "https://www.ita-airways.com/it_it"
    elif is_tap:
        return f"https://www.flytap.com/{pos['gl']}-{pos['hl']}"
    elif is_ba:
        return f"https://www.britishairways.com/travel/home/public/{pos['hl']}_{pos['gl']}"
    elif is_iberia:
        return f"https://www.iberia.com/{pos['gl']}/"
    elif is_ju:
        return "https://www.airserbia.com/"
    else:
        o_clean = origin.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        d_clean = destination.replace(".AIRPORT", "").replace(".CITY", "").strip().upper()
        qualifier = "nonstop" if is_direct else "oneway"
        return f"https://www.google.com/travel/flights?q=Flights%20from%20{o_clean}%20to%20{d_clean}%20on%20{date}%20{qualifier}&gl={pos['gl']}&hl={pos['hl']}"

COMMON_CITY_TO_IATA = {
    "MILANO": "MIL", "MILAN": "MIL",
    "ROMA": "ROM", "ROME": "ROM",
    "LONDRA": "LON", "LONDON": "LON",
    "PARIGI": "PAR", "PARIS": "PAR",
    "NEW YORK": "NYC", "NEWYORK": "NYC", "NEW-YORK": "NYC",
    "BERLINO": "BER", "BERLIN": "BER",
    "BARCELLONA": "BCN", "BARCELONA": "BCN",
    "MADRID": "MAD",
    "AMSTERDAM": "AMS",
    "LISBONA": "LIS", "LISBON": "LIS",
    "DUBLINO": "DUB", "DUBLIN": "DUB",
    "VIENNA": "VIE",
    "BRUXELLES": "BRU", "BRUSSELS": "BRU",
    "MONACO": "MUC", "MUNICH": "MUC",
    "FRANCOFORTE": "FRA", "FRANKFURT": "FRA",
    "TOKYO": "TYO",
    "DUBAI": "DXB",
    "ZURIGO": "ZRH", "ZURICH": "ZRH",
    "GINEVRA": "GVA", "GENEVA": "GVA",
    "VENEZIA": "VCE", "VENICE": "VCE",
    "NAPOLI": "NAP", "NAPLES": "NAP",
    "TORINO": "TRN", "TURIN": "TRN",
    "BOLOGNA": "BLQ",
    "PALERMO": "PMO",
    "CATANIA": "CTA",
    "BARI": "BRI"
}

def format_location_code(raw_code: str) -> str:
    c = (raw_code or "").strip().upper()
    if not c:
        return ""
    if "." in c:
        return c
    if c in COMMON_CITY_TO_IATA:
        c = COMMON_CITY_TO_IATA[c]
    if c in KNOWN_METRO_CODES:
        return f"{c}.CITY"
    return f"{c}.AIRPORT"

class FlightAdapter:
    def __init__(self):
        self._loop_locks: WeakKeyDictionary[asyncio.AbstractEventLoop, dict[str, asyncio.Lock]] = WeakKeyDictionary()

    def _get_leg_lock(self, cache_key: str) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        locks = self._loop_locks.setdefault(loop, {})
        lock = locks.get(cache_key)
        if lock is None:
            lock = asyncio.Lock()
            locks[cache_key] = lock
        return lock

    async def _fetch_single_leg(
        self,
        origin: str,
        destination: str,
        date_from: str,
        query: SearchQuery,
        redis_client=None,
        http_session: AsyncSession | None = None,
    ) -> list[TravelDeal]:
        raw_vpn = getattr(query, "vpn_country", "AUTO") or "AUTO"

        orig_tokens = [o.replace(".AIRPORT", "").replace(".CITY", "").strip().upper() for o in origin.split(",") if o.strip()]
        dest_tokens = [d.replace(".AIRPORT", "").replace(".CITY", "").strip().upper() for d in destination.split(",") if d.strip()]
        o_clean = orig_tokens[0][:3] if orig_tokens else "BGY"
        d_clean = dest_tokens[0][:3] if dest_tokens else "CRL"

        dest_country = AIRPORT_TO_COUNTRY.get(d_clean, "IT")
        orig_country = AIRPORT_TO_COUNTRY.get(o_clean, "IT")

        if raw_vpn.upper() in ("AUTO", "DEST"):
            if dest_country != "IT":
                active_pos = dest_country
            elif orig_country == "IT" and dest_country == "IT":
                # Domestic Italian routes default to Spanish POS to avoid local carrier surcharges.
                active_pos = "ES"
            else:
                active_pos = "ES"
        else:
            active_pos = raw_vpn.upper()

        active_vpn = active_pos if active_pos in POS_CONFIG else "IT"

        if not settings.rapidapi_key:
            await asyncio.sleep(0.1)
            return [TravelDeal(
                id=f"MOCK_{date_from}_{o_clean}_{d_clean}_{active_vpn}_1",
                provider="Direct Carrier (0% Markup)",
                sub_provider="Ryanair",
                deal_type="flight",
                matrix_context=f"{date_from} | {o_clean} -> {d_clean}",
                price_eur=45.50,
                required_vpn_country=active_vpn,
                flight_number="Ryanair FR1234",
                departure_time="09:15",
                origin=o_clean,
                destination=d_clean,
                deep_link=build_direct_airline_link("Ryanair", o_clean, d_clean, date_from, query.adults, is_direct=True, vpn_country=active_vpn)
            )]

        from_code = format_location_code(origin)
        to_code = format_location_code(destination)
        is_direct_requested = getattr(query, "direct_flights_only", True)
        leg_cache_key = f"flight_leg:v2:{from_code}:{to_code}:{date_from}:A{query.adults}:D{1 if is_direct_requested else 0}:VPN{active_vpn}"

        # Coalesce concurrent requests for the same leg so dual-range sweeps do not fire duplicate RapidAPI calls.
        async with self._get_leg_lock(leg_cache_key):
            # Cache each one-way leg independently by route, date, passengers, direct flag, and POS
            # so dual-range searches reuse legs across combinations (e.g., 6 outbound + 6 return = 12 API calls instead of 72).
            if redis_client:
                try:
                    cached_leg = redis_client.get(leg_cache_key)
                    if cached_leg:
                        raw_str = cached_leg.decode('utf-8') if isinstance(cached_leg, bytes) else cached_leg
                        cached_data = json.loads(raw_str)
                        cached_deals = [TravelDeal(**d) for d in cached_data]
                        if query.max_price_eur:
                            cached_deals = [d for d in cached_deals if d.price_eur <= query.max_price_eur]
                        return cached_deals
                except Exception as ce:
                    print(f"Error reading flight leg cache: {ce}")

            headers = {
                "X-RapidAPI-Key": settings.rapidapi_key,
                "X-RapidAPI-Host": settings.rapidapi_booking_host
            }
            
            try:
                async with _use_or_create_session(http_session) as session:
                    url = f"https://{settings.rapidapi_booking_host}/v1/flights/search"

                    # Booking's CHEAPEST sort fills the first page with 1-2 stop itineraries and crowds out nonstop options;
                    # use BEST when direct flights are requested so nonstop fares surface first.
                    order_by_val = "BEST" if is_direct_requested else "CHEAPEST"

                    pos_info = POS_CONFIG.get(active_vpn, POS_CONFIG["IT"])
                    cand_locale = pos_info.get("locale", "it")
                    api_locale = cand_locale if cand_locale in BOOKING_VALID_LOCALES else "it"

                    search_params = {
                        "depart_date": date_from,
                        "from_code": from_code,
                        "to_code": to_code,
                        "locale": api_locale,
                        "page_number": "0",
                        "currency": "EUR",
                        "adults": str(query.adults),
                        "order_by": order_by_val,
                        "flight_type": "ONEWAY",
                        "cabin_class": "ECONOMY"
                    }
                    
                    response = await session.get(url, params=search_params, headers=headers, timeout=15)
                    response.raise_for_status()

                    if redis_client:
                        increment_quota(redis_client, 1)

                    data = response.json()
                    deals = []
                    for offer in data.get("flightOffers", [])[:30]:
                        try:
                            price = offer["priceBreakdown"]["total"]["units"] + (offer["priceBreakdown"]["total"]["nanos"] / 1e9)
                            if price <= 0:
                                continue
                                
                            seg = offer.get("segments", [{}])[0]
                            legs = seg.get("legs", [])
                            if not legs:
                                continue
                            first_leg = legs[0]
                            last_leg = legs[-1]
                            is_direct = len(legs) == 1
                            
                            if is_direct_requested and not is_direct:
                                continue
                            
                            carriers = first_leg.get("carriersData", [{}])
                            airline = carriers[0].get("name") if carriers and carriers[0].get("name") else "Airline"
                            flight_num = first_leg.get("flightInfo", {}).get("flightNumber", f"FLIGHT-{str(offer.get('token'))[:5]}")
                            depart_time = first_leg.get("departureTime", "")[:16].split("T")[-1] if "T" in first_leg.get("departureTime", "") else ""
                            
                            actual_dep = (first_leg.get("departureAirport", {}).get("code") or o_clean).strip().upper()[:3]
                            actual_arr = (last_leg.get("arrivalAirport", {}).get("code") or d_clean).strip().upper()[:3]
                            
                            arr_country = AIRPORT_TO_COUNTRY.get(actual_arr, dest_country)
                            deal_vpn = arr_country if raw_vpn.upper() in ("AUTO", "DEST") and arr_country in POS_CONFIG and arr_country != "IT" else active_vpn

                            stops_str = ""
                            if not is_direct:
                                stop_airports = [
                                    leg.get("arrivalAirport", {}).get("code")
                                    for leg in legs[:-1]
                                    if leg.get("arrivalAirport", {}).get("code")
                                ]
                                stop_label = f" via {', '.join(stop_airports)}" if stop_airports else ""
                                stops_str = f" ({len(legs)-1} scalo{stop_label})"
                            
                            direct_link = build_direct_airline_link(
                                airline,
                                actual_dep,
                                actual_arr,
                                date_from,
                                query.adults,
                                flight_num,
                                is_direct=is_direct,
                                vpn_country=deal_vpn
                            )
                            ctx = f"{date_from} | {actual_dep} -> {actual_arr}"
                            
                            deals.append(TravelDeal(
                                id=offer.get("token", f"{date_from}_{actual_dep}_{actual_arr}_{flight_num}_{active_vpn}"),
                                provider="Direct Carrier (0% Markup)",
                                sub_provider=airline,
                                deal_type="flight",
                                trip_type="oneway",
                                matrix_context=ctx,
                                price_eur=float(price),
                                required_vpn_country=deal_vpn,
                                flight_number=f"{airline} {flight_num}{stops_str}",
                                departure_time=depart_time,
                                origin=actual_dep,
                                destination=actual_arr,
                                deep_link=direct_link
                            ))

                        except Exception as ex:
                            print(f"Error parsing flight offer: {ex}")

                    # Persist unfiltered legs for 24h so a tight budget query never poisons cache for broader searches.
                    if redis_client and deals:
                        try:
                            serialized = json.dumps([d.model_dump() for d in deals])
                            if hasattr(redis_client, 'setex'):
                                redis_client.setex(leg_cache_key, 86400, serialized)
                        except Exception as se:
                            print(f"Redis leg save error: {se}")

                    if query.max_price_eur:
                        deals = [d for d in deals if d.price_eur <= query.max_price_eur]
                    return deals
            except Exception as e:
                # Capture up to 250 chars of the error body to diagnose 400 validation rejections from Booking Flights.
                resp = getattr(e, 'response', None)
                detail = f" | Body: {resp.text[:250]}" if resp is not None and hasattr(resp, 'text') else ""
                print(f"Booking Flights API Error: {e}{detail}")
                return []

    async def fetch_skyscanner(
        self,
        query: SearchQuery,
        redis_client=None,
        http_session: AsyncSession | None = None,
    ) -> list[TravelDeal]:
        if getattr(query, "trip_type", "ONEWAY") == "ROUND_TRIP":
            try:
                start_dt = datetime.strptime(query.date_from, "%Y-%m-%d")
                ret_dt = start_dt + timedelta(days=query.nights)
                ret_date = ret_dt.strftime("%Y-%m-%d")
            except Exception:
                ret_date = query.date_from

            outbound_deals, return_deals = await asyncio.gather(
                self._fetch_single_leg(
                    query.origin,
                    query.destination,
                    query.date_from,
                    query,
                    redis_client=redis_client,
                    http_session=http_session,
                ),
                self._fetch_single_leg(
                    query.destination,
                    query.origin,
                    ret_date,
                    query,
                    redis_client=redis_client,
                    http_session=http_session,
                ),
            )

            from app.services.matrix import pair_round_trip_flights
            return pair_round_trip_flights(outbound_deals, return_deals, query)

        return await self._fetch_single_leg(
            query.origin,
            query.destination,
            query.date_from,
            query,
            redis_client=redis_client,
            http_session=http_session,
        )
