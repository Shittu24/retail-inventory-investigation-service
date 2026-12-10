# Retail Inventory Investigation Service

A Java service for recording inventory discrepancies so associates can investigate them. Independent portfolio project; not an official Walmart application. The retail analytics platform identifies discrepancies; this separate service preserves evidence for a human workflow.

## Implemented

- Java 21 / Spring Boot 4.2.0 HTTP API, PostgreSQL persistence and Flyway versioned migrations.
- Create, retrieve and filter investigations with bounded pagination.
- Database-enforced protection against duplicate source reconciliations, including concurrent submissions.
- Input validation, structured error responses and health probes.
- Maven Wrapper and GitHub Actions compilation, integration tests and JAR packaging.

Assignments, comments, resolution, authentication, application container packaging and cloud deployment are not implemented. CI is implemented; continuous deployment is planned.

## Run locally

Install JDK 21 and Docker Desktop, and start Docker. First execution downloads dependencies and the PostgreSQL image. No separate Maven installation is needed.

PowerShell:

```powershell
# Choose a local development password; do not commit it.
$env:DB_PASSWORD = 'replace-with-your-local-password'
docker compose up -d --wait
.\mvnw.cmd spring-boot:run
```

The database listens on localhost:5433 and persists in a Docker volume. The application defaults to localhost:8080. It intentionally binds to loopback because authentication is not yet implemented. PORT and SERVER_ADDRESS override the HTTP configuration. DB_URL, DB_USER and DB_PASSWORD configure PostgreSQL; the defaults for URL and user match compose.yaml. DB_PASSWORD is required for local application startup.

Use Ctrl+C to stop Java and `docker compose stop` to stop PostgreSQL while retaining data. Migrations run on startup; unavailable PostgreSQL prevents successful startup. Flyway clean is disabled. Existing migrations should remain unchanged after release; schema changes need new versioned files.

## Create and query an investigation

```powershell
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

$created = Invoke-RestMethod -Method Post -Uri 'http://localhost:8080/investigations' -ContentType 'application/json' -Body $body
Invoke-RestMethod "http://localhost:8080/investigations/$($created.id)"
Invoke-RestMethod 'http://localhost:8080/investigations?storeId=ST-0001&sku=SKU-00001&status=OPEN&page=0&size=20'
```

POST returns 201 with a Location header, generated UUID, OPEN status and database creation timestamp. Variance is counted minus expected: 89 - 92 = -3. Positive variance represents an overage. Equal counts are rejected because there is no discrepancy.

The source must supply the expected quantity from before reconciliation. Replacing 92 with the corrected balance of 89 would erase the evidence. This service does not connect to the analytics pipeline yet, verify store/SKU membership, adjust inventory, identify theft or calculate priority. Priority is supplied by the caller (LOW, MEDIUM or HIGH).

Identifiers accept letters, numbers, underscores and hyphens. Source system, store and SKU have a 64-character limit; run and reconciliation IDs have a 100-character limit. Quantities are required integers from 0 through 1,000,000,000. Description is required, nonblank and at most 2,000 characters. observedAt requires a timestamp with an offset; future timestamps are permitted for synthetic scenarios. Unknown JSON fields are rejected, including attempts to set status.

The unique key is (sourceSystem, sourceRunId, reconciliationId). Repeating it returns 409; it does not silently overwrite evidence or return an earlier successful response. Reusing a reconciliation ID in a different run is allowed. This is duplicate protection, not a complete idempotency-key protocol.

GET filters are optional exact matches. Results sort by creation time and UUID descending. Page starts at zero (maximum 100,000); size defaults to 20 and ranges from 1 to 100. Responses contain items, page, size and hasNext, with no total count. Offset pagination can shift during concurrent inserts; cursor pagination would be a future improvement. IN_PROGRESS and RESOLVED are recognized filter values but no transitions exist yet.

| Outcome | HTTP status |
| --- | --- |
| Created | 201 |
| Retrieved or searched | 200 |
| Invalid input or equal counts | 400 |
| Investigation ID not found | 404 |
| Duplicate source reconciliation | 409 |
| Database operation failure handled by the API | 503 |

Errors use ProblemDetail responses without SQL or driver exception details. A database failure does not trigger automatic data repair or request replay. After an ambiguous network failure, check the source key through your records before retrying; a retry may receive 409 because the first request committed.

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

On macOS/Linux use `./mvnw`. Tests start their own disposable PostgreSQL container; they do not use the Compose database. Docker is required; tests are not silently skipped when it is unavailable.

Local verification on December 10, 2026: **33 tests passed, zero failures/errors/skips**. Coverage includes HTTP health endpoints, migration application, create/read persistence checked through a separate database connection, invalid payloads, duplicate and concurrent submissions, overages, search pagination and direct database constraint enforcement. These checks do not establish production load capacity, authentication security or database-outage recovery behavior.

After verification, the executable JAR is `target/retail-inventory-investigation-service-0.0.1-SNAPSHOT.jar`. Run it with `java -jar` and the same database environment settings.

- `/actuator/health`: aggregate health; internal details hidden.
- `/actuator/health/liveness`: application liveness, independent of database health.
- `/actuator/health/readiness`: application readiness plus database health.

The root URL has no webpage. Database readiness is a point-in-time health signal, not a guarantee that a later business operation succeeds.

## Next increments

1. Assignment, comments, permitted status transitions and transactional audit history.
2. Authentication, authorization and concurrent-update handling.
3. Application container, cloud staging, secret management and deployment checks.
4. Failure demonstrations, release and rollback evidence.

Do not expose this unauthenticated increment publicly. Do not commit passwords, local environment files, generated builds or customer data. Work in focused branches and pull requests; dependency updates require review and passing tests.
