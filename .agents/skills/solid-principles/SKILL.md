---
name: solid-principles
description: >
  MUST USE THIS SKILL ogni volta che l'agente progetta, rifattorizza, disaccoppia o organizza classi, funzioni e interfacce di moduli in un progetto software. Attiva per: "solid", "principi solid", "clean code", "object oriented", "oop", "design pattern", "refactor", "disaccoppia", "adapter pattern", "dependency injection", "single responsibility".
  Precedenza: la struttura di sistema ad alto livello appartiene ad architecture-design, la struttura a porte e adattatori a master-hexagonal-architecture, il codice Python a python-standards.
  NON attivare per script monolitici usa e getta di poche righe.
tags: [dev-backend]
---

> ℹ️ **Skill in esecuzione**: `solid-principles`
> *Questa skill si è attivata per guidare l'applicazione dei principi SOLID e il disaccoppiamento del codice.*

**REGOLA DI OUTPUT OBBLIGATORIA**: Quando questa skill è attiva, includi SEMPRE all'inizio della tua risposta il blocco di callout soprastante.

# SOLID Principles

Guida operativa per la progettazione modulare e il refactoring del codice. Per implementazioni complete e pattern prima/dopo in Python, consulta [`references/solid-code-examples.md`](references/solid-code-examples.md).

---

## S: Single Responsibility Principle (SRP)

Ogni classe, modulo o funzione possiede una sola ragione di cambiamento e assolve una sola responsabilità.

### Diagnostica della violazione:
- Nomi compositi con congiunzioni (es. `carica_e_processa_e_salva()`).
- Funzioni superiori a 20-25 righe che mescolano I/O, business logic e formattazione.
- Modifiche al database costringono a cambiare classi che gestiscono logica di dominio o interfaccia.

### Protocollo di intervento:
1. Isola la persistenza e l'I/O in repository o client dedicati.
2. Mantieni le funzioni di calcolo pure (input immutabili, nessun side-effect).
3. Consegna la formattazione e la presentazione a un modulo dedicato.

---

## O: Open/Closed Principle (OCP)

I moduli devono essere aperti all'estensione e chiusi alla modifica. L'aggiunta di una funzionalità non deve richiedere la modifica del codice esistente e testato.

### Diagnostica della violazione:
- Blocchi a cascata di `if/elif/else` o `match/case` su tipi o enumerazioni per decidere il comportamento.
- Ogni nuovo algoritmo o connettore costringe a modificare funzioni preesistenti.

### Protocollo di intervento:
1. Definisci un'interfaccia astratta o un Protocol (`typing.Protocol` in Python, interfaccia in TypeScript).
2. Implementa ogni variante o nuovo caso d'uso come classe autonoma separata.
3. Utilizza una factory o un registry per istanziare l'implementazione corretta a runtime.

---

## L: Liskov Substitution Principle (LSP)

Gli oggetti di una classe derivata devono poter sostituire gli oggetti della classe base senza alterare la correttezza del programma.

### Diagnostica della violazione:
- Classi derivate che sollevano `NotImplementedError` per metodi ereditati non supportati.
- Override che restituiscono tipi incompatibili (es. la base restituisce una lista, la derivata restituisce `None`).
- Precondizioni più stringenti o postcondizioni più deboli nella classe figlia.
- Controllo esplicito del tipo a runtime (`isinstance(obj, TipoFiglio)`).

### Protocollo di intervento:
1. Favorisci la composizione rispetto all'ereditarietà (Composition over Inheritance).
2. Se due classi condividono solo parte del comportamento, estrai un'interfaccia comune più stretta.
3. Rispetta rigorosamente la firma dei metodi: stessi argomenti, stessi tipi di ritorno o sottotipi compatibili.

---

## I: Interface Segregation Principle (ISP)

I client non devono dipendere da interfacce o metodi che non utilizzano. Preferisci interfacce piccole e specifiche a un'unica interfaccia monolitica.

### Diagnostica della violazione:
- Classi costrette a implementare metodi fittizi con `pass` o che sollevano eccezioni.
- Interfacce ("fat interfaces") con dozzine di metodi tra loro eterogenei (lettura, scrittura, cancellazione, auditing, rendering).

### Protocollo di intervento:
1. Segmenta le interfacce in ruoli atomici (`Reader`, `Writer`, `Auditor`).
2. Componi interfacce multiple solo quando il client necessita espressamente di tutte le capacità.

---

## D: Dependency Inversion Principle (DIP)

I moduli di alto livello non devono dipendere dai moduli di basso livello. Entrambi devono dipendere da astrazioni. Le astrazioni non devono dipendere dai dettagli; i dettagli devono dipendere dalle astrazioni.

### Diagnostica della violazione:
- Moduli di dominio o casi d'uso che istanziano direttamente client di database (`sqlite3.connect()`, `requests.Session()`, `boto3.client()`).
- Impossibilità di eseguire test unitari senza un database attivo o una connessione di rete reale.

### Protocollo di intervento:
1. Il modulo di business definisce l'interfaccia o porta di cui ha bisogno.
2. I moduli di infrastruttura (adattatori) implementano l'interfaccia.
3. Inietta le dipendenze concrete nel costruttore (`__init__`) dell'oggetto al momento dell'avvio.

---

## Mappa dei Riferimenti

| Approfondimento | File di Riferimento |
|---|---|
| Esempi completi Python (Violazione vs Rispetto per S, O, L, I, D) | [`references/solid-code-examples.md`](references/solid-code-examples.md) |

---

## Checklist di Conformità SOLID

Prima di dichiarare completato il codice o il refactoring:

- [ ] **S**: Ogni funzione e classe ha una singola responsabilità delimitata?
- [ ] **O**: Per aggiungere una nuova variante di calcolo o integrazione basta scrivere una nuova classe senza modificare quelle esistenti?
- [ ] **L**: Nessuna classe derivata solleva `NotImplementedError` su metodi della base o altera il tipo di ritorno atteso?
- [ ] **I**: Nessuna classe implementa metodi vuoti (`pass`) per soddisfare un'interfaccia troppo ampia?
- [ ] **D**: I moduli di business ricevono le dipendenze esterne (database, API, storage) tramite iniezione nel costruttore?
