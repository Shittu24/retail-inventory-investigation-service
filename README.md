# Retail Inventory Investigation Service

Java service foundation for a portfolio application that will track inventory discrepancy investigations from assignment to resolution. Independent project; not an official Walmart application.

## Implemented in the initial increment

- Java 21 and Spring Boot 4.2.0 application with embedded HTTP server.
- Maven Wrapper: no separate Maven installation required.
- Health, liveness and readiness endpoints; internal health details are hidden.
- Graceful shutdown and configurable HTTP port.
- HTTP tests for health probes and non-exposure of diagnostic endpoints.
- GitHub Actions compilation, tests and executable JAR packaging on pushes to main and pull requests.
- Dependency-update configuration for Maven and GitHub Actions.

There is no investigation API, database, authentication, Docker image or cloud deployment yet. CI is implemented; continuous deployment is planned. Readiness currently reflects application availability, not database or business-workflow readiness.

## Run locally

Install JDK 21 and ensure `java -version` reports it. Set `JAVA_HOME` if the wrapper cannot find Java. The first build needs internet access to download Maven and dependencies.

Windows PowerShell:

```powershell
.\mvnw.cmd --batch-mode --no-transfer-progress verify
.\mvnw.cmd spring-boot:run
```

macOS/Linux:

```sh
./mvnw --batch-mode --no-transfer-progress verify
./mvnw spring-boot:run
```

Visit `http://localhost:8080/actuator/health`; expect HTTP 200 with `status: UP` (the aggregate response may also list probe groups).
Liveness and readiness are available at `/actuator/health/liveness` and `/actuator/health/readiness`.
The root URL has no page; a 404 there is expected.

Run the packaged application after verification:

```powershell
java -jar target/retail-inventory-investigation-service-0.0.1-SNAPSHOT.jar
```

Set `PORT` to change the default 8080. Use Ctrl+C to stop the process. No cloud secrets or database configuration are needed for this foundation.

## Design direction

The existing retail analytics platform identifies discrepancies. This service will manage the human investigation: who owns it, what they found, and how it was resolved. Inventory discrepancy evidence and technical system incidents are different concepts.

Start with a single modular service and PostgreSQL. Planned rules include unique investigations for a source reconciliation, permitted status transitions, role checks, optimistic locking, and transactional audit history. Avoid splitting into microservices without an operational reason.

## Incremental roadmap - not yet implemented

1. PostgreSQL persistence, Flyway migrations and create/search investigation endpoints.
2. Assignments, comments, status transitions and immutable audit history.
3. Authentication, authorization, duplicate-request protection and concurrent-update handling.
4. Container packaging, one cloud staging environment, secrets and deployment smoke checks.
5. Release/rollback evidence and failure demonstrations.

## Repository workflow

The first foundation commit initializes main. Subsequent features should use focused branches and pull requests. Make commits for working increments with meaningful tests. CI uses read-only repository permissions, pinned action revisions, and Java 21. Dependabot proposes dependency updates; updates still need review and passing tests.

Do not commit credentials, local environment files, generated builds or retail customer data. Business data integration will use a documented, validated contract in a later increment.

## References

- Spring Initializr: https://start.spring.io/
- Spring Boot Actuator: https://docs.spring.io/spring-boot/reference/actuator/endpoints.html
- Maven Wrapper: https://maven.apache.org/wrapper/
