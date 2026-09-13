# Travel Finder (Flight & Accommodation Scraper)

## Visione & Scopo del Progetto
Engine deterministico e modulare per la ricerca, comparazione e aggregazione di voli e alloggi al minor prezzo possibile. Il sistema interroga sorgenti API e metasearch (RapidAPI Booking.com, con supporto sia per voli che hotel) normalizzando le offerte, gestendo finestre temporali multiple (es. 10 giorni) ed esplosioni cartesiane di aeroporti multipli, con checkout disintermediato (0% commissioni OTA) direttamente sui vettori ufficiali (Ryanair, EasyJet, Wizz Air, Emirates) e persistenza su Redis con AOF.

## Decisioni & Principi Consolidati
1. **Unico Provider API (Booking COM DataCrawler su RapidAPI):** Copre sia il comparto Voli che il comparto Hotel sotto un'unica chiave e quota mensile (530 req/mese), azzerando la frammentazione.
2. **Matrix Engine & Date Window:** La ricerca ragiona per finestre temporali (es. dal 10 al 20 dicembre) generando permutazioni atomiche one-way per i voli e soggiorni dinamici a N notti per gli hotel.
3. **Persistenza Redis Atomica (AOF):** Cache su volume locale (./redis_data) con chiavi atomiche isolate (Data + Origine + Destinazione + Notti + Filtri). Sopravvive al riavvio dei container. Ogni giorno/tratta viene salvato indipendentemente con TTL 24h.
4. **Deduplicazione Reale Multi-Data:** La chiave di unicità include Matrix Context, Flight Number, Departure Time e Price, impedendo che lo stesso codice volo operato in giorni diversi (es. Ryanair FR4474) venga scartato.
5. **Direct Carrier Booking (0% Markup):** Generazione deterministica di deep link verso i siti ufficiali dei vettori (Ryanair, EasyJet, Wizz Air, Emirates, Google Flights) per bypassare le commissioni delle OTA.
6. **Supporto Aree Metropolitane (City Hubs):** Auto-espansione dei codici IATA metro (MIL, LON, ROM, PAR, NYC, BER) con suffissi .CITY per interrogare contemporaneamente tutti gli aeroporti serviti (es. MIL interroga BGY per Ryanair e LIN/MXP per EasyJet e Brussels Airlines).
7. **Filtro Anti-Scali (Direct Flights Only):** Scarta istantaneamente voli con transiti o scali assurdi (es. voli da Bruxelles all'Italia via Dubai operati da Emirates a 1.800€).
8. **UI Executive Dark Mode:** Dashboard reattiva in Tailwind CSS e Alpine.js con evidenziazione algoritmica dell'Absolute Best (prezzo minimo assoluto) e micro-metriche.

## Stato Attuale (2026-09-13)
- **Situazione Presente:** Matrix Engine completamente operativo su Docker e Redis. Voli e hotel testati end-to-end con successo su date multiple e aeroporti multipli (CRL, BRU -> MIL). Cache a 3ms su hit, deep link diretti funzionanti.
- **Prossimo Passo:** Espansione filtri avanzati per alloggi, gestione ordinamento e comparazione avanzata voli+hotel combinati.
- **Blocchi Aperti:** Nessuno. Rate limiting e anti-bot gestiti con throttling sequenziale controllato (0.5s).

## Log delle Sessioni

### 2026-09-13
- **Integrazione RapidAPI Booking.com:** Sostituzione mock con chiamate reali sia per voli (/v1/flights/search) che per hotel (/v1/hotels/locations e /v1/hotels/search).
- **Architettura Matrix Engine & Finestra Temporale:** Implementazione range di date dinamico (date_from -> date_to) e scorporo notti per gli hotel.
- **Fix Deduplicazione e Visualizzazione Completa:** Risolto bug per cui voli giornalieri con medesimo numero di volo venivano scartati; garantita la visualizzazione del 100% dei risultati per tutte le date.
- **Deep Link Disintermediati ai Vettori:** Creata funzione uild_direct_airline_link per generare URL di acquisto diretto su Ryanair, EasyJet, Wizz Air, Emirates e Google Flights (0% markup OTA).
- **Auto-Formatting City Hubs (Multi-Airport):** Aggiunta mappatura automatica per codici metropolitani come MIL (espanso a MIL.CITY che copre BGY, MXP e LIN), permettendo di intercettare simultaneamente sia Ryanair (BGY) che EasyJet (LIN).
- **Filtro Anti-Scali & Max Price:** Inserito controllo direct_flights_only e max_price_eur per eliminare rotte con scalo intercontinentale (es. Emirates via DXB).
- **Executive UI Overhaul:** Riprogettazione completa della dashboard in Tailwind CSS (Glassmorphism, Dark Mode, Absolute Best Badge dinamico).
- **Persistenza Redis AOF:** Configurazione volume locale 
edis_data e cache atomica per query (search:v5:...).
