---
name: api-and-interface-design
description: >
  MUST USE THIS SKILL quando l'agente progetta o modifica contratti API (REST, FastAPI, OpenAPI), definisce confini tra moduli o servizi, implementa paginazione, idempotenza, gestione errori strutturata, o applica la Legge di Hyrum per garantire retrocompatibilità. Attiva per keyword: "api design", "interfaccia rest", "contratto api", "fastapi schema", "retrocompatibilità", "hyrum", "idempotenza", "pydantic model", "pydantic contract", "openapi". NON attivare per la semplice implementazione interna di funzioni o algoritmi privi di esposizione pubblica (usa python-standards), né per la configurazione dell'infrastruttura di rete o container (usa docker-compose-patterns).
---

# API and Interface Design

Linee guida per la progettazione di contratti API stabili, prevedibili e manutenibili. Una buona interfaccia rende naturale l'uso corretto e impedisce l'uso scorretto a livello di compilazione o validazione a runtime.

## Principi Fondamentali

### Legge di Hyrum
Con un numero sufficiente di consumatori di un'API, tutti i comportamenti osservabili del sistema (inclusi codici di errore, ordine dei campi, timing o header accessori) diventeranno una dipendenza contrattuale di fatto per qualcuno.
* Esponi solo i campi strettamente necessari: ogni attributo pubblico costituisce un impegno permanente.
* Evita perdite di dettagli implementativi (come stack trace, ID sequenziali interni del database o strutture di storage).
* Progetta la deprecazione fin dal primo rilascio: prevedi cicli di dismissione espliciti.

### Regola della Versione Singola (One-Version Rule)
Evita la coesistenza prolungata di molteplici versioni concorrenti della medesima API. Le biforcazioni moltiplicano il debito tecnico e causano dipendenze a diamante. Progetta interfacce estendibili per addizione di campi opzionali.

## Linee Guida di Architettura

### 1. Contract-First (Definizione dello Schema Prima dell'Implementazione)
Definisci i contratti di ingresso e uscita prima della logica di business:

```python
# FastAPI / Pydantic v2
from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from datetime import datetime
from uuid import UUID

class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    model_config = ConfigDict(extra="forbid")

class TaskResponse(BaseModel):
    id: UUID
    title: str
    description: Optional[str]
    priority: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
```

```typescript
// TypeScript equivalent
export interface TaskCreateRequest {
  title: string;
  description?: string;
  priority?: 'low' | 'medium' | 'high';
}

export interface TaskResponse {
  id: string;
  title: string;
  description: string | null;
  createdAt: string;
}
```

### 2. Gestione degli Errori Deterministica
Adotta un unico formato di risposta per gli errori nell'intera applicazione:

```json
{
  "error": {
    "code": "VALIDATION_FAILED",
    "message": "Dati di input non validi per la creazione del task.",
    "details": [
      { "field": "title", "issue": "Il campo non può essere vuoto." }
    ]
  }
}
```

Mappatura dei codici di stato HTTP:
* `400`: Richiesta malformata dal client.
* `401`: Autenticazione assente o non valida.
* `403`: Utente autenticato privo dei permessi necessari.
* `404`: Risorsa non identificata.
* `409`: Conflitto di stato o violazione di vincolo (es. duplicato o versione obsoleta).
* `422`: Validazione semantica fallita (formato corretto, vincoli di dominio violati).
* `500`: Errore interno del server (senza fuga di dettagli tecnici al client).

### 3. Validazione Rigorosa ai Confini di Sistema
Valida l'input esclusivamente alle frontiere esterne (endpoint HTTP, webhook, messaggi da code asincrone, risposte di terze parti).
* I dati provenienti da API esterne sono non fidati: valida sempre schema e contenuto prima di elaborarli.
* Il codice interno di dominio non replica validazioni difensive ridondanti su modelli già tipizzati.

### 4. Idempotenza Operativa
Ogni endpoint con effetti collaterali (scritture, pagamenti, transazioni) deve supportare un header `Idempotency-Key`:
* **Chiave stabile derivata dall'intento**: la chiave proviene dal client (es. UUID o hash stabile dell'ordine), mai dall'orologio di sistema o da generatori per-attempt.
* **Lock atomico con vincolo di unicità**: inserisci la chiave nel database con stato `processing` sfruttando una primary key o vincolo UNIQUE. Se l'inserimento fallisce con unique constraint violation, recupera lo stato esistente senza rieseguire l'azione.
* **Verifica dell'impronta (Payload Hash Guard)**: calcola l'hash SHA-256 del corpo della richiesta. Se una chiave nota arriva con un body differente, rigetta con `422 Unprocessable Entity` o `409 Conflict`.
* **Finestra di ritenzione**: conserva le chiavi per una finestra temporale superiore alla catena massima di retry e Dead Letter Queue (almeno 72 ore).

### 5. Paginazione e Naming REST
* Endpoint al plurale con sostantivi: `GET /api/tasks`, `POST /api/tasks`, `GET /api/tasks/{id}`.
* Paginazione obbligatoria per ogni collezione: `limit` (massimo vincolato) e `cursor` (o `page`/`page_size`).
* Struttura di risposta paginata uniforme:
  ```json
  {
    "items": [...],
    "pagination": {
      "limit": 50,
      "next_cursor": "eyJpZCI6IDEwMH0=",
      "has_more": true
    }
  }
  ```
* Aggiornamenti parziali tramite `PATCH` (modifica solo i campi passati, preservando gli altri).

## Checklist di Verifica

Prima di completare il design o la modifica di un'API:
- [ ] Gli schemi di input e output sono tipizzati esplicitamente (Pydantic / TypeScript).
- [ ] Il formato di errore è unificato e maschera stack trace o credenziali interne.
- [ ] La validazione scatta ai confini e tratta i payload esterni come non fidati.
- [ ] Ogni collezione pubblica include paginazione con tetto massimo su `limit`.
- [ ] Le modifiche a contratti esistenti sono additive e retrocompatibili.
- [ ] Le operazioni di scrittura critiche supportano l'idempotenza con vincolo atomico di unicità.
