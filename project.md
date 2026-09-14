# Project Status

## Current Phase
**Fase 1 completata.** Architettura solida (FastAPI, Redis AOF, RapidAPI Booking & Flight engine, Arbitraggio Matrix, Smart Pairing Volo+Hotel, Stay Length Arbitrage, VPN Market Arbitrage).
Transizione verso Fase 2 (Alerting asincrono & Notifiche ribassi tariffari).

## Objective
Formalizzare ed eseguire il Matrix Engine deterministico per l'aggregazione di voli e alloggi al minor costo netto possibile (0% markup OTA), con checkout disintermediato e caching persistente. **(Raggiunto)**

## Next Actions
- [x] Validare il blueprint architetturale (ADR, C4 Context & Container, matrici di trade-off).
- [x] Progettare i contratti API Pydantic per SearchQuery e TravelDeal.
- [x] Implementare gli adapter di ingestion per voli e alloggi (Booking.com RapidAPI).
- [x] Matrix Window fino a 30 giorni e pairing cartesiano andata + alloggio + ritorno.
- [x] Arbitraggio durata soggiorno flessibile (min-max notti) e rilevamento saving automatico.
- [x] Day-of-week badges reattivi e filtro indipendente Max Prezzo Hotel (€).
- [x] Script batch di avvio autonomo Docker & shortcut Windows Desktop.
- [ ] Implementare worker asincrono per monitoraggio continuo e webhook alerts su drop di prezzo.

## Open Decisions (Resolved)
- **Selezione RapidAPI Booking.com Engine**: Unico provider copre sia il comparto Voli che Hotel sotto un'unica quota monitorata via Quota Shield in Redis.
- **Direct Carrier Checkout**: Generazione link con parametri compilati direttamente verso i vettori ufficiali (Ryanair, EasyJet, Wizz Air, Emirates, Google Flights) per bypassare il markup delle OTA.

## Blockers
Nessuno. Test suite 17/17 passed (100% coverage).

## Definition of Done
Tutti i contratti API, viste UI, test automatici e documentazione di contesto allineati e operativi. **(Soddisfatta)**

