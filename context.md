# Travel Finder (Flight & Accommodation Scraper)

## Visione & Scopo del Progetto
Engine deterministico e modulare per la ricerca, comparazione e aggregazione di voli e alloggi al minor prezzo possibile. Il sistema interroga sorgenti pubbliche e aggregatori (Skyscanner, Google Flights, Booking.com, Airbnb) tramite API dirette/interne o scraping strutturato a basso overhead, normalizzando le offerte per consentire all'utente di identificare la combinazione ottimale di viaggio.

## Decisioni & Principi Consolidati
1. **Scopo Reale vs Over-Engineering Finanziario:** Esclusa qualsiasi complessità di arbitraggio FX o tassi interbancari. Il risparmio deriva dal confronto cross-piattaforma, dalla flessibilità su date/aeroporti alternativi e dall'individuazione del canale tariffario più economico (OTA vs fornitore diretto).
2. **Ingestion Layer Ibrido:** Priorità assoluta ad API REST JSON interne/non documentate dei metasearch (Skyscanner, Google Flights) e RapidAPI/LiteAPI per hotel, limitando i browser headless (Playwright) a fallback di emergenza.
3. **Monolite Modulare (FastAPI):** Architettura ad adapter disaccoppiati per consentire l'aggiunta di nuove sorgenti di scraping/API senza alterare il motore di normalizzazione e ranking.
