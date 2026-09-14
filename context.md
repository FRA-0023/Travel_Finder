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

## Stato Attuale (2026-09-14)
- **Situazione Presente:** Risolti i bug di duplicazione e segmentazione cronologia: implementata deduplicazione deterministica su Redis (`get_query_signature`), parametro `save_history=false` al caricamento da drawer (zero doppioni al click), e sincronizzazione reattiva della cronologia con la modalità di ricerca attiva (tab dedicati per Voli, Alloggi, Smart e Tutte con contatori live).
- **Prossimo Passo:** Supporto voli di ritorno (round-trip matrix), alert di variazione prezzo e monitoraggio consumo quota RapidAPI (530 req/mese).
- **Blocchi Aperti:** Nessuno. Test suite a 8/8 superata con verifica live via Puppeteer.

## Log delle Sessioni

### 2026-09-14
- **Deduplicazione Intelligente Cronologia (Anti-Duplicate):** Implementata funzione di fingerprinting canonico `get_query_signature` su `main.py` che purga query identiche prima dell'archiviazione in Redis, evitando proliferazione di duplicati quando si ri-esegue o consulta una ricerca pregressa.
- **Parametro `save_history=false` & Non-Duplicazione al Click:** Al click su una voce di cronologia nel drawer, il frontend passa `save_history=false` a `/api/v1/search/`, consentendo l'ispezione immediata dei risultati cached senza inserire doppioni nella cronologia né alterare i timestamp esistenti.
- **Cronologia Segmentata & Sincronizzata per Modalità (Voli / Alloggi / Smart):** Il drawer di cronologia ora filtra reattivamente in base alla modalità di ricerca attiva (`FLIGHT_ONLY`, `ACCOMMODATION_ONLY`, `COMBINED`). Introdotti tab di navigazione rapida (`Modalità Corrente`, `Solo Voli`, `Solo Alloggi`, `Smart Pairing`, `Tutte`) con badge numerici dedicati sia nel drawer che nell'header (`1 / 3`), e stati vuoti contestuali per modalità.
- **Matrix Window Estesa a 30 Giorni:** Eliminato il vincolo rigido dei 15 giorni (esteso fino a 30 giorni consecutivi su backend e frontend) con parsing temporale timezone-safe (`new Date(date + 'T00:00:00')`).
- **Risoluzione Output Singolo Matrici Alloggi & Pacchetti:** Risolto il bug per cui le matrici multi-data collassavano in un singolo risultato a video; assegnato ID univoco per data a ogni alloggio (`BKG_{hotel_id}_{checkin}_{nights}N`), corretto il fallback su `origins = [None]` in `ACCOMMODATION_ONLY` e indicizzato il loop DOM in Alpine.js con `:key="(deal.id || '') + '_' + index"`.
- **Deep Link Dinamici Booking.com (Check-In & Check-Out):** Creata funzione `build_booking_hotel_link` con iniezione automatica di `checkin`, `checkout`, `group_adults`, `no_rooms` e `selected_currency=EUR` nell'URL; upgrade dinamico sui record recuperati dalla cache Redis pregressa.
- **Cronologia Ricerche Persistente su Redis & Drawer UI:** Implementata archiviazione automatica delle query riuscite in Redis (`travel:search_history`) limitata a 50 voci, con endpoint dedicati `GET /api/v1/history/` e `DELETE /api/v1/history/`. Drawer a comparsa nella dashboard per consultare e ricaricare con un click le ricerche precedenti.
- **Internazionalizzazione Bilingue (IT | EN):** Switcher reattivo di lingua nell'header con dizionario completo per etichette, filtri, notifiche di sistema e persistenza in `localStorage`.
- **Ottimizzazione Ergonomica & Riduzione Scala UI del 10%:** Compattato il margine verticale dell'header e ridotta la scala globale dell'interfaccia a zoom 0.90 per massimizzare la densità visiva e il controllo informativo in stile dashboard executive.
- **Resilienza Schemi Pydantic:** Resi opzionali i campi `origin` e `destination` in `SearchQuery` per la modalità `ACCOMMODATION_ONLY`, scongiurando errori 422 di validazione.
- **Test Suite Completa:** Estesa la suite in `app/tests/test_integration.py` con 7 test integrati (ricerca voli, alloggi avanzati, pairing combinato, validazione schemi, endpoint cronologia, costruttore link Booking, matrice multi-data). 100% test superati con successo.
- **Filtri Avanzati Alloggi Booking.com:** Mappatura nativa su `categories_filter_ids` per `min_stars` (`class::X`), distanza (`distance::1000/3000/5000`), colazione inclusa (`mealplan::1`), preferenze letto (`bed_preference::X`) e servizi (`facility::107` wifi, `facility::2` parking, `facility::16` ac, `facility::433` pool, `facility::11` fitness).
- **Defense-in-Depth Post-Filtering:** Validazione deterministica post-fetch su distanza effettiva dal centro (`distance_to_cc`), colazione inclusa (`hotel_include_breakfast` e benefits) e verifica ID servizi in `hotel_facilities`.
- **Algoritmo di Pairing Automatico (COMBINED Mode):** Implementata funzione `generate_combined_packages` che raggruppa voli e hotel per data di partenza/check-in condivisa, calcola il costo totale combinato per ogni permutazione, isola le combinazioni a costo minimo e le restituisce in cima ai risultati.
- **Dual-Acquire Checkout Disintermediato:** Ogni pacchetto combinato espone due pulsanti di checkout indipendenti: acquisto diretto sul sito del vettore aereo (Ryanair, EasyJet, ecc. a markup 0%) e prenotazione diretta su Booking.com.
- **Cache Atomica Redis v6:** Aggiornata la chiave serializzata a `search:v6:...` integrando tutti i nuovi parametri di filtro e garantendo la coesistenza senza collisioni con le chiavi precedenti.
- **Dashboard UI Glassmorphism:** Aggiornati i controlli di ricerca con selettori di distanza, colazione, tipologia letto e pillole di attivazione rapida servizi; aggiornata la tabella risultati con badge `SMART PACKAGE`, evidenziazione `Absolute Best Package` e doppio pulsante di acquisto.
- **Fix Deep Link Vettori (Ryanair SPA Router):** Risolto il mancato avvio automatico della ricerca su Ryanair.com integrando nella querystring i parametri obbligatori del router SPA (`dateOut`, `adults`, `isConnectedFlight=false`, `isReturn=false` affiancati ai prefissi `tp*`). Implementato upgrade dinamico sui record in cache Redis senza invalidare le quote RapidAPI.
- **Testing & QA:** Riscritto `test_integration.py` con `httpx.AsyncClient` e `ASGITransport`, testando la ricerca voli, alloggi con filtri avanzati, algoritmo di pairing cartesiano e validazione schemi. 100% test passati.

### 2026-09-13
- **Integrazione RapidAPI Booking.com:** Sostituzione mock con chiamate reali sia per voli (/v1/flights/search) che per hotel (/v1/hotels/locations e /v1/hotels/search).
- **Architettura Matrix Engine & Finestra Temporale:** Implementazione range di date dinamico (date_from -> date_to) e scorporo notti per gli hotel.
- **Fix Deduplicazione e Visualizzazione Completa:** Risolto bug per cui voli giornalieri con medesimo numero di volo venivano scartati; garantita la visualizzazione del 100% dei risultati per tutte le date.
- **Deep Link Disintermediati ai Vettori:** Creata funzione build_direct_airline_link per generare URL di acquisto diretto su Ryanair, EasyJet, Wizz Air, Emirates e Google Flights (0% markup OTA).
- **Auto-Formatting City Hubs (Multi-Airport):** Aggiunta mappatura automatica per codici metropolitani come MIL (espanso a MIL.CITY che copre BGY, MXP e LIN), permettendo di intercettare simultaneamente sia Ryanair (BGY) che EasyJet (LIN).
- **Filtro Anti-Scali & Max Price:** Inserito controllo direct_flights_only e max_price_eur per eliminare rotte con scalo intercontinentale (es. Emirates via DXB).
- **Executive UI Overhaul:** Riprogettazione completa della dashboard in Tailwind CSS (Glassmorphism, Dark Mode, Absolute Best Badge dinamico).
- **Persistenza Redis AOF:** Configurazione volume locale redis_data e cache atomica per query (search:v5:...).
