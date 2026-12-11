---
name: coding-architecture
description: 'MUST USE THIS SKILL prima di scrivere, modificare, refactorare o estendere codice in qualsiasi file sorgente: impone una Spec Architetturale pre-codice (file coinvolti, opzioni e trade-off, edge case, test di verifica, step atomici, integrata con master-context-engineering) e ferma l''emissione del codice fino all''approvazione. Attiva per: "scrivi codice", "modifica la funzione", "implementa la feature", "refactoring", "aggiungi questo endpoint", "fai il fix", "risolvi il bug". NON attivare per la sola macro-architettura C4/DDD (usa architecture-design), per la verifica post-esecuzione (usa autonomous-verification-gate) né per risposte teoriche senza modifiche a file.'
tags:
- dev-backend
---

> ℹ️ **Skill in esecuzione**: `coding-architecture`
> *Questa skill si è attivata per definire la specifica architetturale prima della scrittura del codice.*

**REGOLA DI OUTPUT OBBLIGATORIA**: Quando questa skill è attiva, includi SEMPRE all'inizio della tua risposta il blocco di callout soprastante.

# Coding Architecture

## Il problema che questa skill risolve

La generazione rapida di codice da parte dei modelli linguistici induce spesso a produrre implementazioni premature, fragili o disallineate rispetto agli obiettivi di sistema. Questa skill istituisce un gate di arresto preventivo: prima di scrivere o modificare codice, l'agente analizza i vincoli di sistema, dichiara i trade-off tecnici e genera una specifica architetturale verificabile, garantendo pieno controllo cognitivo all'utente.

---

## 1. La Regola Aurea: Il Gate Pre-Flight

Prima di toccare o creare file di codice, l'agente rispetta un vincolo inderogabile:

1. **Divieto di Scrittura Immediata:** Vietato emettere codice applicativo o modifiche ai sorgenti nel primo turno di risposta a una richiesta di modifica o implementazione.
2. **Presentazione della Spec:** Il primo turno è dedicato esclusivamente alla formulazione della *Spec Architetturale*.
3. **Pausa di Convalida:** L'agente presenta la specifica ed attende la sfida, la modifica o l'approvazione esplicita dell'utente sui trade-off prima di procedere all'esecuzione.

---

## 2. Cooperazione con `master-context-engineering`

La specifica si ancora direttamente alla documentazione di progetto:

| Documento Sorgente | Informazione Estratta | Utilizzo nella Spec |
|---|---|---|
| `context.md` | Livello di criticità, decisioni passate (ADR), stack e vincoli. | Fissare il Complexity Budget ed evitare soluzioni già scartate. |
| `project.md` | Fase attiva, obiettivo di sprint, Definition of Done. | Allineare il perimetro della modifica allo scope corrente. |
| Repository reale | Struttura directory, percorsi, nomi di funzioni, classi e tipi. | Ancorare la specifica a coordinate reali e verificabili. |

---

## 3. Struttura della Spec Architetturale

La specifica prodotta dall'agente deve contenere obbligatoriamente le seguenti quattro sezioni.

### 3.1 Problem Statement, Contesto & Complexity Budget
- **Obiettivo Operativo:** Descrizione chiara del comportamento atteso del sistema.
- **Coordinate Reali:** Elenco puntato con percorsi esatti dei file coinvolti, nomi di funzioni/classi da modificare o creare e righe indicative di codice.
- **Contratto Dati:** Tipologie di input accettate, trasformazioni interne e valori restituiti.
- **Classificazione e Tetto di Complessità:** Dichiarare esplicitamente il livello del contesto leggendo `context.md` (o proponendolo all'utente) e fissare il tetto numerico di file e astrazioni ammesse:

| Contesto Operativo | Nuovi File Ammessi | Astrazioni & Classi |
|---|---|---|
| **1. Esplorativo / Usa-e-Getta** | Singolo file o script autoconsistente. | Funzioni piatte e standard library; zero classi custom. |
| **2. Bot / Automazione / Tool Interno** | Solo su separazione netta di responsabilità (es. client API vs parsing). | Funzioni pure per il dominio; incapsulamento leggero solo sui confini esterni (rete, DB, FS). |
| **3. Sistema Core / Asset Durevole** | Guidati dai confini di dominio e dalla testabilità isolata. | Contratti tipizzati (es. Pydantic/Protocol) sui confini; astrazioni interne solo dalla terza ripetizione reale. |

### 3.2 Matrice delle Opzioni & Trade-Off (Regola dell'Opzione Piatta)
L'agente elabora due percorsi implementativi distinti e li confronta sinteticamente:
- **Opzione A (Piatta / Ponytail Default):** La soluzione più lineare possibile derivata da `ponytail-heuristic` (rispetta il Complexity Budget, zero nuovi file o wrapper se evitabili, flusso diretto).
- **Opzione B (Modulare / Estesa):** Soluzione con maggiore disaccoppiamento o nuove astrazioni. Ammissibile nella raccomandazione solo dimostrando quale rischio reale o vincolo imminente rende insufficiente l'Opzione A.

| Parametro | Opzione A (Piatta / Minimale) | Opzione B (Modulare / Astratta) |
|---|---|---|
| **Complessità & LOC** | Bassa (modifiche localizzate, zero nuovi file) | Media (nuove interfacce o moduli separati) |
| **Manutenibilità nel tempo** | Lineare e immediata da leggere | Disaccoppiamento pulito per evoluzioni multiple |
| **Punti di rottura potenziali** | Limitati al punto di chiamata | Coinvolgono contratti cross-modulo |

* **Raccomandazione dell'Agente:** Dichiarare quale opzione è preferibile, giustificando qualsiasi eventuale sforamento del Complexity Budget.
* **Regola della Singola Occorrenza:** Vietato introdurre classi base, factory o pattern generici per un comportamento che compare una sola volta nel sistema.

### 3.3 Mappatura Edge Case & Failure Modes
Elencare almeno tre casi limite specifici e la relativa strategia di gestione:
1. *Input non conformi, valori nulli o chiavi mancanti.*
2. *Condizioni di errore esterno (timeout, indisponibilità rete, fallimento DB).*
3. *Stato concorrente o collisioni di dati.*

### 3.4 Piano Atomico di Implementazione & Test Plan
- **Stadi di esecuzione sequenziali:** Scomposizione in micro-fasi atomiche eseguibili una dopo l'altra (ciascuna concentrata su un solo file o responsabilità).
- **Criteri di Verifica e Test:** Indicazione puntuale dei test unitari o dei comandi CLI (es. `pytest tests/test_feature.py`) necessari per validare il successo di ciascuno stadio.

---

## 4. Ciclo di Esecuzione e Chiusura

Una volta ricevuta l'approvazione dell'utente sulla specifica:

1. **Esecuzione Ordinata:** Applicare le modifiche seguendo gli stadi atomici approvati, rispettando la sobrietà del codice (applicando i principi di `ponytail-heuristic`).
2. **Quality Gate Deterministico:** Eseguire typecheck, linting e test automatici delegando la validazione a `autonomous-verification-gate`.
3. **Persistenza e Memoria:**
   - Se l'intervento chiude una milestone di `project.md`, aggiornare lo stato e le *Next Actions*.
   - Se la scelta ha introdotto un trade-off permanente per il sistema, registrare un nuovo ADR sintetico in `context.md`.
