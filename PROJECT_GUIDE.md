# Retail Inventory Investigation Service: explanation and interview guide

## The story in one minute

“I built a Java and Spring Boot service that turns a retail inventory discrepancy into an accountable investigation. If the system expects 92 units but a person counts 89, the service preserves both numbers, records a variance of minus three, and lets a manager assign someone to investigate. The associate can add notes and resolve the investigation, with a history of who did what.

“The engineering work was about protecting that workflow: database constraints prevent duplicate source records, transactions keep status and history consistent, and permissions restrict associates to their assignments. Resolution also creates a durable notification event. A separate worker handles it asynchronously, with retry and duplicate protection.

“I tested failure scenarios, measured and indexed a slow query, ran two API instances behind Nginx, and verified a temporary AWS deployment created and destroyed with Terraform. It is a portfolio demonstration using synthetic evidence, not a deployed retail production system.”

## Problem, scope and architecture

The original analytics project identifies inventory differences. This separate service handles the human follow-up: who owns a discrepancy, what was checked, and whether the investigation is complete. There is currently **no automatic connection to the original analytics pipeline**; a client submits the evidence through the API. The service neither changes inventory balances nor determines whether theft occurred. Priority is supplied by the caller, not predicted by a model.

```mermaid
flowchart LR
    C[Manager or associate client] --> N[Nginx]
    N --> A[Spring Boot API 1]
    N --> B[Spring Boot API 2]
    A --> P[(PostgreSQL: investigations, history, sessions, outbox)]
    B --> P
    A -->|Outbox publisher| Q[RabbitMQ]
    B -->|Outbox publisher| Q
    Q --> W[Worker: same application artifact, non-web mode]
    W -->|Unique receipt per event| P
```

The worker runs separately but shares the database and JAR. Describe this as a service with an asynchronous worker, not independently owned microservices. Two API containers demonstrate routing and one-instance failure recovery. The database, proxy, broker and cloud host remain single points of failure.

## Follow one request

1. The client submits expected quantity 92 and counted quantity 89. **Variance = counted − expected = −3.** Using a corrected expected balance of 89 would hide the discrepancy.
2. Spring Security authenticates the caller; validation checks the payload. The database enforces uniqueness of `(sourceSystem, sourceRunId, reconciliationId)`. A repeat returns 409, not a silent overwrite.
3. A manager assigns an associate. The permitted sequence is `OPEN → IN_PROGRESS → RESOLVED`; starting requires an assignment. Resolved investigations cannot be changed through the workflow.
4. Workflow changes lock the investigation row before checking ownership and status. This prevents a reassignment from racing with an old assignee's update. Status and history commit in one transaction.
5. Resolution inserts an outbox event in that same transaction. Either status, history and event all commit, or they all roll back. The request does not need a working broker to finish.
6. A publisher later sends the event ID to RabbitMQ and records broker confirmation. The worker records a receipt, then the listener returns so the message can be acknowledged. The receipt simulates a notification; no email or SMS is sent.

## Decisions you should be able to defend

| Choice | Why it fits | Alternative and tradeoff |
|---|---|---|
| Java 21 and Spring Boot | Clear controllers, services, validation, transactions and security support | A smaller framework can reduce framework machinery but needs more integration work |
| PostgreSQL and explicit JdbcClient SQL | Transactions, unique constraints and row locks protect the workflow; SQL stays visible to a learner | JPA can reduce mapping code, but generated queries and loading behavior need attention |
| Flyway | Versioned schema changes make setup repeatable | Manual SQL is simple initially but environments can drift |
| HTTP Basic, BCrypt and role/ownership checks | A small, understandable security implementation | An OAuth2/OIDC identity provider is a better next step for real users; JWT is not implemented |
| PostgreSQL-backed CSRF sessions | A token obtained through API 1 can be used through API 2 | Sticky sessions reduce sharing needs but tie clients to one instance; Redis would add infrastructure |
| Nginx and two API instances | Demonstrates request distribution and failover reads | A managed load balancer is appropriate for multi-host cloud operation but adds cost and setup |
| RabbitMQ and transactional outbox | Separates notification availability from the resolution request | Direct synchronous sending couples the request to the broker; Kafka suits different log/replay workloads |
| Docker Compose | Reproducible local dependencies and disposable acceptance stacks | Kubernetes adds capabilities and operational complexity this demo does not require |
| Logs, Micrometer metrics, optional Zipkin tracing | Request IDs explain one request; metrics show trends; traces connect instrumented operations | Logs alone are harder to use for latency distributions and cross-component timing |
| Terraform, ECR, EC2 and Systems Manager | Repeatable temporary infrastructure, image deployment and remote verification without inbound ports | Managed application/database services would reduce some operations but change cost and architecture |
| No Redis business-data cache | Measurements did not establish a repeated expensive read bottleneck after indexing | Caching adds invalidation and stale-data risks, particularly around ownership changes |

Authentication answers “who are you?” Authorization answers “may you access this investigation?” Basic credentials are checked on every request. The CSRF session cookie is **not** a login token. CSRF remains enabled because browsers may automatically resend Basic credentials. Account passwords are BCrypt-hashed at startup, but original environment values are still accessible to a host administrator. Three configured accounts are not a production identity system. Public exposure would require HTTPS and further hardening; the demo uses loopback access and Systems Manager.

## What happens when things fail?

| Failure | Implemented behavior | What is not automatic |
|---|---|---|
| Duplicate create | Database uniqueness rejects it with 409 | No full idempotency-key protocol that returns the original success |
| Two conflicting workflow updates | Row locking serializes the change; state and ownership are checked after the lock | No general distributed transaction system |
| PostgreSQL outage | Readiness fails; liveness can remain healthy; requests can fail | No database repair, replication failover or automatic replay of user writes |
| One API stops | Nginx can serve reads through the remaining healthy instance | No protection against losing the shared host/database/proxy; unsafe writes are not blindly retried |
| RabbitMQ outage | Resolution still commits; its outbox event stays pending and is retried with bounded delay | A pending event is not a completed notification; operators still need to inspect backlog |
| Publisher crashes after sending | The event can be delivered again | No exactly-once transport guarantee |
| Duplicate delivery | Unique event ID allows only one database receipt | A real email provider would need its own idempotency design |
| Repeated worker failure | Initial attempt plus two retries, then dead-letter handling | No automatic diagnosis or replay of poison messages; a single classic broker is not loss-proof HA |
| AWS status request times out | Bounded retries for transient read-only observations | Mutations are not blindly repeated after an uncertain response |
| Cleanup loses credentials or is interrupted | Runner attempts cleanup in `finally`; EC2 has a termination timer | The timer does not delete networking, IAM or ECR; state and account must be checked |

Broker confirmation means the message was accepted and routed; a worker receipt means this simulated side effect completed. This distinction is central to the design. The outbox publisher holds a database row lock while waiting for confirmation: understandable and bounded, but a throughput/connection-use tradeoff.

## What was actually measured and verified?

These are **historical, recorded results**, not measurements rerun simply by reading this guide:

- A warm local SQL benchmark used 200,000 rows, with 2,000 older records owned by the selected associate. Across seven samples per variant, median execution time fell from **76.114 ms to 0.114 ms** after a composite ownership/sort index. This is a specific SQL workload, not a claim that the entire application became that much faster. See `evidence/database-benchmark.json`.
- A small local HTTP benchmark ran 60 operations at each of 1, 4 and 8 concurrent clients: 48 searches and 12 creates per phase. All 180 operations succeeded. At eight clients it recorded approximately **22.56 operations/second** and **526 ms p95**. This does not demonstrate thousands of users or production capacity. See `evidence/http-load.json`.
- The implementation had 53 passing Java tests. Integration checks exercised protected metrics and traces, cross-instance CSRF, API stop/rejoin, broker outage recovery, worker downtime, duplicate delivery and poison messages. Three additional Python tests check AWS retry boundaries.
- The final temporary AWS run passed authentication, ownership denial, two-instance routing, resolution with preserved variance, notification receipt and metrics checks. Infrastructure was destroyed and independently checked. Earlier failures are retained rather than hidden. See `evidence/aws-demo.json` and the attempt files.

**CI versus deployment:** GitHub Actions compiles, tests, builds the container and runs local acceptance scenarios. AWS deployment is a manually invoked Python/Terraform workflow. GitHub Actions does not automatically deploy to AWS. No AWS environment needs to run for an interview.

## Five-minute local demonstration

You can now demonstrate through the browser instead of the terminal: run `python scripts/local_workspace.py start`, open its printed URL, and use the generated manager credentials in the printed login file. Show the same sequence below using **New investigation**, the record's workflow controls, **Activity history**, and **Notification activity**. Sign in as an associate to demonstrate ownership restrictions. The launcher keeps local data between runs; `python scripts/local_workspace.py stop` stops it. It does not use AWS.

The browser is deliberately plain HTML/CSS/JavaScript, served by the same Spring Boot application. Same-origin requests avoid a separate frontend server and CORS setup. Role-aware buttons improve usability; server-side checks still provide security. Credentials stay in page memory rather than localStorage, and each write obtains a fresh CSRF token. A failed response does not trigger an automatic write retry, because the server might already have committed it. Future improvements could include an identity provider, accessibility auditing and richer search, rather than adding a framework without a need.

Before the call, start Docker Desktop and run these commands from the repository. Startup and image building are outside the five minutes:

```powershell
docker build -t retail-investigation-service:local .
python scripts/interview_demo.py
```

The script generates temporary passwords, starts a uniquely named local stack, and pauses between stages. It prints real API results without exposing passwords. Press Enter to continue. After the last stage, press Enter again to let it clean up. `Ctrl+C` also enters its cleanup block; forcibly killing the process can prevent cleanup. Do not close the terminal during teardown. It does not touch your normal Compose project's data or call AWS.

For an unattended rehearsal: `python scripts/interview_demo.py --auto`. A successful run writes `evidence/interview-demo.json`.

| Time | Show and say |
|---|---|
| 0:00–0:45 | State the business problem. “A discrepancy needs an owner and an investigation, not just a dashboard number.” |
| 0:45–1:30 | Create 92 expected versus 89 counted. “I preserve the original evidence; minus three does not prove theft.” |
| 1:30–2:15 | Assign the associate and show another associate receiving 403. “Authorization is enforced on the server.” |
| 2:15–3:00 | Start, comment and resolve. “The workflow closes, but the original counts remain.” |
| 3:00–3:45 | Read the history. “These actor names came from authenticated users; updates and history are transactional.” |
| 3:45–4:30 | Show the receipt. “The worker completed a simulated notification. The outbox prevents a broker outage from losing the intent.” |
| 4:30–5:00 | Explain one measured result and one limitation. “I indexed a measured query; I did not add Redis without evidence. The cloud demo was one host, not production HA.” |

## Resume wording

**Retail Inventory Investigation Service — Java, Spring Boot, PostgreSQL, RabbitMQ, Docker, AWS, Terraform**

Choose three or four bullets that you can explain comfortably:

- Built a Java/Spring Boot inventory investigation API with role- and ownership-based access, transactional workflow history, and database-enforced duplicate protection.
- Implemented a transactional outbox and RabbitMQ worker with publisher confirmations, retries, dead-letter handling and idempotent notification receipts; verified recovery from broker outages and duplicate delivery.
- Optimized an ownership-filtered PostgreSQL query using a composite index, reducing median execution time from 76.114 ms to 0.114 ms in a controlled 200,000-row local benchmark.
- Automated build and integration checks with GitHub Actions; verified a temporary Terraform-managed AWS deployment using EC2, ECR and Systems Manager, then destroyed and checked its resources.
- Built a responsive HTML/CSS/JavaScript workspace for investigation entry, assignment, resolution and notification tracking; verified role-specific workflows and failure states with real-browser acceptance tests.

Do not claim real retail savings, production users, exactly-once messaging, automatic cloud CD, JWT authentication, real email delivery or millions of requests. Replace “I wrote every line” with an honest explanation of how you used development assistance, reviewed the code, tested it and learned the decisions.

## Practice follow-up questions

Answer aloud before reading each suggested answer. Aim for 30–60 seconds: decision, reason, failure case, limitation.

1. **Why save 92 instead of replacing it with 89?** The original expected quantity is evidence. Replacing it makes the shortage disappear from the record. Resolving an investigation is separate from changing inventory.
2. **Why not check duplicates in Java only?** Two requests can pass an application check concurrently. The database unique constraint is the final authority; the application translates the conflict into 409.
3. **Why lock the row before checking ownership?** Ownership might change while a request is running. Checking after acquiring the lock prevents an old assignee from updating based on stale ownership.
4. **Why not publish directly during resolution?** A database commit and a broker send can fail independently. Saving the outbox event with the status/history gives one atomic local transaction; sending happens later.
5. **Is delivery exactly once?** No. A crash after broker confirmation but before recording publication can cause another send. The worker's unique receipt prevents duplicate database effects.
6. **Why Basic instead of JWT?** Basic kept this small learning implementation understandable. JWT is a token format, not automatic security. Real users would justify an identity provider and a deliberate session/token lifecycle.
7. **Why do you need shared sessions if Basic is used?** Authentication still uses credentials on every request, but CSRF needs session state. Shared storage lets a token work when Nginx routes the next request to another API.
8. **Why no Redis?** The measured SQL problem was addressed by indexing. I had no evidence that another cache would justify its invalidation, authorization and outage complexity.
9. **What does your performance result prove?** The index helped a specific warm, skewed SQL benchmark. It does not prove equivalent end-to-end improvement or production scalability.
10. **What did the AWS demo prove?** The image and dependencies worked on AWS, the acceptance scenario passed, and infrastructure could be created and destroyed. It did not prove multi-host HA or production readiness.
11. **What went wrong during deployment?** Image lookup selected a provenance manifest, a root health check created a RabbitMQ cookie ownership problem, test input violated an identifier contract, and temporary credentials expired during cleanup. I corrected each issue, retained evidence, and verified deletion instead of assuming cleanup worked.
12. **What would you improve next?** For real users, prioritize identity management and HTTPS. For operational durability, add backups, restore tests and alerting. For scale, measure representative load before introducing managed HA, caching or more services. Integrate the analytics source through an explicit, versioned contract when needed.

For networking, stop after the one-minute story and invite questions. For a technical interview, follow the interviewer into one decision rather than listing every tool. If you do not know an answer, state what is implemented, what you have not measured, and how you would investigate it.
