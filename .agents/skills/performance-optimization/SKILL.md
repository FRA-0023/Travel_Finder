---
name: performance-optimization
description: >
  MUST USE THIS SKILL quando l'agente deve profilare codice lento, analizzare colli di bottiglia computazionali, ottimizzare query SQL (pattern N+1, indici, EXPLAIN ANALYZE), ridurre tempi di risposta API o migliorare metriche web (LCP, INP, CLS). Attiva per: "ottimizza performance", "profiling", "query lenta", "collo di bottiglia", "cprofile", "n+1 query", "core web vitals", "latenza api". NON attivare prima di avere evidenze empiriche o metriche di lentezza (evita ottimizzazione prematura), né per la rimozione di complessità o astrazioni superflue nel codice funzionante (usa ponytail-heuristic).
---

# Performance Optimization

Metodologia per l'ottimizzazione delle prestazioni basata su evidenze empiriche e misurazione del collo di bottiglia reale. Interventi privi di profilazione preventiva generano complessità accidentale senza benefici tangibili.

## Flusso Operativo in 5 Fasi

```
1. MISURA    → Stabilisci la baseline con dati reali e replicabili
2. IDENTIFICA → Isola il collo di bottiglia effettivo tramite profiling
3. RISOLVI   → Implementa la correzione specifica per il vincolo isolato
4. VERIFICA  → Rimisura nelle identiche condizioni (tieni o reverti)
5. DIFENDI   → Configura soglie di budget prestazionale per prevenire regressioni
```

### 1. Misurazione della Baseline

Strumenti di misurazione consigliati:
* **Backend (Python)**: `cProfile` o modulo `time` per isolare il consumo CPU delle funzioni critiche; query log con timing per il database.
  ```python
  import cProfile
  import pstats

  with cProfile.Profile() as pr:
      execute_heavy_computation()

  stats = pstats.Stats(pr).sort_stats("cumulative")
  stats.print_stats(15)
  ```
* **Database**: `EXPLAIN (ANALYZE, BUFFERS)` per quantificare tempi di scansione, nodi di ordinamento e I/O su disco.
* **Frontend e Web**: Core Web Vitals tramite Lighthouse o API `web-vitals` a runtime.

### 2. Soglie di Riferimento Core Web Vitals

| Metrica | Ottimale | Necessita Miglioramento | Critico |
|---|---|---|---|
| **LCP** (Largest Contentful Paint) | ≤ 2.5s | ≤ 4.0s | > 4.0s |
| **INP** (Interaction to Next Paint) | ≤ 200ms | ≤ 500ms | > 500ms |
| **CLS** (Cumulative Layout Shift) | ≤ 0.1 | ≤ 0.25 | > 0.25 |

### 3. Risoluzione dei Colli di Bottiglia Tipici

Consulta le implementazioni dettagliate nel file collegato: [references/optimization-patterns.md](references/optimization-patterns.md).
* **Query N+1**: sostituisci i cicli di interrogazione con query aggregate o join eager.
* **Mancanza o inefficacia degli indici**: allinea la struttura dell'indice alla composizione dei filtri e degli ordinamenti della query.
* **Esaurimento del connection pool**: dimensiona il pool in relazione al limite fisico del database e interponi proxy multiplexer.
* **Caching strategico**: memorizza in cache solo dati onerosi a bassa frequenza di mutazione, definendo chiavi contestuali esaustive.
* **Rendering e risorse frontend**: comprimi asset grafici in formati moderni (WebP/AVIF), specifica dimensioni e frammenta i bundle JS voluminosi.

### 4. Verifica Deterministica (Regola del Revert Immediato)

Rimisura l'indicatore applicando il medesimo protocollo della baseline:

| Esito Rispetto alla Baseline | Decisione Operativa |
|---|---|
| Miglioramento superiore alla varianza dei test, suite verde | **Mantieni.** Registra i numeri prima e dopo nel commit. |
| Variazione entro il rumore statistico (nessun delta significativo) | **Reverti.** Il codice neutro introduce solo costo di manutenzione. |
| Prestazioni degradate | **Reverti immediatamente.** |
| Metrica migliorata, ma test funzionali falliti | **Reverti.** La correttezza logica prevale sempre sul tempo di calcolo. |

### 5. Difesa dalle Regressioni (Performance Budgets)
Definisci soglie rigide nel processo di verifica:
* Latenza endpoint API: p95 < 200ms su carichi nominali.
* Dimensione bundle JS iniziale: < 200KB gzipped.
* Dimensione singola immagine sopra la piega: < 200KB.

## Checklist di Verifica

Prima di consolidare una modifica alle prestazioni:
- [ ] Esistono misurazioni documentate prima e dopo l'intervento con numeri specifici.
- [ ] Il test di verifica è stato eseguito nelle identiche condizioni di carico e ambiente.
- [ ] Il guadagno riscontrato supera la normale varianza statistica del test.
- [ ] Eventuali tentativi privi di impatto misurabile sono stati revertiti.
- [ ] Il collo di bottiglia effettivo è stato circoscritto prima di modificare il codice.
- [ ] Tutti i test di regressione funzionale passano con successo.
