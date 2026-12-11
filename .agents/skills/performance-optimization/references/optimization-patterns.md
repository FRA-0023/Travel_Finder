# Optimization Patterns

Schemi operativi per la risoluzione dei colli di bottiglia identificati nella fase di misurazione. Questo documento funge da riferimento tecnico implementativo.

## Query N+1 (Backend)

```python
# FastAPI / SQLAlchemy
# APPROCCIO ERRATO: N+1 query (una query per ogni riga relazionata)
tasks = db.query(Task).all()
for task in tasks:
    owner = db.query(User).filter(User.id == task.owner_id).first()

# APPROCCIO CORRETTO: Eager loading con JOIN (singola query)
from sqlalchemy.orm import joinedload
tasks = db.query(Task).options(joinedload(Task.owner)).all()
```

```typescript
// TypeScript / ORM
// APPROCCIO ERRATO: N+1
const tasks = await db.tasks.findMany();
for (const task of tasks) {
  task.owner = await db.users.findUnique({ where: { id: task.ownerId } });
}

// APPROCCIO CORRETTO: Inclusione della relazione
const tasks = await db.tasks.findMany({
  include: { owner: true },
});
```

## Estrazioni Dati Senza Limiti (Unbounded Fetching)

```python
# Limiti obbligatori e ordinamento stabile
tasks = (
    db.query(Task)
    .order_by(Task.created_at.desc())
    .offset((page - 1) * limit)
    .limit(limit)
    .all()
)
```

## Query Che Ignorano gli Indici

L'aggiunta a tentativi di indici è vietata: la misura oggettiva è il piano di esecuzione.

```sql
EXPLAIN ANALYZE
SELECT id, title FROM tasks
WHERE owner_id = 42 ORDER BY created_at DESC LIMIT 20;
```

Indicatori chiave dell'output:
* `Seq Scan` su tabelle estese: indica assenza di un indice utilizzabile per il predicato.
* Stima `rows=` difforme di ordini di grandezza dal valore reale: indica statistiche obsolete del planner (eseguire `ANALYZE`).
* Nodo `Sort` sopra la scansione: l'indice copre il filtro ma non l'ordinamento.

Indicizza in base alla struttura della query. Negli indici compositi inserisci prima le colonne di uguaglianza, poi quelle di intervallo o ordinamento:

```sql
CREATE INDEX idx_tasks_owner_created ON tasks (owner_id, created_at DESC);
```

Casi in cui un indice B-tree standard non produce benefici:
* Bassa selettività (valore dominante presente nel 95% delle righe): il planner esegue comunque una scansione sequenziale. In tal caso conviene un indice parziale sul valore raro.
* Ricerca con carattere jolly iniziale (`LIKE '%test'`): richiede indici trigram o ricerca full-text.
* Funzioni applicate sulla colonna (`WHERE lower(email) = ?`): richiede un indice sull'espressione calcolata.
* Tabelle ad alta frequenza di scrittura: ogni indice aggiuntivo costituisce un overhead su ogni `INSERT` e `UPDATE`.

## Esaurimento del Connection Pool

Sintomo tipico: rallentamento contemporaneo di tutti gli endpoint, tempo trascorso in attesa di connessione libera piuttosto che in esecuzione.

```python
# Configurazione pool PostgreSQL / SQLAlchemy
engine = create_engine(
    DATABASE_URL,
    pool_size=10,
    max_overflow=5,
    pool_timeout=5.0,  # Fail-fast invece di code indefinite
    pool_recycle=1800
)
```

Dimensionare il pool per processo affinché il prodotto `istanze × max_connections` non superi la soglia massima supportata dal database. In ambienti serverless o con autoscaling dinamico, interponi un connection multiplexer (PgBouncer o AWS RDS Proxy).

## Strategia di Caching Backend

Memorizza in cache solo elaborazioni onerose lette con frequenza nettamente superiore alle scritture:

```python
# Cache con gestione chiave rigorosa
import hashlib

def make_cache_key(tenant_id: str, query_hash: str, user_role: str) -> str:
    # Ogni input che determina la varianza della risposta appartiene alla chiave
    return f"cache:{tenant_id}:{user_role}:{query_hash}"
```

Regole sul caching:
* Includi sempre nella chiave tutte le variabili discriminanti (ruolo, permessi, lingua, tenant).
* Protezione da cache stampede: adotta strategie `stale-while-revalidate` o coalescenza dei thread concorrenti per evitare sovraccarico del database alla scadenza della chiave.
* È vietato memorizzare in cache dati soggetti a requisiti di consistenza transazionale immediata (saldi, verifiche di inventario, revocabilità permessi).

## Ottimizzazione Frontend e Core Web Vitals

* **Immagini**: dichiara sempre `width` e `height` per eliminare il layout shift (CLS). Riserva `fetchpriority="high"` e formati AVIF/WebP all'immagine LCP sopra la piega. Applica `loading="lazy"` e `decoding="async"` agli elementi sottostanti.
* **Componenti UI**: evita la creazione di oggetti o funzioni anonime all'interno dei render ciclici. Conserva riferimenti stabili e applica memorizzazione analitica solo su elaborazioni dimostrate lente dai trace del profiler.
* **Bundle size**: implementa route-level code splitting e caricamento asincrono per componenti voluminosi a basso utilizzo.
