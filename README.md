# Retail Inventory Investigation Service

A Java service for recording inventory discrepancies so associates can investigate them. Independent portfolio project; not an official Walmart application. The retail analytics platform identifies discrepancies; this separate service preserves evidence for a human workflow.

## Implemented

- Java 21 / Spring Boot 4.2.0 HTTP API, PostgreSQL persistence and Flyway versioned migrations.
- Create, retrieve and filter investigations with bounded pagination.
- Database-enforced protection against duplicate source reconciliations, including concurrent submissions.
- Input validation, structured error responses and health probes.
- Maven Wrapper and GitHub Actions compilation, integration tests and JAR packaging.

Assignment, comments, resolution, transactional workflow history, authentication and manager/associate permissions are implemented. Docker packaging, observability, two-instance routing and reliable asynchronous notification receipts are implemented. A temporary Terraform AWS deployment was verified and destroyed. A production identity provider and automatic continuous deployment remain future work. CI includes tests, image build and container acceptance checks.

For the architecture, engineering decisions, five-minute local demonstration, resume bullets and interview practice, read [the project guide](PROJECT_GUIDE.md). Start the interactive demonstration with `python scripts/interview_demo.py` after building the local image.

## Run locally

### Browser workspace (recommended for trying the app)

Start Docker Desktop, install Python, then run:

```powershell
python scripts/local_workspace.py start
```

The launcher builds the image, starts two API instances with PostgreSQL, Nginx and RabbitMQ, and prints the local browser URL. It also prints the path to `login.txt`, containing generated passwords for `manager-1`, `associate-1` and `associate-2`. These demo credentials live in your local application-data directory outside Git. They are ordinary local files, not a production secret vault; do not share them. The launcher does not create AWS resources.

Sign in as a manager, choose **New investigation**, then **Fill sample values for a local test** if useful. Review the values and submit. Open the record to assign, start, comment and resolve it. The manager's **Notification activity** view distinguishes publication confirmation from worker receipts. Associates only see records assigned to them. Counts shown above the queue describe the current page, not the whole database.

```powershell
python scripts/local_workspace.py stop
```

Stopping preserves the database and account configuration. Run `start` again to resume, and use the newly printed URL because the host port may change. Keep `workspace.json` in the printed application-data directory; it contains the passwords needed for this database. This stack is separate from the manual Compose stack below. Do not run both if local memory is limited.

The frontend is plain HTML, CSS and JavaScript served by Spring Boot from `src/main/resources/static`. No Node build or frontend framework is needed. `/api/me` reports the authenticated username and role. The browser keeps Basic credentials only in memory, refreshes CSRF before writes, and requires a new sign-in after reload. Sign-out clears the page's credentials and record views; this is not an identity-provider logout or password revocation. Notes and history render as text rather than HTML. API permissions remain authoritative even if someone changes the page's buttons.

To run the disposable browser acceptance test:

```powershell
python -m pip install -r requirements-browser.txt
python -m playwright install chromium
docker build -t retail-investigation-service:local .
python scripts/browser_smoke.py
```

It checks real browser actions, account scopes, invalid input, network-failure states, safe note rendering and mobile layout. Screenshots are written to `target/browser-review/`; the test removes its own stack. No external notification is sent.

Frontend verification: 54 Java tests passed, including public interface assets versus authenticated identity. The Chromium scenario passed manager creation/assignment, associate ownership and resolution, history, notification receipts, invalid login/equal counts, filters, interrupted reads, inert HTML-like notes, reload sign-in and a 390-pixel mobile layout. Desktop/mobile screenshots were visually inspected. See `evidence/browser-smoke.json`. This is Chromium coverage, not a claim of testing every browser or a complete accessibility audit.

### Manual Compose setup

Install Docker Desktop and start it. Docker builds the Java application, so running the container stack requires no host JDK or Maven. First execution downloads the build/runtime images, PostgreSQL and Maven dependencies. To edit/run Java outside Docker, install JDK 21 as well.

PowerShell:

```powershell
# Choose a local development password; do not commit it.
$env:DB_PASSWORD = 'replace-with-your-local-password'
# Prompts keep account password values out of command history.
$env:MANAGER_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'manager-1 password' -AsSecureString)).Password
$env:ASSOCIATE_ONE_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'associate-1 password' -AsSecureString)).Password
$env:ASSOCIATE_TWO_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'associate-2 password' -AsSecureString)).Password
docker compose up --build -d --wait
```

The database listens on localhost:5433 and persists in a Docker volume. The application defaults to localhost:8080. It stays on loopback: HTTPS, protected deployment secrets and abuse protection are required before remote exposure. PORT and SERVER_ADDRESS override the HTTP configuration. DB_URL, DB_USER and DB_PASSWORD configure PostgreSQL; the defaults for URL and user match compose.yaml. DB_PASSWORD and all three account passwords are required. Choose distinct account passwords with at least 12 characters and at most 72 UTF-8 bytes. They are BCrypt-hashed in the in-memory user directory at startup, but original values remain in process environment/configuration; protect that process and do not log its environment. Restart to apply password changes. There is no registration or password-reset API. Changing DB_PASSWORD does not rotate an already initialized database volume's password.

Use `docker compose stop` to stop the API and database while retaining data. `docker compose down` also removes the containers/network but retains the named database volume. Do not add `--volumes` unless you intend to delete that stack's database. Migrations run on startup; unavailable PostgreSQL prevents successful startup. Flyway clean is disabled. Existing migrations should remain unchanged after release; schema changes need new versioned files.

For host-Java development instead of the API container, set the same four passwords, then run `docker compose stop api`, `docker compose up -d --wait postgres`, and `.\mvnw.cmd spring-boot:run`. Stop host Java before starting the API container on the same port. Compose validates all required environment values even when selecting only PostgreSQL.

Compose uses the service name `postgres` and port 5432 inside its private network. Host Java uses localhost:5433. In Compose, API_HOST_PORT and DB_HOST_PORT change published ports; PORT, SERVER_ADDRESS and DB_URL are explicitly set inside the API container. Both published ports bind to 127.0.0.1. Optional ignored `.env` files can supply the four values, but do not commit them or print `docker compose config`, which expands their values. Environment variables are not a production secret vault and are visible to users with Docker access.

## Create and query an investigation

```powershell
$credentialBytes = [System.Text.Encoding]::UTF8.GetBytes("manager-1:$env:MANAGER_PASSWORD")
$headers = @{ Authorization = 'Basic ' + [Convert]::ToBase64String($credentialBytes) }

# Retain the session cookie; send the token on writes.
$csrf = Invoke-RestMethod 'http://localhost:8080/csrf' -Headers $headers -SessionVariable apiSession
$headers[$csrf.headerName] = $csrf.token

$body = @{
    sourceSystem = 'retail-simulator'
    sourceRunId = 'phase1-pilot'
    reconciliationId = 'count-001'
    storeId = 'ST-0001'
    sku = 'SKU-00001'
    expectedQuantity = 92
    countedQuantity = 89
    observedAt = '2026-01-21T10:00:00Z'
    description = 'Three units missing after count.'
    priority = 'HIGH'
} | ConvertTo-Json

$created = Invoke-RestMethod -Method Post -Uri 'http://localhost:8080/investigations' -Headers $headers -WebSession $apiSession -ContentType 'application/json' -Body $body
Invoke-RestMethod "http://localhost:8080/investigations/$($created.id)" -Headers $headers
Invoke-RestMethod 'http://localhost:8080/investigations?storeId=ST-0001&sku=SKU-00001&status=OPEN&page=0&size=20' -Headers $headers
```

POST returns 201 with a Location header, generated UUID, OPEN status and database creation timestamp. Variance is counted minus expected: 89 - 92 = -3. Positive variance represents an overage. Equal counts are rejected because there is no discrepancy.

The source must supply the expected quantity from before reconciliation. Replacing 92 with the corrected balance of 89 would erase the evidence. This service does not connect to the analytics pipeline yet, verify store/SKU membership, adjust inventory, identify theft or calculate priority. Priority is supplied by the caller (LOW, MEDIUM or HIGH).

Identifiers accept letters, numbers, underscores and hyphens. Source system, store and SKU have a 64-character limit; run and reconciliation IDs have a 100-character limit. Quantities are required integers from 0 through 1,000,000,000. Description is required, nonblank and at most 2,000 characters. observedAt requires a timestamp with an offset; future timestamps are permitted for synthetic scenarios. Unknown JSON fields are rejected, including attempts to set status.

The unique key is (sourceSystem, sourceRunId, reconciliationId). Repeating it returns 409; it does not silently overwrite evidence or return an earlier successful response. Reusing a reconciliation ID in a different run is allowed. This is duplicate protection, not a complete idempotency-key protocol.

GET filters are optional exact matches. Results sort by creation time and UUID descending. Page starts at zero (maximum 100,000); size defaults to 20 and ranges from 1 to 100. Responses contain items, page, size and hasNext, with no total count. Offset pagination can shift during concurrent inserts; cursor pagination would be a future improvement. IN_PROGRESS and RESOLVED filter investigations that have entered those workflow states.

| Outcome | HTTP status |
| --- | --- |
| Created | 201 |
| Retrieved or searched | 200 |
| Invalid input or equal counts | 400 |
| Missing/incorrect credentials on a protected read | 401 |
| Insufficient permissions or missing/invalid CSRF token on a write | 403 |
| Investigation ID not found | 404 |
| Duplicate source reconciliation | 409 |
| Database operation failure handled by the API | 503 |

Business errors use ProblemDetail without SQL/driver details. Filter-level errors use Spring Security defaults; clients should not assume every error has the same JSON shape. Missing CSRF can cause 403 before credentials are checked. A database failure does not trigger automatic data repair or request replay. After an ambiguous network failure, check the source key through your records before retrying; a retry may receive 409 because the first request committed.

## Why these choices?

- **Spring Boot:** HTTP routing, validation, configuration and health integration in one application. A single service keeps deployment and debugging manageable.
- **PostgreSQL:** transactions and constraints protect evidence even when requests race. A check-then-insert in Java alone would not prevent concurrent duplicates.
- **JdbcClient:** explicit, parameterized SQL for this small data model. JPA is an alternative when richer object relationships justify its mapping complexity.
- **Flyway:** reproducible schema evolution instead of manual database setup or automatic destructive schema recreation.
- **Testcontainers:** tests execute the real PostgreSQL dialect and migrations rather than relying on an in-memory database with different behavior.
- **Docker Compose:** repeatable local database setup. It does not deploy the Java application or provision a cloud environment.
- **GitHub Actions:** repeatable compilation, tests and packaging on pull requests and main. CI permissions are read-only and actions are pinned to revisions.

The controller handles HTTP, the service enforces business rules, and the repository handles SQL. Database constraints provide a second boundary for quantities, discrepancy validity and uniqueness. No AI is needed for these deterministic rules.

## Verification and health

With Docker running:

```powershell
.\mvnw.cmd --batch-mode --no-transfer-progress verify
```

On macOS/Linux use `./mvnw`. Tests start their own disposable PostgreSQL container with test-only account credentials; they do not use Compose or require your application passwords. Docker is required; tests are not silently skipped when it is unavailable.

Local verification on December 10, 2026: **50 tests passed, zero failures/errors/skips**. Coverage includes HTTP health endpoints, migration application, create/read persistence checked through a separate database connection, invalid payloads, duplicate and concurrent submissions, overages, search pagination and direct database constraint enforcement. Workflow checks cover the full lifecycle, immutable evidence, history pagination, rejected transitions, reassignment, concurrent starts, and rollback when history insertion fails. Security checks cover credentials, roles, ownership, reassignment, forged actors, known assignees, password configuration and CSRF protection, including refusal to authenticate from a CSRF session cookie alone. Historical increments passed 33 tests for persistence and 38 for workflow, with successful CI. These checks do not establish production load capacity, comprehensive security or disaster recovery.

After verification, the executable JAR is `target/retail-inventory-investigation-service-0.0.1-SNAPSHOT.jar`. Run it with `java -jar` and the same database and account environment settings.

- `/actuator/health`: aggregate health; internal details hidden.
- `/actuator/health/liveness`: application liveness, independent of database health.
- `/actuator/health/readiness`: application readiness plus database health.

Health GET endpoints remain public. The root URL has no webpage and is denied by the default security rule. Database readiness is a point-in-time health signal, not a guarantee that a later business operation succeeds.

## Next increments

1. Cloud staging with HTTPS, secret management and deployment checks.
2. Automated deployment, release/rollback evidence and failure demonstrations.
3. Production identity provider, account lifecycle and abuse protection.
4. Optimistic concurrency and request idempotency where justified.

Keep this local increment on loopback. HTTP Basic sends credentials on each request; Base64 is not encryption, and HTTPS is required before remote exposure. Do not commit passwords, local environment files, generated builds or customer data. Work in focused branches and pull requests; dependency updates require review and passing tests.

## Investigation workflow

Think of an investigation as a work ticket. Finding a difference creates the ticket; assigning it gives someone responsibility; starting and resolving it record what happened next.

| Request under /investigations/{id} | Required JSON fields | Result |
| --- | --- | --- |
| POST /assignment | assignee | 200, updated investigation |
| POST /comments | text | 204, comment saved in history |
| POST /start | Empty object {} | 200, status IN_PROGRESS |
| POST /resolution | resolution | 200, status RESOLVED |
| GET /history?afterId=0&size=20 | None | 200, chronological event array |

For example, after creating an investigation, send these JSON bodies in order:

```json
{"assignee":"associate-1"}
```

```json
{"text":"Checking the back room before recounting."}
```

```json
{}
```

```json
{"resolution":"Recount confirmed three missing units; cause remains unknown."}
```

The allowed path is OPEN -> IN_PROGRESS -> RESOLVED. Assignment does not automatically start work. An assignee is required before starting; a nonblank resolution of at most 2,000 characters is required to resolve. Assignees must be known associate accounts. Send the Basic header, CSRF header and matching session cookie with these POSTs, just as in the create example. Reassignment is allowed before resolution; assigning the same person again returns 409. Closed investigations reject further comments, assignment and transitions. Reopening is not implemented.

A resolution records a finding; it does not change inventory balances or prove theft. Original count evidence stays unchanged. Actor fields are no longer accepted in requests. New history entries use the authenticated account name. Earlier actor labels remain unchanged and must not be described as verified identities. Legacy assignees are not automatically migrated; a manager can reassign an unresolved investigation.

History stores assignment changes (including the previous assignee), comments, starts and resolutions. Creation evidence remains on the investigation itself; there is no separate CREATED event and no fabricated history for older records. History is append-only through this API, but a database administrator can still modify it: this is not tamper-proof storage. No update/delete event endpoint exists. A foreign key prevents deleting a parent while history exists.

History defaults to 20 events and allows at most 100. Request the next batch with afterId equal to the last returned event ID; an empty array means no further events at that moment. IDs need not be consecutive. They determine event ordering; transaction timestamps may coincide. This cursor is scoped by investigation ID.

## Reading the Java as a Spring beginner

Follow a request in this order:

1. **WorkflowRequests:** records describe the input. Validation annotations reject missing or malformed fields before the controller runs.
2. **WorkflowController:** route annotations connect HTTP URLs to Java methods. The controller delegates decisions to the service.
3. **WorkflowService:** checks the current status and applies business rules. Constructor injection lets Spring supply its dependencies.
4. **WorkflowRepository:** executes explicit SQL with bound parameters. User input becomes a value, not SQL code.
5. **ApiExceptionHandler:** converts expected failures into HTTP responses, such as 409 for an invalid transition.
6. **V2 migration:** adds workflow fields and the event table without rewriting the original V1 migration.

Each mutation uses @Transactional. Updating the investigation and inserting its history either both commit or both roll back. SELECT FOR UPDATE locks just that investigation's row until the transaction ends. A second request waits, then checks the latest ownership and status. Ownership is checked after locking so an old assignee cannot race reassignment. In a concurrent start, one succeeds and the other receives 409.

Row locking is a straightforward choice for this small workflow, but busy tickets can make callers wait. It also does not detect a person submitting an old screen: sequential reassignments remain allowed and the later one wins. Version-based optimistic concurrency would address stale-client edits in a future increment. Automatic retries and request idempotency are not implemented; repeated comments can create duplicate events.

The tests use actual PostgreSQL to check the lifecycle and concurrency behavior. A deliberate test-only constraint rejects a history insert; the test verifies that the assignment is rolled back too. This demonstrates why a transaction matters, beyond merely seeing a successful response.

## Authentication and permissions

| Action | manager-1 | associate-1 / associate-2 |
| --- | --- | --- |
| Create | Yes | No |
| Assign or reassign | To a known associate | No |
| Search | All investigations | Only currently assigned investigations |
| Read investigation or history | All | Only currently assigned investigations |
| Comment, start or resolve | Subject to workflow rules | Assigned investigations, subject to workflow rules |

Only these three accounts exist in this increment. Unknown assignees or manager assignees return 400. Ownership applies to direct UUID URLs and history, not just search. Search filters ownership in SQL before pagination. Reassignment removes the former associate's access, including history. Managers retain full access.

Authentication checks who supplied valid account credentials. Authorization separately decides whether that account may act on a particular record. The account name comes from Spring Security's principal, never a JSON actor field. This verifies a configured account, not the real-world person operating a client.

Read **SecurityConfiguration** to see the account directory, HTTP rules and CSRF setup. Read **InvestigationAccess** to see role and ownership decisions. The existing services invoke these checks, and workflow changes check ownership inside the locked transaction. Constructor injection supplies the access component just like a repository.

HTTP Basic was chosen to keep local learning manageable without custom token code. Spring Security handles password verification; BCrypt provides salted password hashes in the account directory. An OIDC identity provider is a future alternative for SSO, MFA and account lifecycle.

Credentials are required on every protected request. CSRF remains enabled because browsers can automatically resend Basic credentials. GET /csrf returns the header name and token; retain its session cookie and include the token on writes. That cookie does not authenticate the request. Refresh the CSRF token before every POST: authentication can clear a previous token, and a token from before an application restart is no longer valid. To act as an associate, build the Basic header with that account's credentials and use its own web session.

For example, with the manager headers/session from the create example:

```powershell
$ticketUrl = "http://localhost:8080/investigations/$($created.id)"
$csrf = Invoke-RestMethod 'http://localhost:8080/csrf' -Headers $headers -WebSession $apiSession
$headers[$csrf.headerName] = $csrf.token
Invoke-RestMethod -Method Post -Uri "$ticketUrl/assignment" -Headers $headers -WebSession $apiSession -ContentType 'application/json' -Body '{"assignee":"associate-1"}'
$csrf = Invoke-RestMethod 'http://localhost:8080/csrf' -Headers $headers -WebSession $apiSession
$headers[$csrf.headerName] = $csrf.token
Invoke-RestMethod -Method Post -Uri "$ticketUrl/start" -Headers $headers -WebSession $apiSession -ContentType 'application/json' -Body '{}'
```

These actions authenticate as manager-1, so that is their recorded history actor.

All unrecognized routes are denied by default. Health reads are public and diagnostic endpoints remain unexposed. An unauthorized UUID lookup may return 403 for an existing record versus 404 for a missing record; response normalization to hide existence is not implemented. Security adds no database migration because accounts are held in memory. There is no password reset, automatic account provisioning, rate limiting or MFA yet.

Spring references: [Basic authentication](https://docs.spring.io/spring-security/reference/servlet/authentication/passwords/basic.html) and [CSRF protection](https://docs.spring.io/spring-security/reference/servlet/exploits/csrf.html).

## How the Docker packaging works

The Dockerfile has two stages. The first uses a Java 21 JDK and this repository's Maven Wrapper to compile the JAR. The second copies only the JAR into a Java 21 runtime image, leaving Maven, source files and build tools behind. The image runs Java directly as user 10001, so it receives shutdown signals without a shell wrapper.

The build deliberately skips tests because the integration suite needs a Docker daemon. GitHub Actions runs the complete Maven test suite before building the image, then runs container acceptance checks. A successful standalone `docker build` is not evidence that the tests passed.

The `.dockerignore` allowlist excludes Git history, local environment files, build outputs and unrelated files from the build context. No credentials are passed as build arguments or baked into the image. Runtime configuration is supplied by Compose. The API filesystem is read-only, with a small writable /tmp; Linux capabilities are dropped and privilege escalation is disabled. Its memory limit is 512 MB, with up to 75% available to the Java heap. These defaults are for this local workload, not a production sizing benchmark.

Inside Docker, localhost refers to the individual container. That is why DB_URL uses `postgres:5432`, while the API listens on 0.0.0.0 inside its container and is published only on host 127.0.0.1. EXPOSE documents the container port; Compose actually publishes it.

Compose waits for PostgreSQL's health check before starting Java. Flyway then applies migrations, and the API health check polls database-aware readiness. An unhealthy container is not automatically repaired or restarted by this configuration. Liveness intentionally does not depend on PostgreSQL. API shutdown allows 30 seconds, longer than Spring's configured 20-second graceful shutdown phase.

Useful commands after supplying the four environment variables:

```powershell
docker compose up --build -d --wait
docker compose ps
docker compose logs --tail 50 api
docker compose stop
```

For container acceptance verification, Docker and Python 3 are required; Python needs no third-party packages:

```powershell
docker build --tag retail-investigation-service:local .
python scripts/container_smoke.py
```

The script creates a uniquely named disposable Compose project, random credentials and dynamically assigned localhost ports. It checks authentication, ownership, a complete investigation lifecycle, authenticated history actors, non-root execution, persistence after API restart, and database-outage readiness/liveness/recovery. Its finally block removes only that test project's containers, network and database volume. It does not test against your normal development database. If the process is forcibly killed, inspect the `investigation-smoke-*` project left behind before cleaning it up.

Current packaging verification on December 10, 2026: the multi-stage image built successfully and the complete disposable container acceptance script passed, including restart persistence and database outage/recovery. The 50 Java-test result above belongs to the security increment; this change does not modify Java application code. CI reruns those tests alongside the new packaging checks. Acceptance tests prove this exercised local scenario, not cloud availability or backup restoration.

GitHub CI performs the same image build and acceptance script after Maven verification. It does not publish an image or deploy a cloud service. Base image tags are version-family tags rather than pinned digests: the process is repeatable, but builds are not guaranteed byte-identical as base images receive updates. Dependabot checks Dockerfile base-image updates weekly. Base-image digest pinning, CI-enforced vulnerability gates, automatic registry publishing, TLS ingress and production secret management remain future work. The separate manual AWS demo pushes to ECR with scan-on-push enabled and deploys the application by digest; it does not implement a vulnerability-based release gate.

## Operations learning sequence

Work proceeds in order: observability; measured load/database tuning; two API instances and load balancing; reliable asynchronous notifications; a measurement-based caching decision; then a temporary Terraform-managed AWS demonstration followed by teardown. No AWS resources are created during the local stages.

### Observability

Requests receive a validated X-Request-ID (or a generated UUID), also included in ECS JSON logs. Logs record method, route template, status, duration and instance, excluding query strings, credentials, cookies and bodies. Route templates keep request IDs and individual investigation IDs out of metric labels.

Managers can read /actuator/metrics and /actuator/prometheus; associates and anonymous clients cannot. Metrics include HTTP request latency/errors, JVM usage and the Hikari database pool. The pool defaults to five connections per API instance; replicas multiply the total database connection budget.

Micrometer tracing with Brave exports to Zipkin when enabled. Start the optional local trace viewer with the same four passwords configured:

```powershell
docker compose -f compose.yaml -f compose.observability.yaml up --build -d --wait
```

Zipkin is at http://localhost:9411. It is a local learning tool, not an authenticated production dashboard. TRACE_SAMPLE_RATE defaults to 1.0 for demonstration; lower it for larger workloads. Tracing is diagnostic and does not provide a business audit guarantee. Request IDs and trace IDs serve different purposes: request IDs help locate logs, while trace/span IDs connect instrumented operations.

Run `python scripts/container_smoke.py --observability` after building the image. It verifies structured logs, absence of the generated test passwords in logs, protected HTTP/pool metrics and arrival of real traces at Zipkin. Machine-readable results live under evidence/. Failed experiments are not presented as successful verification.

Observability verification: 52 Maven tests passed, and the real-container observability acceptance checks passed. Evidence: evidence/observability.json.

### Measured database tuning and load

The SQL microbenchmark uses a disposable PostgreSQL 17 database, 200,000 synthetic investigations and deliberately skewed ownership: associate-1 owns the oldest 2,000 rows. It records seven warm executions before and after an index, including EXPLAIN ANALYZE BUFFERS plans. Median execution fell from 76.114 ms to 0.114 ms for that first-page query. V3 adds (assignee, created_at DESC, id DESC), matching the filter and sort. The tradeoff is extra index storage and work on inserts/reassignments. This does not justify replication or partitioning for this project.

Reproduce with `python scripts/database_benchmark.py`. This is a fixed-order local microbenchmark, not a universal speedup. API authentication, JSON handling, network delays and locking are outside the SQL execution measurement.

`python scripts/load_benchmark.py` runs a separate disposable API/database stack. Each phase performs 48 searches and 12 creates, including CSRF acquisition for creates, with 1, 4 or 8 concurrent clients. Results report operations/second, median, p95 and errors in evidence/http-load.json. This is a small closed-loop test; it does not simulate millions of users, prove sustained capacity or identify a bottleneck solely from throughput. HTTP Basic repeats BCrypt verification on every request, which is separate from database query cost.

### Two API instances and load balancing

Start `docker compose -f compose.yaml -f compose.scale.yaml up --build -d --wait`. The normal user-facing address remains localhost:8080, now served by Nginx. It distributes requests across api-1 and api-2. Direct API ports are random localhost ports for testing; inspect them with `docker compose -f compose.yaml -f compose.scale.yaml port api 8080`.

V4 adds Spring Session's PostgreSQL tables. This shares CSRF session state so a token fetched from one instance can be accepted by the other, without sticky routing. Basic credentials are still checked on every request: a shared session cookie is not a login token. Sessions expire after 15 minutes. PostgreSQL is reused to avoid introducing a new infrastructure dependency just for this small session workload; the tradeoff is additional database traffic and a shared database dependency.

`python scripts/scale_smoke.py` verifies both instance IDs, a forced cross-instance CSRF write, reads after one API stops, and the restarted instance rejoining. Nginx uses passive failure detection and Docker DNS refresh. It does not blindly retry a POST that was already sent, since that could duplicate a write. A client can still receive an ambiguous failure and must reconcile or retry according to the operation's semantics.

This demonstrates horizontal application instances, not multi-zone high availability. Nginx, PostgreSQL and the Docker host remain single points of failure. Each API has a five-connection pool, so two APIs can use ten connections before adding workers or administrative sessions.

### Reliable asynchronous notifications

V5 adds a transactional outbox and a simulated notification receipt table. Resolving an investigation writes status, history and the pending event in one database transaction. No broker request occurs inside that user transaction. When messaging is disabled, pending events stay in the database until publishers are enabled; older resolutions are not retroactively backfilled.

Start the full local learning stack with the original four passwords plus RABBIT_PASSWORD configured:

```powershell
docker compose -f compose.yaml -f compose.scale.yaml -f compose.messaging.yaml up --build -d --wait
```

RabbitMQ's management UI is localhost:15672, user investigations and the configured broker password. It remains localhost-only. The API is still localhost:8080 through Nginx. For traces, also include compose.observability.yaml. Use the same file list when stopping or removing that stack.

Read the implementation in this order:

1. OutboxRepository saves a UUID event and request ID alongside resolution. It sends no external message.
2. OutboxSchedule calls OutboxPublisher through a separate Spring bean so each attempt gets a transaction.
3. OutboxPublisher locks one eligible row with FOR UPDATE SKIP LOCKED. Two publishers can work without claiming the same row simultaneously. It publishes a persistent UUID message, waits for a broker confirmation and checks that the message was routed before marking it published.
4. NotificationListener runs in a separate worker container. It validates the UUID and calls NotificationRecorder.
5. NotificationRecorder inserts one receipt per event ID using a database uniqueness constraint. The listener acknowledges only after the recording transaction returns successfully.

A publisher crash after broker confirmation but before its database commit can publish the same event again. This is at-least-once delivery with an idempotent database side effect, not exactly-once messaging. A real email provider would need a separate idempotency contract; no real email is sent here.

Publisher failures remain pending, with exponential delay capped at 60 seconds. Each attempt holds an outbox row lock while waiting for confirmation (bounded to three seconds after send), a simple implementation with a throughput/connection-use tradeoff. The request ID connects HTTP history to asynchronous logs; the asynchronous publisher can start a separate trace after the original request has ended.

The worker makes an initial attempt plus two retries with bounded backoff. A failed message then goes to a durable dead-letter queue for inspection. Do not blindly replay a poison message; identify and correct its cause first. The single classic-queue RabbitMQ node and its volume are not a replicated HA broker, and classic dead-letter transfer is not a distributed loss-proof guarantee. Backups, retention, automated dead-letter replay and broker clustering are not delivered.

Managers can inspect the latest 50 events at /operations/outbox and receipts at /operations/notifications. Published means the broker confirmed routing, not that the worker finished. The presence of a receipt proves this simulated side effect completed. Notification publish/consume counters distinguish confirmed/retry and recorded/duplicate outcomes. Core API readiness deliberately does not depend on RabbitMQ, so a broker outage does not prevent recording investigations; monitor pending events and broker queues separately.

The worker uses the same JAR in a separate non-web process. It can stop/restart independently, but shares the database/schema and release artifact: this is a modular service with a separate worker, not a claim of fully independent microservices. Extracting a genuinely independent service would require a versioned event contract, separate data ownership, deployment/compatibility rules and additional operational work.

Run `python scripts/messaging_smoke.py` to exercise broker outage/recovery, worker downtime, duplicate delivery and dead-letter handling. It uses disposable data and sends no external messages. A separate Java test injects an outbox failure and verifies status/history rollback.

Notification verification: 53 Java tests passed, including transactional outbox rollback. The real broker acceptance suite passed all outage, recovery, duplicate and dead-letter scenarios; see evidence/messaging.json.

### Caching decision

Redis data caching is deliberately not added. The measured ownership query is inexpensive after indexing, and the HTTP experiment has not established a repeated expensive database read as the bottleneck. These are different workloads, so comparing their timings does not prove where all API time is spent. Evidence/cache-decision.json records the decision and its limits.

A cache would add staleness, invalidation, memory and outage behavior. Ownership changes must take effect immediately, so cached records must never substitute for live authorization. A future candidate needs a measured repeated-read cost and an explicit stale-data tolerance, followed by tests for invalidation, cache failure and cross-user isolation. Track hit rate and latency before claiming a benefit. Shared CSRF sessions are state storage, not a business-data cache.

### Temporary AWS demonstration

`python scripts/aws_demo.py` creates an isolated Terraform environment, uploads the locally tested `retail-investigation-service:local` image to ECR, runs acceptance checks through AWS Systems Manager, and attempts cleanup in a `finally` block. Authenticate your default AWS CLI profile first. Docker, Python and Terraform are required. This command creates billable resources; it is an ephemeral demonstration, not a free hosting service.

Terraform owns a dedicated VPC, subnet, internet gateway, security group, ECR repository, IAM instance role and one m7i.large EC2 instance with an encrypted disposable root disk. The security group has no inbound rules. The application is reached from the host through Systems Manager rather than a public HTTP endpoint. Two API containers, Nginx, PostgreSQL, RabbitMQ and a worker share this host. A host failure still affects all of them; this is not multi-host or multi-AZ high availability.

The EC2 role can pull this repository's image and read this demo's runtime parameter. Generated application passwords are stored temporarily in SSM SecureString, retrieved in memory on the host and passed to containers. They are not Terraform variables or outputs. Docker administrators on the host can inspect container environments, so this does not protect secrets from a compromised host. No production data or real notifications are used. The image is deployed by digest; third-party Compose image tags are not all digest-pinned.

The remote check verifies authentication, ownership denial, both API instances, resolution with preserved count variance, an asynchronous notification receipt, and protected Prometheus metrics. It does not rerun every local failure scenario or load benchmark. `evidence/aws-demo.json` records only the observed cloud result and cleanup status; local verification remains separate.

The runner deletes its SSM parameter and destroys its Terraform resources on completion or failure. EC2 also schedules termination after two hours as a backstop. That timer does not remove ECR, networking or IAM resources. If the runner is killed or loses AWS access, restore access and run `terraform -chdir=infra/aws destroy -var="project_name=THE_RECORDED_PROJECT"`. Inspect `evidence/aws-demo.json`, Terraform state and the AWS account to confirm cleanup; an interrupted script is not proof that billing stopped. State and plans are ignored by Git and must be preserved until cleanup succeeds. Never run this cleanup against an unrelated state directory.

This is a manually invoked deployment demonstration. GitHub CI validates the application and local failure scenarios; it does not automatically deploy to AWS. Production improvements would include HTTPS ingress, managed backups, multiple hosts, restricted deployment credentials, image vulnerability review and a controlled release/rollback pipeline.

Deployment lessons: select the digest associated with the intended ECR tag because repositories also contain provenance manifests. Run RabbitMQ diagnostics as the broker user so a startup health check cannot create a root-owned cookie. Validate the non-web worker through its completed notification receipt, not an HTTP health check it does not expose. Keep synthetic run IDs within the API's identifier contract. Refresh temporary AWS credentials before each Terraform operation, and retry only transient read-only status requests; blindly replaying a mutation after a timeout can duplicate work. The demo uses non-burstable compute after CPU-limited startup proved slow. Failed attempts and their cleanup outcomes are retained as audit evidence rather than presented as successful deployments.

Verified December 11, 2026: the final AWS run passed all six acceptance assertions and sent zero external messages. Terraform destroy completed. An independent account check confirmed all four attempts' demo instances terminated, their VPCs and ECR repositories absent, their runtime parameters removed, and Terraform state empty. See `evidence/aws-demo.json`; the three earlier attempt files preserve failures and cleanup history. This demonstrates a temporary deployment, not a currently hosted service. The same acceptance scenario passed locally, and three isolated retry-boundary tests passed without AWS access.
# Import Phase 1 observed shortages (local files)

The first analytics integration reads the existing Phase 1 Power BI Gold export
and original physical-count files. It creates investigations through the API;
it does not write directly to PostgreSQL or change the simulation. Same-run Phase 2 risk and forecast enrichment is available separately below.

From this repository, preview all rows without API access:

```powershell
python scripts/import_phase1.py --export-dir ../walmart-inventory-reconciliation/powerbi/data --counts-dir ../walmart-inventory-reconciliation/source/physical_count --dataset-id phase1-20260101-20260121-v1 --source-offset=+00:00 --report target/phase1-preview.json
```

To submit a small sample, use a new report name, add `--limit 3 --apply
--base-url http://127.0.0.1:PORT`, and enter the manager password when prompted.
Use the port printed by `python scripts/local_workspace.py start`. The password
can alternatively come from `INVESTIGATION_PASSWORD`; it is never a command-line
argument or report field. Non-loopback endpoints require HTTPS. HTTP redirects
are rejected to avoid forwarding credentials.

`--dataset-id` is a stable, operator-supplied namespace, **not** a recovered
pipeline run ID. Keep it unchanged for the same dataset, including failed-run
retries. `--source-offset=+00:00` explicitly interprets this synthetic dataset's
timezone-naive timestamps as UTC; it is not a claim about real store timezones.
Use the source's documented offset for other datasets. The importer does not
infer daylight-saving changes. Original timezone-aware values retain their offset.

Mapping: `count_id -> reconciliationId`, `store_id -> storeId`, `sku -> sku`,
`expected_system_qty -> expectedQuantity`, `counted_qty -> countedQuantity`,
and original `counted_at -> observedAt`. `sourceSystem` is
`phase1-reconciliation`; `sourceRunId` holds the dataset namespace. Priority
defaults to MEDIUM (override with `--priority`), not a risk-model result.

Before writes, the importer checks export manifest hashes/row counts, unique
count IDs, completed-count coverage, raw/Gold identity/status/date parity, counted
quantities, and stock arithmetic. Expected quantity is baseline minus recorded
sales, **before count correction**; variance is counted minus expected. Only
negative variances are submitted. Other valid records are skipped. Invalid rows
are reported; structural or manifest failures block the whole import.

Reports include source fingerprints, explicit assumptions, payload previews and
per-record results. Every API write obtains a fresh CSRF token. Reports checkpoint
before and after each write. A timeout/5xx is uncertain: it may have committed.
The importer stops, leaves remaining rows pending, and never automatically retries
the POST. Inspect the report and server, then rerun with the same dataset ID and a
new report file. A 409 means **duplicate reference**, not verified payload equality;
no existing investigation is overwritten. A changed record with the same source
reference needs investigation, not a new namespace to bypass duplicate protection.

The browser's Source evidence section displays the original count, dataset ID,
timestamp, and provenance. The service trusts the authorized client's evidence;
the manifest check is integrity validation, not a cryptographic proof of origin.
This is an explicitly run batch importer, not a scheduled data pipeline.

Checks:

```powershell
python -m unittest discover -s scripts -p test_import_phase1.py
python scripts/phase1_import_smoke.py --export-dir ../walmart-inventory-reconciliation/powerbi/data --counts-dir ../walmart-inventory-reconciliation/source/physical_count
```

The second command requires the local Docker image and Playwright/Chromium. It
uses a disposable stack and validates the full export, imports three shortages,
reruns without duplicates, checks browser evidence, and completes assignment,
resolution, history and a simulated notification receipt. No cloud is contacted.


## Same-run Phase 2 analytical context

The service can attach a frozen 28-day count-discovered shortage risk score and
14 daily fulfilled-sales forecasts to a **Phase 2** investigation. It does not
join unrelated Phase 2 predictions to earlier Phase 1 cases. The local adapter
uses `shrink-392d-seed42-v1`, simulation as-of `2027-01-27`, and actual shortage
counts from that same run/day. These are synthetic dates, not a live feed.

```powershell
python scripts/import_phase2.py --analytics-root ../walmart-inventory-reconciliation --report target/phase2-preview.json
```

Dry-run validates all 4,500 risk rows and 63,000 daily forecast rows, but previews
three observed shortages by default. `--limit` accepts 1-100. To apply, choose a
new report name and add `--apply --base-url http://127.0.0.1:PORT`. The manager
password is prompted or read from INVESTIGATION_PASSWORD; no password is placed
in the report. No model is retrained or deserialized and no cloud is contacted.

The adapter checks run/as-of/horizon/training-cutoff compatibility, model-file
SHA-256 values, the warehouse's source-manifest identity, and the exact daily
history fingerprint used by the prediction batches. It validates probabilities,
class argmax, unique/complete forecast days, finite nonnegative values and matching
position grids. Selected counts and baseline snapshots are compared with the
hashed operational CSVs. Phase 2 expected stock = baseline + receipts - sales;
variance = counted - expected, before count correction. Naive simulation times
are explicitly interpreted as UTC. Source hashes document integrity, not a
signature or proof of model accuracy. The adapter targets these frozen artifacts;
it is not a general registry client or automatic scoring service.

The importer creates the count-based investigation first, then attaches context.
These two API calls are not one transaction. It checkpoints the parent ID before
attachment. On an uncertain/failed write it stops without automatically retrying
POST. Rerun with the same source identity and a new report: an existing parent is
reused only after source/count/time equality checks, and identical context returns
200 without another snapshot. A conflicting snapshot returns 409, not an overwrite.

### API and storage contract

- `POST /investigations/{id}/analytics-context`: manager-only, CSRF-protected;
  returns 201 for a new snapshot or 200 for an identical repeat.
- `GET /investigations/{id}/analytics-context`: manager or owning associate;
  enforces ownership even when no context exists.
- `GET .../analytics-context?reviewDate=2027-01-28`: selects the latest snapshot
  issued on or before that simulation day. Future snapshots are not returned.
- Flyway V6 adds an append-only JSONB context table keyed by investigation ID and
  as-of date, with authenticated attachment actor/time. Existing evidence,
  priority, workflow history and notification behavior are unchanged.

The payload identifies run/store/SKU, as-of, training-label cutoff, history and
artifact SHA-256, model hashes, risk target dates/probabilities and 14 forecast days.
Only `phase2-reconciliation` parents with matching identities are eligible. The
issue date cannot precede the observed count date. Risk probabilities must sum to
one and agree with the selected class. The forecast grid must cover exactly days
1-14 after issue, retaining fractional predictions. Request validation is not
independent proof of provenance: the authorized importer remains a trust boundary.

### Reading context in the browser

The issue date represents the end of the simulated day. These predictions are
**later context for the investigation**, not predictions that anticipated its
already recorded shortage. The default review date is the saved issue date; it is
not the computer clock. Change Simulation review date to inspect expiry or earlier
availability. The API labels the risk expired after day 28 and the sales forecast
expired after day 14. Within-target-window means temporal applicability only,
not an accuracy guarantee or proof of current operational freshness.

A missing snapshot stays unavailable, never LOW or zero. If no completed counts
exist in the prior 28 days, the integration display policy withholds the risk class
and probabilities as UNKNOWN; it does not relabel or retrain the saved model.
A count recorded by the investigation inside that window prevents a contradictory
zero-count coverage claim. Missing forecast coverage uses an empty grid explicitly
marked unavailable. A failed context request clears the optional display while
keeping original evidence accessible. Model probabilities are not promises of
calibration; risk classes are not theft findings. Sales forecasts do not determine
stockouts or reorder quantities. Priority remains the imported operational setting.

### Verification

```powershell
python -m unittest discover -s scripts -p "test_import_phase*.py"
python scripts/phase2_context_smoke.py --analytics-root ../walmart-inventory-reconciliation
```

The second command requires the built local image and Playwright/Chromium. It
uses disposable containers and real saved artifacts. Current results are recorded
in evidence/phase2-context-acceptance.json and evidence/phase2-context-verification.json.
Java integration tests also cover run/position/date rejection, manager/owner/CSRF
permissions, immutable/idempotent snapshots, missing/unknown coverage, invalid
probabilities/forecast grids, historical selection and expiry. Older model-quality,
SQL-performance and AWS results remain historical; this change does not rerun them.


## Optional AI-assisted investigation briefing

Managers can open a case and click **Summarize investigation**. Java assembles count evidence,
source references, workflow state and compatible prediction coverage. The OpenAI Responses API
selects up to three checks from a server-approved checklist. Java validates the IDs and renders
fixed wording with evidence references. This is constrained AI-assisted prioritization, not a
free-form chatbot, autonomous agent, theft detector or a new forecasting model.

`POST /investigations/{id}/ai-briefing?reviewDate=YYYY-MM-DD` requires manager credentials and
CSRF. Review date is optional and follows the existing simulation-context rules. Drafts are
request-time views, not persisted decisions; refresh after changing a case. AI cannot write
assignments, resolutions, inventory or orders. Original notes remain visible but their text is
excluded from AI input, including descriptions, comments and resolutions. Review them manually.

The provider is **disabled by default**. Tests use a local simulated provider and UI fixtures;
no live model quality or paid API call has been verified. To enable later, configure these in the
local process environment before `python scripts/local_workspace.py start`:

- `AI_ENABLED=true`
- `OPENAI_API_KEY` supplied securely outside Git (never in browser JavaScript)
- `OPENAI_MODEL` set explicitly to a model supporting Responses strict structured outputs (no default; verify availability and pricing before enabling)

The same optional variables are passed to both API containers. The production endpoint is fixed
at `https://api.openai.com/v1/responses`; redirects are disabled. Requests use `store=false`,
600 maximum output tokens, a five-second connect timeout and eight-second request timeout.
A shared PostgreSQL gate admits at most one call every ten seconds across API instances;
failed calls consume a slot. This is a rate limit, **not a spending cap**. Set a provider budget
before enabling live calls. Nothing retries a provider call automatically.

Provider errors, refusals, incomplete replies, unknown/duplicate checklist IDs or unexpected
fields return a generic 503; throttling returns 429. The browser clears a previous draft after
failure and keeps original evidence/workflow available. Free-form model prose is never displayed.
The accepted response-body length is limited to 64 KiB; provider input is built only from a fixed
set of bounded structured fields and forecast aggregates, never the complete history.

Tradeoff: the checklist is deliberately small and the summary wording is deterministic. A rules-only
checklist could be adequate; live evaluation must establish whether AI ordering adds value before
claiming operational benefit. No RAG, vector database, semantic interpretation of notes, saved AI
review history, production budget enforcement or live-provider evaluation is implemented.

Official references: [Responses structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
and [API setup](https://developers.openai.com/api/docs/quickstart).
