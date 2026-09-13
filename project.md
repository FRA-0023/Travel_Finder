# Project Status

## Current Phase
**Fase 1 completata.** Architettura validata (Bounded Context, Ingestion Layer, Monolite Modulare FastAPI).
Transizione verso Fase 2 (Integrazione Proxy/Residential IP & Deploy CI/CD).

## Objective
Formalizzare il System Design e i diagrammi C4 per l'ingestion e comparazione prezzi di voli e alloggi (Skyscanner, Google Flights, Booking.com), definendo stack, confini di dominio e strategie anti-bot prima della scrittura del codice. **(Raggiunto)**

## Next Actions
- [x] Validare il blueprint architetturale (ADR, C4 Context & Container, matrici di trade-off).
- [x] Progettare i contratti API Pydantic per SearchQuery e TravelDeal.
- [x] Implementare gli adapter di ingestion per voli (Skyscanner/Google Flights) e alloggi (Booking.com).

## Open Decisions (Resolved)
- **Selezione Skyscanner API**: Optato per *RapidAPI* nell'MVP per azzerare l'overhead ingegneristico di reverse-engineering sulle API private (rischio blocco altissimo), barattando un costo unitario marginale con 99.9% uptime per il go-to-market.
- **Strategia di proxying Booking**: Aggirata via *LiteAPI/RapidAPI*. L'approccio headless diretto richiede un volume di proxy residenziali sproporzionato rispetto alla marginalità dell'MVP iniziale.

## Blockers
Nessuno. L'infrastruttura di deduplicazione e caching (15m) regge i contratti asincroni di `curl_cffi`.

## Definition of Done
Documento di Architecture Design completato, allineato alle specifiche dell'utente (focus scraping/API Skyscanner e Booking al prezzo minimo) e approvato per procedere all'implementazione modulare. **(Soddisfatta)**
