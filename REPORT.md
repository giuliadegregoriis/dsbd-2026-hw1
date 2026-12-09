# Relazione Tecnica — Sistema di Paper Trading a Microservizi (DSBD 2026)

## 1. Architettura e scelte progettuali

### Scomposizione in servizi e persistenza isolata
Il sistema è scomposto in **quattro microservizi autonomi** (Python 3.11, FastAPI, Uvicorn), orchestrati tramite Docker Compose, ciascuno abbinato a un'istanza dedicata di **PostgreSQL 17** (*Database-per-Service*):

* **`users` (porta `8001` $\rightarrow$ `db-users`):** gestisce la registrazione e l'anagrafica degli utenti tramite indirizzo email.
* **`market-data` (porta `8002` $\rightarrow$ `db-market-data`):** gestisce le watchlist utente, la raccolta e persistenza delle serie storiche giornaliere OHLCV da Twelve Data, il calcolo delle medie mobili e la fornitura dell'ultimo prezzo disponibile.
* **`portfolio` (porta `8003` HTTP, `50051` gRPC $\rightarrow$ `db-portfolio`):** custodisce il saldo liquido (`cash`) e le posizioni azionarie (`positions`) di ciascun utente, applicando le variazioni generate dagli ordini.
* **`orders` (porta `8004` $\rightarrow$ `db-orders`):** espone l'API di creazione e consultazione degli ordini (`BUY`/`SELL`) e orchestra l'intero flusso di validazione, prezzatura e regolamento.

**Alternative considerate e motivazioni:**
* *Database unico condiviso vs. Database-per-Service:* un database unico avrebbe semplificato le query trasversali, ma avrebbe introdotto accoppiamento stretto sullo schema SQL. L'isolamento dei quattro database consente a ciascun servizio di evolvere il proprio modello (es. estensione della tabella `daily_prices` con i campi OHLCV in `market-data`) e confina i guasti al singolo dominio.
* *Comunicazione interna REST vs. gRPC vs. Broker asincrono:* per le API esterne e le interrogazioni interne di sola lettura (`market-data` $\rightarrow$ `users`, `orders` $\rightarrow$ `users`, `orders` $\rightarrow$ `market-data`) è stato scelto **HTTP/REST (JSON)** tramite `httpx`, privilegiando semplicità di ispezione e interoperabilità. Sul percorso critico di scrittura tra **`orders` e `portfolio`** è stato invece adottato **gRPC con Protocol Buffers** (`PortfolioService.ApplyOrder`, avviato nel `lifespan` asincrono di `portfolio`), che offre un contratto fortemente tipizzato e serializzazione binaria compatta. È stato scartato un broker asincrono (es. Kafka/RabbitMQ) perché `POST /orders` deve restituire immediatamente al client l'esito sincrono dell'esecuzione (`EXECUTED` o `REJECTED`) e il prezzo applicato.
* *Gestione del connection pool DB:* prima di ogni chiamata di rete bloccante verso altri servizi (`create_order` in `orders`, `create_portfolio` e `get_portfolio` in `portfolio`), la sessione SQLAlchemy viene chiusa esplicitamente (`session.close()`) per non trattenere connessioni PostgreSQL aperte durante l'attesa di I/O remoto.
* *Osservabilità:* ogni servizio produce log strutturati su standard output e la correlazione sul flusso ordini è garantita dalla propagazione di `Idempotency-Key` / `order_id` tra `orders` e `portfolio`; la propagazione trasversale di un header `X-Request-ID` su tutte le chiamate HTTP/gRPC non è stata implementata per contenere la complessità del middleware e resta una naturale estensione futura.

---

## 2. Chiamate remote e idempotenza

### Chiamate principali, timeout, retry e semantica dei fallimenti
Le comunicazioni sincrone inter-servizio e verso l'API esterna sono incapsulate in client dedicati (`users.py`, `marketdata.py`, `portfolio_client.py`, `twelvedata.py`) governati dai parametri configurabili `REMOTE_TIMEOUT` (`2.0s`), `REMOTE_ATTEMPTS` (`3`) e `PAUSE` (`0.5s`):

* **`market-data` $\rightarrow$ `users` (`GET /users/{email}`)** e **`orders` $\rightarrow$ `users` (`GET /users/{email}`):** verificano l'esistenza dell'utente.
* **`orders` $\rightarrow$ `market-data` (`GET /prices/{symbol}/latest`):** recupera l'ultima chiusura disponibile per prezzare l'ordine.
* **`orders` $\rightarrow$ `portfolio` (`ApplyOrder` via gRPC):** applica l'ordine a cassa e titoli.
* **`market-data` $\rightarrow$ Twelve Data (`GET /time_series`):** scarica le candele giornaliere (`interval=1day`).

**Politica di retry e mappatura degli errori:**
* **Retry con backoff lineare (`PAUSE * attempt`, ovvero `0.5s` e `1.0s`):** eseguito *esclusivamente* su guasti transitori, ossia errori di trasporto HTTP (`httpx.TransportError`), risposte HTTP `>= 500` e codici gRPC `UNAVAILABLE` o `DEADLINE_EXCEEDED`.
* **Fail-fast su errori deterministici:** le risposte `404` (utente o simbolo inesistente) e `429` (superamento quota Twelve Data) non attivano retry per non amplificare il carico.
* **Degradazione controllata:** esauriti i 3 tentativi su un servizio irraggiungibile o in errore `5xx`, il chiamante traduce l'eccezione in **`503 Service Unavailable`** (evitando `500 Internal Server Error` non gestiti), mentre errori `4xx` inattesi dai servizi interni vengono mappati su **`502 Bad Gateway`**. Un `429` proveniente da Twelve Data viene propagato come **`429 Too Many Requests`**. Quando Twelve Data segnala un simbolo inesistente (codice `400` o `404`), `market-data` restituisce **`404 Not Found`**: `orders` (`get_latest_price`) interpreta il `404` come assenza di quotazione (`None`) e registra l'ordine con stato `"REJECTED"` e motivazione `"no price available"`.

### Idempotenza
Per prevenire doppi addebiti o doppi accrediti in caso di retry di rete, l'idempotenza è garantita su **due livelli coordinati**:

1. **Livello REST (`orders` — header `Idempotency-Key`):** all'ingresso di `POST /orders`, `find_by_key` interroga la tabella `orders` sul campo `request_key` (protetto da vincolo `UNIQUE`). Se la chiave è già presente, l'ordine memorizzato viene restituito immediatamente senza invocare `users`, `market-data` o `portfolio`. Se due richieste identiche arrivano in parallelo, `save_order` intercetta l'`IntegrityError` sul vincolo univoco, esegue `session.rollback()` e restituisce il record già committato.
2. **Livello gRPC (`portfolio` — `order_id` su `applied_orders`):** `orders` trasmette a `portfolio` l'`Idempotency-Key` (oppure un `uuid.uuid4()` generato al volo se l'header non è stato inviato) nel campo `order_id` di `ApplyOrderRequest`. In `portfolio/app/service.py` (`apply_order_tx`), prima di acquisire i lock sui saldi, viene interrogata la tabella `applied_orders` (`order_id` con vincolo `UNIQUE`): se l'ordine risulta già processato, viene restituito l'esito salvato (`_commit_idempotent` gestisce analogamente eventuali `IntegrityError` concorrenti). Questa doppia barriera protegge anche dal caso in cui la chiamata gRPC vada in timeout dopo che `portfolio` ha già eseguito il commit su `db-portfolio`.

---

## 3. Richieste concorrenti

### Punti di conflitto individuati
1. **Ordini concorrenti sullo stesso portafoglio (`portfolio`):** due richieste `BUY` (o `SELL`) inviate simultaneamente dallo stesso utente che, valutate separatamente, risulterebbero valide ma insieme violerebbero gli invarianti di dominio (saldo `cash < 0` o vendita di una quantità superiore alle azioni detenute).
2. **Invii duplicati simultanei con la stessa `Idempotency-Key` / `order_id`:** due thread che eseguono la lettura iniziale (`find_by_key` o `select(AppliedOrder)`) prima che il primo abbia completato il `commit()`.
3. **Inserimenti concorrenti su risorse univoche:** creazione simultanea del portafoglio per la stessa `user_email`, aggiunta duplicata dello stesso `(user_email, symbol)` in watchlist o scrittura concorrente della stessa barra `(symbol, date)` in `daily_prices`.

### Meccanismi di risoluzione dei conflitti
* **Lock pessimistico a livello di riga (`SELECT ... FOR UPDATE`):** in `portfolio/app/service.py` (`apply_order_tx`), la transazione acquisisce un lock esclusivo prima sulla riga del portafoglio (`select(Portfolio).where(Portfolio.user_email == user_email).with_for_update()`) e successivamente sull'eventuale riga della posizione (`select(Position).where(...).with_for_update()`). PostgreSQL serializza le transazioni concorrenti sullo stesso utente: la seconda richiesta attende il `commit()` della prima, legge `cash` e `quantity` già aggiornati e, qualora la disponibilità residua non sia più sufficiente, registra l'ordine come non applicato (`applied=False`, `reason="insufficient cash"` oppure `"insufficient shares"`).
  * *Alternativa considerata:* *optimistic locking* con colonna di versione e retry applicativo. È stato preferito il lock pessimistico `FOR UPDATE` perché delega la serializzazione direttamente al motore transazionale ACID di PostgreSQL ed evita cicli di retry applicativi sui conflitti di portafoglio.
* **Vincoli `UNIQUE` sul database e gestione di `IntegrityError`:** sui campi `Order.request_key`, `AppliedOrder.order_id`, `Portfolio.user_email` e `WatchlistItem(user_email, symbol)`, PostgreSQL funge da arbitro atomico. In caso di race condition sul pattern *check-then-insert*, il secondo thread riceve `IntegrityError`, esegue `session.rollback()` e restituisce l'esito già persistito (`save_order`, `_commit_idempotent`) oppure `409 Conflict` (`create_portfolio`, `add_to_watchlist`).

---

## 4. Fonte esterna (Twelve Data)

### Frequenza di raccolta, volume di chiamate e limiti del piano
Il piano gratuito (*Basic*) di Twelve Data prevede un tetto massimo di **8 crediti API al minuto** e **800 crediti API al giorno**. Per rispettare tali soglie, `market-data` combina tre modalità di accesso:

1. **Raccolta schedulata giornaliera:** all'avvio del servizio (`lifespan` in `market-data/app/main.py`), viene lanciato il task asincrono `_daily_collector_loop`, che calcola l'attesa fino all'orario target (`COLLECT_HOUR:COLLECT_MINUTE` nel fuso `COLLECT_TIMEZONE`, impostato dopo la chiusura NYSE) tramite `_seconds_until_next_run` ed esegue `_scheduled_collect_job` mediante `asyncio.to_thread` per non bloccare l'*event loop* di Uvicorn. La funzione `collect_watchlist_prices(session, days=1)` interroga `select(distinct(WatchlistItem.symbol))` ed effettua **1 sola chiamata HTTP** per ciascun ticker distinto: la deduplicazione tra utenti diversi fa sì che una watchlist con $N$ titoli distinti consumi esattamente **$N$ crediti/giorno** sui 800 disponibili.
2. **Popolamento iniziale della watchlist (`POST /watchlist`):** all'aggiunta di un nuovo titolo viene eseguita **1 sola chiamata** (`outputsize=30`) per scaricare le ultime 30 sedute e rendere subito operativo `GET /prices/{symbol}/average?days=30`.
3. **Recupero *cache-aside* ("lazy") su `GET /prices/{symbol}/latest`:** l'endpoint interroga prima `daily_prices` su PostgreSQL e chiama Twelve Data (`outputsize=1`) **solo in caso di cache miss** (titolo valido mai raccolto in precedenza). Le successive letture e tutti gli ordini su quel titolo utilizzano il dato persistito localmente a costo zero verso il provider esterno. *(Nota operativa: poiché `collect_watchlist_prices` itera sui simboli distinti senza ritardi artificiali tra le richieste, superare gli 8 simboli distinti in un singolo batch può attivare il limite al minuto con risposta `429`).*

### Gestione dei fallimenti di raccolta e visibilità per il client
* **Comportamento in caso di errore o giorno saltato:** se durante `_scheduled_collect_job` la chiave API manca, la rete è assente o Twelve Data risponde con `429`/`502`/`503`, l'eccezione viene intercettata dal blocco `try ... except Exception`, registrata nei log applicativi (`logger.warning("Daily collection skipped/failed: %s", exc)`) senza interrompere il servizio, e il loop riprogramma automaticamente l'esecuzione per il giorno successivo. Le chiusure dei giorni precedenti già salvate in `daily_prices` rimangono intatte.
* **Come se ne accorge il client e recupero:**
  * **Data esplicita della quotazione:** sia `GET /prices/{symbol}/latest` (campo `date`) sia `GET /watchlist/{email}` (campo `latest_date`) sia la ricevuta dell'ordine su `POST /orders` (campo `price_date`) espongono sempre la data reale dell'ultima chiusura salvata; il client rileva immediatamente se la quotazione appartiene a una seduta precedente.
  * **Conteggio delle sedute nella media mobile:** `GET /prices/{symbol}/average?days=N` restituisce, oltre a `average_close`, i campi **`days_requested`**, **`days_available`**, **`from_date`** e **`to_date`**. Se una giornata di raccolta è saltata o lo storico è parziale, `days_available < days_requested` e l'intervallo di date rendono trasparente l'incompletezza del campione.
  * **Recupero retroattivo (`POST /prices/collect?days=1..30`):** l'endpoint consente di forzare manualmente la raccolta fino agli ultimi 30 giorni di borsa, riallineando tramite `upsert_daily_price` eventuali sedute mancate.