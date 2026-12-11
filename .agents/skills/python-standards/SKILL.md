---
tags: [dev-backend]
name: python-standards
description: >
  MUST USE THIS SKILL ogni volta che l'agente scrive, modifica, rivede o progetta codice Python di progetto. Impone type hinting rigoroso (Protocols, Generics), Ruff per lint e formatting, uv per le dipendenze, Pydantic v2 e Polars al posto di Pandas.
  Attiva per: "scrivi uno script python", "refactor python", "review codice python", "type hints", "ruff", "uv", "pydantic".
  NON attivare per linguaggi diversi da Python o per semplici script usa e getta senza requisiti di produzione.
---

> ℹ️ **Skill in esecuzione**: `python-standards`
> *Questa skill si è attivata per guidare l'operazione corrente.*

**REGOLA DI OUTPUT OBBLIGATORIA**: Quando questa skill è attiva, includi SEMPRE all'inizio della tua risposta il blocco di callout soprastante.

# World-Class Python Standards

Questo documento codifica gli standard operativi di un Senior Python Engineer di livello mondiale. Python moderno (>= 3.10) non è uno scripting language dinamico: è un linguaggio ibrido che richiede rigore statico, architettura modulare e performance deterministiche.

## 0. Zero-Tolerance Baseline (Anti-Pattern)

- **Nessun `Any` non giustificato**: Se usi `Any`, stai spegnendo il type checker. Se il tipo è sconosciuto, usa `object` o parametrizzalo con `TypeVar`.
- **Nessun `Exception` muto**: Vietato usare `except Exception: pass`. Cattura eccezioni specifiche, fail fast e logga il contesto.
- **Divieto di Magic Numbers / Voodoo Constants**: I numeri magici o le stringhe hardcodate nel mezzo della logica sono banditi. Estraili in costanti in testa al modulo o in `Enum`, accompagnati dalla Legge di Ousterhout (commento sul *perché* di quel valore specifico).
- **Zero Rumore nei Commenti (Solo Architettura e Trade-off)**: Il codice Python deve auto-documentarsi tramite naming esplicito e type hinting. I commenti descrittivi (che spiegano *cosa* fa il codice) sono vietati perché diventano debito tecnico. I commenti devono documentare solo il *perché*, le decisioni di design, i trade-off architetturali e i casi limite (vedi `useful-comments`).
- **Nesting e Complessità (Guard Clauses)**: Evita l'annidamento profondo. Usa l'early return e le *guard clauses* all'inizio della funzione per gestire gli edge case. Meno rientranze hai, minore è il carico cognitivo.

## 1. Toolchain & Ecosystem (Modern Stack)

L'ecosistema Python si è evoluto. L'agente deve implementare il codice pensando a questa toolchain, ignorando le alternative legacy:

- **Linting & Formatting**: Assumi l'uso di **Ruff**. Sostituisce Black, Flake8 e isort in un unico tool Rust-based. Scrivi codice compatibile con i controlli rigidi (es. limitazione lunghezza righe, no import inutilizzati).
- **Dependency Management**: Assumi l'uso di **uv** (di astral-sh) o **Poetry**. Vietato consigliare l'uso di `pip install` puro e `requirements.txt` compilati a mano per la produzione.
- **Type Checking**: Scrivi codice che passi in **mypy** (strict mode) o **pyright**.

## 2. Type System Mastery (Python >= 3.10)

Usa il type hinting avanzato per documentare l'intento logico e abilitare l'analisi statica inoppugnabile:

- **Sintassi Moderna**: Usa `|` invece di `Union`, e i tipi built-in (`list[int]`, `dict[str, int]`) al posto del modulo `typing` (`List`, `Dict`).
- **Dependency Inversion con `Protocol`**: Invece di ereditare da interfacce vuote o `abc.ABC`, definisci interfacce basate su comportamenti usando `typing.Protocol` (Structural Subtyping / Duck Typing formale).
  ```python
  from typing import Protocol

  class DataReader(Protocol):
      def read(self, path: str) -> str: ...
  ```
- **Generics**: Usa `TypeVar` (o la nuova sintassi `type` in Python 3.12) per funzioni generiche che preservano le relazioni in/out.
- **NewType**: Usa `typing.NewType` per evitare errori logici tra tipi primitivi con semantiche diverse (es. `UserId = NewType("UserId", int)` e `OrderId = NewType("OrderId", int)`).

## 3. Data Structures, State & Validation

La gestione dello stato deve essere per default immutabile e rigorosamente validata:

- **Data Transfer Objects (DTO)**: Usa `@dataclass(frozen=True, slots=True)` per gli oggetti puramente informativi. `slots=True` previene l'allocazione del dizionario interno `__dict__`, riducendo drasticamente il footprint di memoria e velocizzando l'accesso.
- **Validazione al Confine (I/O)**: Usa **Pydantic v2** per validare e parsare TUTTI i dati in ingresso dal mondo esterno (API, DB, configurazioni). Non scrivere logica di validazione e cast di tipi a mano.
- **Composizione > Ereditarietà**: Non superare mai i 2 livelli di profondità di ereditarietà. Prediligi la composizione strutturale.

## 4. Performance & Data Handling

Se usi un ciclo `for` per elaborare 1 milione di righe in Python, stai fallendo il task architettonico.

- **Polars > Pandas**: Per trasformazioni analitiche, ETL e manipolazione di dataframe, preferisci **Polars**. È scritto in Rust, esegue in modalità lazy e sfrutta il multithreading. Usa Pandas solo se esiste una dipendenza legacy inamovibile.
- **Lazy Evaluation**: Usa costrutti generatori (`yield`) e moduli come `itertools` per scansionare grandi dataset o stream, invece di allocare tutto in memoria con istanziazioni di liste chilometriche.
- **List Comprehensions**: Usale al posto dei cicli classici per trasformazioni lineari (grazie all'ottimizzazione in C a livello bytecode), ma interrompi se la logica interna supera 2 livelli di nidificazione per non compromettere la leggibilità.

## 5. Architectural Patterns

- **Pattern Matching (Python 3.10+)**: Sfrutta costrutti `match`/`case` per il routing semantico del flusso e il destructuring complesso (es. parsing di risposte JSON eterogenee, o parsing di AST).
- **Dependency Injection (DI)**: Non istanziare dipendenze pesanti e stateful (database, client HTTP, connettori code) all'interno delle logiche di core business. Iniettale nel costruttore (`__init__`).
- **Context Managers deterministici**: Le risorse volatili e bloccanti si chiudono in modo deterministico. Usa SEMPRE `with` per file, connessioni socket e lock. Per procedure complesse usa `@contextlib.contextmanager`.

## Checklist di Allineamento (Audit Finale)

Prima di consegnare il codice all'utente, verifica in silenzio:
- [ ] Il codice è puramente basato su moduli moderni (>= 3.10)?
- [ ] Ogni funzione ha il `return type` esplicitato e non ci sono `Any` non giustificati?
- [ ] Hai bandito i *Magic Numbers* e commentato la logica delle costanti usate?
- [ ] Hai evitato i commenti descrittivi "di rumore", mantenendo solo quelli strategici e architetturali?
- [ ] Hai usato early returns / guard clauses invece di profondi blocchi `if/else`?
- [ ] Le classi contenitore usano `slots=True` per le performance?
- [ ] I cicli massivi sono stati evitati a favore di operazioni vettorializzate o Polars?
- [ ] Le dipendenze esterne (porte I/O) sono astratte tramite `Protocol`?
