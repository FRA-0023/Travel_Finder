---
name: observability-and-instrumentation
description: >
  MUST USE THIS SKILL quando l'agente aggiunge o revisiona logging, metriche, tracing, telemetria o health check in servizi backend, endpoint API o background worker. Attiva per keyword: "logging strutturato", "observability", "opentelemetry", "tracing", "metriche", "log json", "correlation id", "red metrics", "health check". NON attivare per il debug a caldo di bug runtime immediati (usa debugging-and-error-recovery), né per il profiling e l'ottimizzazione di performance puntuali (usa performance-optimization).
---

# Observability and Instrumentation

Standard operativi per rendere il comportamento del software in produzione trasparente, misurabile e diagnosticabile tramite telemetria strutturata.

## I Tre Segnali di Telemetria

| Segnale | Risponde a | Profilo di Costo | Esempio Tipico |
|---|---|---|---|
| **Log Strutturato** | Perché è avvenuto un evento specifico? | Per-evento (proporzionale al traffico) | Fallimento pagamento con codice fornitore |
| **Metrica** | Con quale frequenza o velocità in aggregato? | Fisso per time-series (economico) | Latenza p99 degli endpoint |
| **Traccia** | Dove è stato impiegato il tempo tra i servizi? | Per-richiesta (campionamento) | Waterfall di una richiesta attraverso microservizi |

Regola cardinale: le metriche segnalano che esiste un'anomalia, le tracce localizzano dove si manifesta, i log strutturati spiegano perché si è verificata.

## Linee Guida Operative

### 1. Definizione Preventiva delle Domande di Monitoraggio
Prima di inserire telemetria, identifica le domande a cui chi gestisce il servizio deve poter rispondere:
* Quale frazione di richieste ha successo al primo tentativo rispetto ai retry?
* Qual è la causa esatta in caso di fallimento definitivo?
* I servizi a monte o a valle mostrano degradazione delle prestazioni?

### 2. Logging Strutturato in JSON
I log devono emettere oggetti JSON con nomi di evento stabili e campi chiave, evitando la prosa libera:

```python
# Esempio Python con structlog o logging standard
import structlog

logger = structlog.get_logger()

# Registrazione di un evento strutturato
logger.warning(
    "payment_processing_failed",
    payment_id="pay_982341",
    provider="stripe",
    error_code="card_declined",
    attempt_number=2,
    request_id="req_c910fa"
)
```

Regole vincolanti sui log:
* **Correlation ID obbligatorio**: genera o propaga un identificatore univoco (`x-request-id`) all'ingresso del sistema e includilo in ogni riga di log e chiamata downstream.
* **Tracciamento dell'entry-point**: indica esplicitamente la sorgente dell'esecuzione (`http_api`, `scheduler_cron`, `worker_queue`, `cli_command`).
* **Protezione assoluta da data leak**: è vietato registrare token, password, chiavi API, numeri di carte o dati personali (PII). Utilizza allowlist di campi esplicite.

### 3. Metriche di Sistema: Pattern RED e USE
* Per i servizi HTTP e API applica il pattern **RED**:
  * **Rate**: volume di richieste per secondo.
  * **Errors**: tasso di fallimenti (errori 5xx o eccezioni non gestite).
  * **Duration**: istogrammi di latenza per quantili (p50, p95, p99). Gli indicatori medi sono banditi perché nascondono le code lente.
* Per le risorse infrastrutturali (pool di database, code, memoria) applica il pattern **USE**:
  * **Utilization**: percentuale di tempo in cui la risorsa è occupata.
  * **Saturation**: volume di richieste in attesa o accodate.
  * **Errors**: conteggio degli errori fisici o timeout.

**Presidio anti-esplosione di cardinalità**:
I label delle metriche devono appartenere a insiemi finiti e discreti (es. `method="POST"`, `status_class="5xx"`, `route="/api/tasks/{id}"`). È vietato utilizzare ID utente, parametri URL grezzi, indirizzi email o messaggi di errore come label.

### 4. Distributed Tracing con OpenTelemetry
* Strumenta i confini delle transazioni critiche creando span attorno a operazioni I/O (chiamate al database, client HTTP esterni, elaborazioni batch).
* Propaga il contesto di traccia tramite header standard W3C (`traceparent`) attraverso code e chiamate di rete.
* Configura campionamenti probabilistici in ingresso (head-based) e preserva il 100% delle tracce associate a errori HTTP 5xx.

### 5. Allarmi Guidati dai Sintomi (Symptom-Based Alerting)
Allerta sulle conseguenze subite dagli utenti, non sulle cause speculative:
* **Sintomo reale (da allertare)**: tasso di errore su `/checkout` superiore al 2% per 3 minuti consecutivi; latenza p99 superiore a 1.5 secondi.
* **Causa interna (da dashboard)**: CPU all'80%; riavvio isolato di un worker.

Ogni allarme configurato deve:
1. Essere azionabile: se non richiede un intervento immediato, deve essere declassato a ticket.
2. Contenere il link diretto al runbook operativo con query diagnostiche e scalation path.
3. Prevedere solo due livelli di severità: Page (interruzione del servizio per utenti) e Ticket (degradazione gestibile in orario lavorativo).

## Checklist di Verifica

Prima di dichiarare completata l'osservabilità di un componente:
- [ ] Ogni evento di log è un oggetto JSON con nome evento stabile e correlation ID.
- [ ] Nessun dato sensibile, credenziale o PII compare nei log di telemetria.
- [ ] Gli endpoint critici espongono metriche RED con istogrammi di latenza (p95/p99).
- [ ] I label delle metriche hanno cardinalità controllata (zero ID utente o testi dinamici).
- [ ] Il contesto di traccia OpenTelemetry attraversa tutte le chiamate asincrone e di rete.
- [ ] Gli allarmi monitorano sintomi per gli utenti e includono il collegamento a un runbook.
