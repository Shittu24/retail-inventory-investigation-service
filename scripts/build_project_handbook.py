"""Build the shareable project handbook. No credentials or live data are read.

Run: python scripts/build_project_handbook.py
Dependency: reportlab. The PDF describes the verified implementation baseline,
not a fresh application test run. Re-review claims when implementation changes.
"""

from pathlib import Path
import html
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle, Flowable, KeepTogether

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/pdf/retail-investigation-project-handbook.pdf"
INK = colors.HexColor("#243f36")
GREEN = colors.HexColor("#254d3f")
MUTED = colors.HexColor("#66756a")
PALE = colors.HexColor("#eef3e8")
LINE = colors.HexColor("#dce4d7")
WIDTH = A4[0] - 96
TOTAL_PAGES = 17

STYLES = {
    "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=13.7, textColor=INK, spaceAfter=7),
    "small": ParagraphStyle("small", fontName="Helvetica", fontSize=9, leading=12.5, textColor=MUTED, spaceAfter=7),
    "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=25, leading=29, textColor=GREEN, spaceAfter=12),
    "sub": ParagraphStyle("sub", fontName="Helvetica-Bold", fontSize=11.5, leading=14, textColor=GREEN, spaceBefore=8, spaceAfter=4),
    "kicker": ParagraphStyle("kicker", fontName="Helvetica-Bold", fontSize=9, leading=12, textColor=MUTED, spaceAfter=7),
    "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=9, leading=12, textColor=INK),
    "code": ParagraphStyle("code", fontName="Courier", fontSize=9, leading=13, textColor=GREEN, spaceAfter=7),
}


def paragraph(text, style="body"):
    safe = html.escape(text).replace("\n", "<br/>")
    safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", safe)
    safe = re.sub(r"`(.+?)`", r'<font name="Courier">\1</font>', safe)
    return Paragraph(safe, STYLES[style])


STORY = []


def page(number, title, subtitle):
    if number > 1:
        STORY.append(PageBreak())
    STORY.extend([paragraph(f"{number:02d} / ENGINEERING & INTERVIEW PREPARATION", "kicker"),
                  paragraph(title, "title"), paragraph(subtitle, "small"), Spacer(1, 8)])


def section(title, text):
    STORY.append(KeepTogether([paragraph(title, "sub"), paragraph(text)]))


def p(text):
    STORY.append(paragraph(text))


def callout(title, text):
    box = Table([[paragraph(title, "sub")], [paragraph(text)]], colWidths=[WIDTH - 26])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE),
                            ("LEFTPADDING", (0, 0), (-1, -1), 13), ("RIGHTPADDING", (0, 0), (-1, -1), 13),
                            ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, -1), (-1, -1), 7)]))
    STORY.extend([Spacer(1, 5), box, Spacer(1, 9)])


def table(headers, rows, widths):
    data = [[paragraph("**" + label + "**", "cell") for label in headers]]
    data.extend([[paragraph(cell, "cell") for cell in row] for row in rows])
    block = Table(data, colWidths=[WIDTH * size for size in widths], repeatRows=1, hAlign="LEFT")
    block.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), PALE),
                              ("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LINEBELOW", (0, 0), (-1, -1), .4, LINE),
                              ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                              ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    STORY.extend([block, Spacer(1, 10)])


class Architecture(Flowable):
    """Vector diagram remains sharp when enlarged in a presentation."""

    def __init__(self):
        super().__init__()
        self.width, self.height = WIDTH, 224

    def draw(self):
        c = self.canv
        offset = (WIDTH - 440) / 2
        c.translate(offset, 0)

        def box(x, y, w, title, detail):
            c.setFillColor(PALE)
            c.setStrokeColor(LINE)
            c.roundRect(x, y, w, 49, 6, fill=1, stroke=1)
            c.setFillColor(GREEN)
            c.setFont("Helvetica-Bold", 10)
            c.drawCentredString(x + w / 2, y + 29, title)
            c.setFont("Helvetica", 8.5)
            c.drawCentredString(x + w / 2, y + 14, detail)

        def arrow(points):
            c.setStrokeColor(GREEN)
            c.setLineWidth(1.1)
            path = c.beginPath()
            path.moveTo(*points[0])
            for point in points[1:]:
                path.lineTo(*point)
            c.drawPath(path)
            x, y = points[-1]
            px, py = points[-2]
            if x > px: wings = [(x - 5, y + 3), (x - 5, y - 3)]
            elif x < px: wings = [(x + 5, y + 3), (x + 5, y - 3)]
            elif y > py: wings = [(x - 3, y - 5), (x + 3, y - 5)]
            else: wings = [(x - 3, y + 5), (x + 3, y + 5)]
            for wx, wy in wings:
                c.line(x, y, wx, wy)

        box(0, 155, 110, "Browser", "HTML / CSS / JS")
        box(155, 155, 110, "Nginx", "Routes requests")
        box(310, 155, 130, "API 1 + API 2", "Same Spring Boot app")
        box(310, 52, 130, "PostgreSQL", "Evidence + history + outbox")
        box(155, 52, 110, "RabbitMQ", "Durable work queue")
        box(0, 52, 110, "Worker", "Records one receipt")
        arrow([(110, 180), (155, 180)])
        arrow([(265, 180), (310, 180)])
        arrow([(375, 155), (375, 101)])
        arrow([(330, 155), (330, 125), (210, 125), (210, 101)])
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 8.5)
        c.drawString(230, 132, "Outbox publisher")
        arrow([(155, 77), (110, 77)])
        arrow([(55, 52), (55, 23), (375, 23), (375, 52)])
        c.drawCentredString(210, 7, "Worker writes an idempotent receipt to PostgreSQL")


page(1, "Know the project.\nExplain the engineering.", "Retail Inventory Investigation Service | Stockroom browser workspace | Baseline: commit 9180938")
p("This guide covers the Java service and its browser frontend. The original retail analytics platform supplies the business context, but its Python/data-science internals are outside this handbook. No passwords or live customer data are included.")
section("The problem in ordinary language", "A count discrepancy is only the start of the work. Someone must own it, investigate it, record what they found, and close the case. This project turns an inventory difference into that accountable workflow.")
callout("Your one-minute explanation", '"I built a Java and Spring Boot service for retail inventory investigations. If the system expects 92 units but a person counts 89, it preserves both numbers and records the shortage. A manager assigns an associate, who can document the follow-up and resolve the case.\n\nThe engineering work protects that process: database constraints prevent duplicate counts, transactions keep changes and history consistent, and permissions restrict access. A transactional outbox lets a separate worker process notifications even if the broker was temporarily unavailable. I added a plain JavaScript interface, tested failure scenarios, measured a slow query, and verified a temporary AWS deployment that was then destroyed."')
table(["Read this part", "What you should be able to explain"], [
    ("Pages 2-3", "The evidence, source reference, scope and architecture."),
    ("Pages 4-8", "How requests, security, the browser and notifications work; what fails."),
    ("Pages 9-11", "What was measured, how deployment works, and how to demonstrate it."),
    ("Pages 12-14", "Interview answers, resume wording and a practice routine.")], [.26, .74])
p("**The central distinction:** this service manages investigations. It does not automatically adjust inventory, prove theft, forecast demand or determine shrink risk.")

page(2, "The evidence and the source reference", "A small, concrete example makes the rest of the architecture easier to understand.")
table(["Event", "Recorded balance", "Physical stock"], [
    ("Start with 100 units", "100", "100"), ("Sell 8 units", "92", "92"),
    ("3 units disappear without a recorded sale", "92", "89"), ("An associate counts the stock", "Expected: 92", "Counted: 89")], [.56, .22, .22])
p("**Variance = counted quantity - expected quantity = 89 - 92 = -3.** A negative result is a shortage; a positive result is an overage. Equal counts are rejected because there is no discrepancy to investigate. The cause of the difference is not established by this arithmetic.")
section("Why preserve the original expected quantity?", "If another system corrects its balance to 89 and you submit that corrected value as the expectation, the comparison becomes 89 against 89. You have erased the evidence of the missing three units. Submit the expectation from before reconciliation. The service preserves that evidence even after resolution.")
table(["Source field", "Meaning", "Example"], [
    ("Source system", "Where the original count came from", "retail-simulator"),
    ("Source run ID", "The batch or execution that produced it", "pilot-120-days"),
    ("Reconciliation ID", "The particular count in that run", "count-001")], [.25, .45, .30])
p("The three source fields form a database unique key. Submitting the same combination again returns HTTP 409. The same product can have a later investigation from a different count. This is duplicate protection, not a full idempotency protocol that replays the original successful response.")
section("Other important fields", "Store ID and SKU identify the subject. observedAt records when the count happened; createdAt records when this service saved it. Priority is supplied by the caller as LOW, MEDIUM or HIGH. The current service does not verify store/SKU membership against a product catalog.")
callout("Interview answer", '"A source reference is the address of the original evidence. It lets me trace an investigation back to one count and prevent that same count from creating duplicate cases."')

page(3, "How the pieces fit together", "One application artifact, two API processes, a separate worker and shared infrastructure.")
STORY.append(Architecture())
section("What each part does", "The browser presents the workflow. Nginx distributes requests between two copies of the API. Spring Boot validates requests and applies business rules. PostgreSQL stores investigations, workflow history, shared CSRF sessions, outbox events and notification receipts. RabbitMQ holds work for the non-web worker.")
section("Why these tools fit", "Java 21 and Spring Boot supply validation, security and transaction support. PostgreSQL fits relational evidence and transactional changes. Docker Compose packages the local dependencies consistently. Nginx provides simple routing. Kubernetes or a managed load balancer would add operational choices this small demonstration does not require.")
section("How this extends the retail platform", "The original analytics project detects discrepancies. This service handles human follow-up. A local Phase 1 importer now validates count exports and submits shortages through the API. Manual entry remains available. Phase 2 predictions now enrich matching Phase 2 counts, separately from Phase 1 evidence. Scheduling remains manual; see pages 15-16 for the integration contracts.")
section("Why this is not a microservices claim", "The API and worker share the same JAR, database and schema. They can run in separate processes, but their releases and data ownership are coupled. Calling this a service with an asynchronous worker is accurate. Independently owned microservices would require clearer contracts and separate operational boundaries.")
callout("Two instances are not full high availability", "Stopping one API was tested, and reads continued through the other. Losing the shared database, proxy, broker or single AWS host is a different failure. The demonstration did not implement multi-host or multi-AZ resilience.")

page(4, "Walk through a request in Java", "Use this sequence when an interviewer asks what happens after someone clicks Resolve.")
table(["Layer", "Responsibility", "Code to recognize"], [
    ("Security", "Authenticate the request and enforce access", "SecurityConfiguration; InvestigationAccess"),
    ("Controller", "Map an HTTP request and validate its body", "InvestigationController; WorkflowController"),
    ("Service", "Apply workflow and transactional rules", "InvestigationService; WorkflowService"),
    ("Repository", "Execute parameterized SQL against PostgreSQL", "InvestigationRepository; WorkflowRepository"),
    ("Database", "Enforce constraints and commit durable changes", "Flyway migrations V1-V5")], [.18, .40, .42])
section("1. Authentication and validation", "The browser sends Basic credentials, a fresh CSRF token and the request body. Spring Security establishes the authenticated caller. Request records use validation constraints for identifiers, quantities and required text. Unknown JSON fields are rejected. Validation prevents malformed input; it cannot establish that a physical count is truthful.")
section("2. Lock, check, change", "WorkflowService acquires a row lock before checking current ownership and state. An OPEN case must be assigned before it can start. Only an IN_PROGRESS case can resolve. A resolved case cannot be changed through the workflow. A manager can manage all cases; associates are limited to their own assignments.")
section("3. Commit one coherent result", "Resolution updates the status, adds a history entry and inserts an outbox event within one @Transactional service call. If that transaction fails, all three roll back. The actor comes from the authenticated identity, not a name supplied in the JSON body.")
section("The Spring ideas in plain language", "A bean is an object managed by Spring. Constructor injection supplies a class with its dependencies instead of making it construct them. @RestController exposes HTTP methods; @Service holds business behavior. @Transactional establishes the database transaction around a service operation. It does not make a database and a message broker one atomic system.")
p("**Why explicit SQL?** JdbcClient keeps queries and locks visible. JPA could reduce mapping code, but generated SQL and loading behavior would still require understanding. Flyway makes schema changes versioned and repeatable; released migrations should not be casually rewritten.")

page(5, "Authentication, permissions and CSRF", "These solve different problems. Keep the explanations separate.")
table(["Concept", "Question it answers", "Implementation"], [
    ("Authentication", "Who is making this request?", "HTTP Basic; configured users; BCrypt password hashes at startup"),
    ("Authorization", "May this user perform this action?", "Manager role plus investigation ownership checks"),
    ("CSRF protection", "Is a browser write accompanied by the expected token?", "Session token obtained before writes; shared JDBC session storage")], [.23, .33, .44])
section("There is no JWT implementation", "Basic sends an encoded username/password pair on requests. Base64 is encoding, not encryption. HTTPS is needed before public exposure. BCrypt is a one-way password hash used for verification; it does not encrypt network traffic. The three configured users are a learning setup, not a registration, password-reset or identity-provider system.")
section("Why ownership matters", "A manager can create and assign investigations. An associate can work only on assigned cases. Search applies the ownership filter in SQL before pagination, so another associate's cases do not leak into results. Changing a hidden button in the browser cannot bypass the server's checks.")
section("Why Basic still needs CSRF protection", "Browsers can automatically resend Basic credentials. A malicious site should not be able to cause an authenticated state-changing request without the required CSRF token. The browser fetches a fresh token before every write and retains the same-origin session cookie. The cookie is not a login token; Basic credentials are still checked on each request.")
section("Why sessions are shared", "Nginx may send the token request to API 1 and the write to API 2. PostgreSQL-backed sessions let both use the same CSRF state. Sticky sessions would couple a client to one instance. Redis could hold sessions too, but would add another dependency for this small project.")
callout("Honest limitation", "Original account passwords remain in process environment/configuration even though the user directory hashes them. A host administrator can inspect them. The frontend clears its in-memory credentials on sign-out; it does not revoke passwords or perform an identity-provider logout.")

page(6, "The HTML, CSS and JavaScript frontend", "The browser is a client of the real API, not a substitute for business rules.")
section("Why plain JavaScript?", "The interface has a manageable number of forms and views. Plain HTML/CSS/JavaScript makes the request flow easy to inspect and avoids a separate frontend build or server. Spring Boot serves the assets from src/main/resources/static. Same-origin calls avoid introducing cross-origin configuration for this deployment.")
table(["File or endpoint", "What it does"], [
    ("index.html", "Defines sign-in, queue, creation form, detail dialog and activity views."),
    ("styles.css", "Provides the responsive layout, visual hierarchy and mobile presentation."),
    ("app.js", "Coordinates requests, view state, forms, errors and safe text rendering."),
    ("GET /api/me", "Returns the authenticated username and role; it never supplies a password.")], [.26, .74])
section("What happens when a form is submitted?", "JavaScript reads the fields, performs useful early checks and requests a fresh CSRF token. It sends JSON to the existing endpoint, then refreshes the record or queue. Client-side validation helps the user; the server validates again. Buttons reflect the role returned by /api/me, but authorization is still enforced on the server.")
section("Handling data safely and honestly", "Credentials are held in page memory, not localStorage or sessionStorage. Reloading requires sign-in again. Notes and history are inserted as text, not HTML, so a submitted HTML-like note does not execute. If a read fails, the queue reports unavailability rather than pretending old data is current. A failed write response is not automatically retried: the server may already have committed it.")
section("What the counters and activity mean", "The queue counters describe the current page, not the full database. Source fields are real reference identifiers; Fill sample values is an explicit testing convenience. Notification activity shows the latest 50 events and receipts. Broker confirmation and a worker receipt are separate milestones; no email or SMS is sent.")
callout("Know the scope of the browser tests", "Chromium checks covered the workflow, roles, invalid input, filters, an interrupted read, inert HTML-like notes, reload sign-in and mobile overflow. Screenshots were inspected. This is not a claim of complete cross-browser support or a formal accessibility audit.")

page(7, "Reliable notifications: the outbox", "Think of the outbox as a durable to-do list stored beside the investigation.")
callout("One database transaction", "RESOLVED status + history entry + outbox event\n\nAll three commit together, or all three roll back. The user's resolution request does not contact RabbitMQ.")
section("Why not just save, then send?", "If the database saves successfully but sending fails, the case could be resolved with no remaining record that notification was needed. Reversing the order creates a different risk: a notification could be sent even though the database update fails. The outbox records the intent reliably within the local database transaction.")
section("The publisher's job", "It selects an eligible event using FOR UPDATE SKIP LOCKED, so two publishers can claim different rows without waiting on each other's selected row. It sends a persistent message containing the event UUID, waits for broker confirmation, checks that the message was routed, then marks the event published. Failures remain pending with retry delay capped at 60 seconds.")
section("The worker's job", "The listener validates the event identifier and calls a transactional recorder. The recorder inserts a receipt with a unique event ID. Repeating the same event cannot create a second receipt. After the recording transaction returns and the listener finishes, the container can acknowledge the message. A worker failure is retried; persistent failures go through dead-letter handling.")
table(["Failure window", "Why duplicate protection is necessary"], [
    ("Broker confirms; publisher crashes before its DB update commits", "The outbox still looks unpublished and can send the event again."),
    ("Worker commits a receipt; acknowledgement is lost", "The broker can redeliver, but the unique receipt keeps the DB effect from repeating.")], [.49, .51])
p("**The guarantee is at-least-once delivery with an idempotent database effect, not exactly-once transport.** A real email or payment provider would need its own idempotency contract. Holding an outbox row lock while waiting for confirmation is understandable but consumes a database connection and limits throughput.")

page(8, "Failures and observability", "Explain what the user experiences, what recovers, and what still needs an operator.")
table(["Failure", "Implemented behavior", "Remaining limit"], [
    ("One API stops", "Nginx can continue serving reads through the other instance.", "The proxy and shared host can still fail. Unsafe writes are not blindly retried."),
    ("Database unavailable", "Readiness fails; liveness can stay healthy. Requests may fail.", "No automatic data repair, replica failover or replay of user writes."),
    ("Broker unavailable", "Resolution still commits. The publisher retries pending events.", "A pending event is not a completed notification; inspect backlog."),
    ("Worker stopped", "A durable queue can retain messages for later processing.", "Single-broker storage is not replicated high availability."),
    ("Poison message", "Initial attempt plus two retries, then rejection/dead-letter handling.", "No automatic diagnosis or replay; classic dead-letter transfer is not loss-proof HA."),
    ("Duplicate create", "Unique source key returns 409 rather than overwriting evidence.", "Caller must distinguish a duplicate from a truly new count.")], [.23, .37, .40])
section("Three kinds of visibility", "Structured logs describe individual requests using a request ID, route, status, duration and instance. Metrics summarize behavior, such as HTTP latency, database-pool use and notification outcomes. Optional Zipkin tracing helps follow instrumented operations. Tracing export is opt-in; the normal browser launcher does not start Zipkin.")
section("Avoid turning observability into a data leak", "Request bodies, credentials, cookies and query strings are not included in the request logging filter. Metric labels are bounded, rather than creating a new label for every investigation ID. Metrics endpoints require a manager. Core readiness deliberately excludes RabbitMQ so a notification outage does not block investigation recording.")
callout("When the screen says unavailable", "That is an honest error state, not recovery. Restore the failed dependency, inspect logs/metrics and pending work, then refresh. After an ambiguous write response, check whether the change committed before trying it again.")

page(9, "Measurements you can defend", "Recorded results from the implementation; these benchmarks were not rerun to create this PDF.")
table(["Experiment", "Recorded result", "What it supports"], [
    ("SQL ownership query", "200,000 rows; 2,000 matching older records; 7 samples per variant. Median: 76.114 ms before, 0.114 ms after.", "A composite ownership/sort index improved this warm, skewed local query."),
    ("Local HTTP exercise", "60 operations at each of 1, 4 and 8 clients; 180 successes, zero errors. At 8 clients: 22.56 ops/sec, about 526 ms p95.", "The application completed this small controlled workload. It is not a production capacity estimate."),
    ("Frontend-era Java suite", "54 passing Java tests; the earlier pre-frontend baseline had 53.", "Automated contracts include protected identity and public static assets, plus existing workflow/security behavior."),
    ("Failure/browser checks", "API failover, shared CSRF, broker/worker recovery, duplicate handling, poison messages and browser workflow passed.", "Those tested scenarios behaved as expected; untested failure modes remain possible.")], [.24, .44, .32])
section("Why the index helped", "The selected associate owned older records. An index aligned with assignee and descending creation order lets PostgreSQL find that person's recent page efficiently instead of examining many unrelated newer records. The evidence includes EXPLAIN ANALYZE and buffer information. Extra indexes also cost storage and work on inserts/updates, so indexing every column is not a free improvement.")
section("Why we did not add Redis", "The measured query became inexpensive, and the HTTP test did not establish a repeated costly read as the main bottleneck. A cache would introduce stale ownership, invalidation, memory and outage behavior. First measure a useful candidate and define acceptable staleness. Never substitute cached ownership for current authorization checks.")
p("**p95** is the 95th-percentile latency: approximately 95% of observed operations were no slower than that value. It is not a maximum or a service guarantee. The HTTP and SQL measurements are different workloads; comparing them directly does not prove where all request time is spent.")

page(10, "Build, deployment and cleanup", "Automated CI and a scripted AWS demonstration are two separate capabilities.")
section("What GitHub Actions does", "The pipeline compiles, tests and packages Java, tests AWS retry boundaries without cloud access, builds the Docker image, and runs local container, routing, notification and browser checks. It does not automatically release the application to AWS. The merged frontend PR's CI run passed; the evidence files preserve earlier observed checks.")
section("What Terraform and the runner did", "The temporary demo created a dedicated VPC, subnet, routing, security group, ECR repository, IAM role/profile and one EC2 instance. The final successful run used an m7i.large host after burstable compute was slow during startup. The application image was pushed to ECR and selected by digest. PostgreSQL, RabbitMQ, Nginx, both APIs and the worker shared that host.")
section("How access and secrets worked", "There were no inbound security-group rules. Systems Manager ran remote checks without exposing a public application or SSH port. Generated passwords went through a temporary SSM SecureString parameter, not Terraform variables/state. Host administrators could still inspect container environment values. The EC2 role was scoped to the demo image and runtime parameter, alongside SSM access.")
section("What the demonstration proved", "Authentication, ownership denial, both API instances, resolution with preserved variance, a notification receipt and metrics passed on AWS. Terraform destroy completed. Independent checks recorded terminated demo instances, absent demo VPCs/repositories/runtime parameters and empty Terraform state. That evidence is historical, not a new account scan performed for this PDF.")
table(["Problem encountered", "Engineering response"], [
    ("Wrong ECR manifest selected", "Select the digest belonging to the intended tag, not the first returned item."),
    ("Root-owned RabbitMQ cookie", "Run broker diagnostics as the broker user, avoiding a startup ownership race."),
    ("Expired credentials / status timeout", "Refresh credentials per Terraform operation; bound retries for transient read-only observations."),
    ("Cleanup can be interrupted", "Use finally-based teardown, retain state/evidence and verify the account. A host termination timer does not remove all resources.")], [.36, .64])

page(11, "A five-minute demonstration", "Prepare the local workspace before the interview. Startup is outside the five minutes.")
STORY.append(paragraph("python scripts/local_workspace.py start", "code"))
p("Start Docker Desktop first. The launcher prints the browser URL and the path to generated local login details. Sign in as manager-1 using that file. Passwords are deliberately omitted from this handbook. The browser workspace preserves its local database between starts; it does not create AWS resources.")
table(["Time", "Show", "Say"], [
    ("0:00-0:45", "The queue", '"A discrepancy needs a responsible person and documented follow-up."'),
    ("0:45-1:30", "New investigation; sample values", '"Expected 92, counted 89. I keep the original evidence and a source reference."'),
    ("1:30-2:15", "Assign associate-1", '"The server restricts associates to their own cases. A hidden button alone would not protect data."'),
    ("2:15-3:00", "Start, add a note, resolve", '"Status changes follow a defined sequence and commit with history."'),
    ("3:00-3:45", "Activity history", '"The authenticated identity supplies each actor. Closing the case preserves the original variance."'),
    ("3:45-4:30", "Notification activity", '"Publication confirmation is not worker completion. This receipt proves the simulated effect completed."'),
    ("4:30-5:00", "Explain one decision", '"I indexed a measured query and deferred Redis. This was a single-host cloud demo, not production HA."')], [.17, .31, .52])
section("A separate role demonstration", "Sign out and use associate-1 to work on its assigned case. Associate-2 should not see that case. If doing this live would take too long, describe the tested behavior and leave time for questions. Do not claim it was a real store deployment.")
STORY.append(paragraph("python scripts/local_workspace.py stop", "code"))
p("Stop preserves local data. For a narrated disposable terminal version, build the local image and run `python scripts/interview_demo.py`. Add `--auto` for an unattended rehearsal. Its own test stack is removed after the demonstration.")
callout("If something fails during the interview", 'Say what the error actually means. For example: "The API cannot reach its database, so the UI reports unavailability. I would inspect readiness and database logs. I would not blindly replay a write whose result is uncertain."')

page(12, "Interview Q&A: foundations", "Practice concise answers aloud. These are talking points, not lines you must memorize.")
section("1. What problem did you solve?", '"I made discrepancy follow-up accountable: preserve the count evidence, assign an owner, record the investigation and close it with history. The analytics project detects the difference; this service manages what a person does next."')
section("2. Why not just use a spreadsheet?", '"A spreadsheet can work for a small manual process. This project demonstrates consistent server-side permissions, concurrent-update rules, database constraints and a repeatable API workflow. I am not claiming that every small retailer needs this architecture."')
section("3. Why preserve 92 if the count is 89?", '"The expected balance of 92 is evidence of the discrepancy. Replacing it with 89 makes the difference disappear. Resolving the investigation and correcting inventory are separate operations; this service does only the investigation workflow."')
section("4. Why not check duplicates only in Java?", '"Two concurrent requests can both pass a pre-insert check. The database unique key is the final protection. A duplicate is translated into 409. Returning the earlier success for the same idempotency key would be an additional protocol we have not built."')
section("5. What does a transaction protect?", '"For resolution, status, history and the outbox event are one database transaction. Either all commit or all roll back. It does not automatically include RabbitMQ. That is why sending happens later through the outbox."')
section("6. Why lock before checking ownership?", '"A manager could reassign the case while the old associate is updating it. Locking the row first and checking the current owner inside that transaction avoids acting on stale ownership. Row locks also serialize conflicting workflow changes."')
section("7. Did you use JWT?", '"No. I used HTTP Basic with BCrypt-verified configured accounts and role/ownership checks. I retained CSRF protection. For real users I would evaluate an identity provider and the appropriate session or token lifecycle rather than treating JWT as security by itself."')
section("8. Why does the frontend not decide permissions?", '"The UI hides irrelevant actions for usability, but anyone can modify JavaScript or call the API directly. The service checks the authenticated caller permission again. The browser tests and API tests cover those different layers."')

page(13, "Interview Q&A: reliability and tradeoffs", "Use the pattern: decision, reason, failure window, remaining limitation.")
section("9. Why use an outbox?", '"Saving a case and sending a message can fail independently. The outbox saves the intent alongside the case in one transaction. A background publisher can retry later without forcing the user request to depend on broker availability."')
section("10. Is notification delivery exactly once?", '"No. A crash after sending but before recording publication can produce another send. The worker uses a unique event ID so repeated delivery creates only one database receipt. That does not automatically prevent duplicate email at an external provider."')
section("11. What if the worker crashes after saving?", '"If the receipt committed but acknowledgement was lost, the broker may redeliver. The uniqueness constraint makes that repeated database effect harmless. The listener acknowledges only after the recording transaction returns and processing finishes."')
section("12. Why not use Kafka or microservices?", '"RabbitMQ fits this queued work example. Kafka would be worth considering for different event-log, retention or replay needs. Splitting the project into independent services would add contracts, deployment and data-ownership problems. The current worker still shares the application artifact and database."')
section("13. Why no Redis cache?", '"The measured SQL bottleneck was addressed by an index. I did not establish that a cache would improve the relevant workload enough to justify invalidation and stale-permission risks. I would measure repeated reads and define a staleness policy first."')
section("14. Can this handle millions of users?", '"I have not tested that. I ran a small local workload and verified two-instance behavior. I would need representative traffic, latency/error goals, resource measurements and failure tests before making a capacity claim. More API copies would not remove shared database or broker bottlenecks."')
section("15. Do you have CI/CD and production cloud hosting?", '"I have automated CI and a manually invoked Terraform deployment script. GitHub Actions does not deploy to AWS automatically. The temporary cloud acceptance run passed and its resources were removed. It was not a production HA environment."')
section("16. What would you improve first?", '"It depends on the next requirement. Real users need identity management and HTTPS; durable operations need backups and restore tests; scale needs representative measurement. I would not add every infrastructure tool before establishing that need."')

page(14, "Turn understanding into interview evidence", "You do not need to open the code to explain a decision accurately.")
section("A useful answer when AI assistance comes up", '"I used development assistance while building the project. My responsibility is understanding the design, reviewing the changes and verifying behavior. For example, I can explain the outbox failure window, why row locking comes before the ownership check, and what the performance test does not prove." Only claim work you can genuinely explain or reproduce.')
section("Resume bullets: choose three or four", "Built a Java/Spring Boot inventory investigation API with role- and ownership-based access, transactional history and database-enforced duplicate protection.")
p("Implemented a transactional outbox and RabbitMQ worker with publisher confirmations, retries, dead-letter handling and idempotent notification receipts; verified broker-outage recovery and duplicate-delivery behavior.")
p("Optimized an ownership-filtered PostgreSQL query, reducing median execution time from 76.114 ms to 0.114 ms in a controlled 200,000-row local benchmark.")
p("Built a responsive HTML/CSS/JavaScript workspace and automated integration checks; verified a temporary Terraform AWS deployment using EC2, ECR and Systems Manager, then destroyed and checked its resources.")
section("A short practice routine", "First, give the one-minute explanation without naming every tool. Next, walk the 92-versus-89 example from browser to database to worker. Then answer three failure questions from pages 12-13. Finally, explain one limitation and what evidence you would collect before improving it. Aim to reason in your own words rather than recite a paragraph.")
section("Quick vocabulary", "**Constraint:** a rule the database enforces. **Transaction:** changes that commit or roll back together. **Row lock:** temporary exclusive control for a conflicting update. **Idempotent effect:** repeating an operation does not add another effect. **Outbox:** durable pending work stored with the business change. **Readiness:** whether this instance should receive work. **Liveness:** whether the process is alive enough to continue or should restart.")
section("Where the claims come from", "Implementation baseline: 9180938. Read PROJECT_GUIDE.md and README.md; inspect the investigation, security, notification and observability packages; review Flyway V1-V5, compose files and infra/aws. Recorded checks: evidence/database-benchmark.json, http-load.json, messaging.json, load-balancing.json, observability.json, aws-demo.json, browser-smoke.json and interview-demo.json. The frontend-era suite recorded 54 Java tests; the earlier baseline recorded 53. This PDF generation did not rerun them.")
STORY.append(Paragraph('<link href="https://github.com/Shittu24/retail-inventory-investigation-service" color="#254d3f">Repository: Shittu24 / retail-inventory-investigation-service</link>', STYLES["small"]))
STORY.append(Paragraph('<link href="https://github.com/Shittu24/retail-inventory-investigation-service/actions/runs/48899579829" color="#254d3f">Verified frontend PR CI run: 48899579829</link>', STYLES["small"]))


page(15, "From analytics to an investigation", "Phase 1 integration | December 13, 2026 | Local files and the existing API")
section("What is connected", "scripts/import_phase1.py reads the existing Gold Reconciliation.csv and Counts.csv with their manifest, then joins original physical-count files for counted_at. It validates export hashes, identity/status/date parity, completed-count coverage and arithmetic. Only observed shortages become investigations; source data is unchanged.")
section("Preserve the evidence", "expectedQuantity = baseline_system_qty - sales_since_snapshot_qty. countedQuantity is the original count. The first verified source example is CNT-00000036, ST-0002 / SKU-00062: expected 73, counted 67, variance -6. A corrected balance of 67 must not replace 73.")
section("Be explicit about missing metadata", "The export has no pipeline run ID. sourceRunId holds the operator-supplied dataset namespace phase1-20260101-20260121-v1. Keep it stable on reruns. The original simulation timestamps lack a timezone; +00:00 is an explicit interpretation, not verified store timezone data. Priority defaults to MEDIUM and is not a risk-model result.")
section("Preview, submit, recover", "Dry-run is the default and needs no API. --apply submits through authenticated API calls with a fresh CSRF token before each write. --limit supports a small demonstration. --report requires a new file and checkpoints each request. See README.md for full commands and field mapping.")
section("What a rerun means", "The database rejects an existing source reference with 409; the report labels duplicate_reference, without claiming that the old payload is identical. Nothing is overwritten. A timeout or server error may have occurred after commit. The importer stops and reports uncertainty; it does not automatically retry a POST. Inspect state, then rerun under the same dataset identity.")
section("Current verification", "11 importer unit tests passed. The complete dry run validated 10,178 reconciliations: 2,339 shortages and 7,839 nonshortages. Local acceptance imports three source shortages, reruns without duplication, verifies browser evidence and permissions, then completes workflow/history/receipt checks. See evidence/phase1-import-acceptance.json for the recorded outcome. Earlier Java and AWS results were not rerun for this integration.")
section("The next completed increment", "Phase 2 enrichment now uses observed counts and prediction batches from the same Phase 2 run; see page 16. Those predictions are not attached to this unrelated Phase 1 dataset. Automated scheduling, count requests and replenishment remain outside the implemented scope.")


page(16, "Model output beside count evidence", "Phase 2 enrichment | December 14, 2026 | Frozen simulation context, not live data")
section("The engineering problem", "Matching a product ID is not enough. The Phase 1 counts and existing Phase 2 predictions belong to different simulations. scripts/import_phase2.py instead imports genuine observed shortages from shrink-392d-seed42-v1 and attaches matching saved batches as of 2027-01-27. Phase 1 cases remain without unrelated predictions.")
section("What is preserved and what is added", "The count keeps expected = baseline + receipts - sales and variance = counted - expected. New context contains run/store/SKU, issue date, training-label cutoff, history/artifact fingerprints, model hashes, risk probabilities and 14 daily fulfilled-sales forecasts. Priority and original evidence never change. Predictions are issued after the simulated day closes; they describe future windows, not the shortage already counted that day.")
section("API and persistence", "POST /investigations/{id}/analytics-context requires a manager and CSRF. GET enforces current ownership. Flyway V6 stores append-only JSONB snapshots keyed by investigation and issue date, with authenticated actor/time. Identical repeats return 200; a different payload at that date returns 409. The API rejects incompatible runs, positions, dates, probability totals/classes and incomplete forecast grids.")
section("Unknown, unavailable and expired", "The integration withholds a risk class when no counts occurred in the prior 28 days: UNKNOWN is not LOW. This is a display policy, not a new training label. Missing forecasts stay unavailable, not zero. The review date defaults to the simulation issue day. Earlier-date queries exclude future snapshots; risk is expired after day 28 and forecasts after day 14. Within-target-window is not a guarantee of accuracy or current real-world freshness.")
section("Partial failures and trust", "Parent creation and context attachment are separate API calls. A checkpoint preserves the parent ID before attachment. A rerun verifies duplicate-parent source/count/time equality before reuse. Uncertain POSTs are not automatically retried; conflicting snapshots are not overwritten. A failed context read clears model output while retaining original count evidence. Checksums prove file consistency, not model accuracy or producer authenticity.")
section("Verification and limits", "The current Java suite passed 60 tests; both importer suites passed 19 tests. Full source validation covered 4,500 risk scores and 63,000 forecast days. Local acceptance checks three same-run cases, repeat attachment, ownership, historical review, expiry and browser failure states; evidence/phase2-context-acceptance.json records the outcome. No models were retrained, no accuracy improvement is claimed, and no cloud deployment was performed for this increment.")
section("Practice answer", '"I separated observed evidence from predictions, validated dataset and time provenance, and made missing or stale context visible. I tested duplicate and partial-failure behavior. The next improvements would be a scheduled importer, signed provenance and a deliberate live scoring lifecycle; this implementation is an auditable local batch demonstration."')


page(17, "AI assistance with an explicit boundary", "December 14, 2026 | Simulated-provider verification; live AI remains disabled")
section("What the AI actually does", "A manager opens a case and requests a briefing. Java supplies the count summary, source references, workflow state and compatible saved prediction context. The model selects up to three next checks from a small approved checklist. Java validates those IDs and supplies all displayed wording. This is AI-assisted checklist prioritization, not a chatbot, autonomous agent, new risk model or proof of theft.")
section("Why divide the work this way?", "A correct JSON shape does not make a claim true. Fixed server-authored facts prevent the model from inventing a count, cause or forecast. The tradeoff is limited expressiveness: a deterministic checklist may already be adequate. No measured advantage for AI ordering is claimed. Free-text descriptions, comments and resolutions are excluded from provider input; conflicting notes and prompt-injection instructions require manual review.")
section("Request flow and evidence", "POST /investigations/{id}/ai-briefing requires manager access and CSRF. The optional reviewDate follows the same simulation-time rules as analytical context. The request uses structured evidence, no tools or credentials from the browser. Returned checks cite COUNT, SOURCE, CONTEXT or LIMIT facts. Missing predictions remain unavailable; UNKNOWN is not LOW; expired saved predictions keep explicit expiry warnings. The draft cannot assign, resolve, order stock or change inventory.")
section("Failure handling and cost controls", "The provider is disabled unless AI_ENABLED, OPENAI_API_KEY and OPENAI_MODEL are configured outside Git. A shared PostgreSQL gate admits one attempt every ten seconds across both APIs, including failed attempts. It is a throttle, not a budget. Calls have an eight-second request timeout, 600 output-token limit and no automatic retries. Non-success, refusal, incomplete or invalid output becomes an unavailable message; original evidence and workflow remain usable. The browser clears an earlier draft on failure.")
section("Tools and alternatives", "Java HttpClient calls the OpenAI Responses API with a strict JSON schema and store=false; no SDK dependency is needed for this one endpoint. A provider SDK would offer more convenience for a larger integration. No vector database or RAG is needed because the case context is already small. No agent framework is needed because the model has no tools or write permissions. Configurable model selection is deferred until live access and cost limits are agreed.")
section("Verification and limits", "Local tests cover allowed checklist selection, malformed and invented output, refusals, provider errors, timeout, excluded malicious/conflicting notes, preserved original evidence, permissions and throttling. Browser acceptance covers disabled-provider failure and rendering using an explicit UI fixture. See evidence/ai-briefing-verification.json for current results. No paid provider call, real-model quality evaluation or cloud deployment was performed. Drafts are not saved as decisions; refresh after changing a case.")
section("Interview answer and next improvement", '"I used AI only for a constrained recommendation task. Deterministic code owns evidence and authorization. I tested the failure boundary instead of treating schema validity as truth. Before expanding this feature, I would compare AI ordering against a rules-only checklist on independently reviewed cases and measure usefulness, cost and latency."')


def decorate(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica-Bold", 8)
    canvas.drawString(48, A4[1] - 28, "STOCKROOM  /  PROJECT HANDBOOK")
    canvas.setStrokeColor(LINE)
    canvas.line(48, A4[1] - 37, A4[0] - 48, A4[1] - 37)
    canvas.line(48, 39, A4[0] - 48, 39)
    canvas.setFont("Helvetica", 8)
    canvas.drawString(48, 25, "Independent portfolio project | Explanation, evidence and limits")
    canvas.drawRightString(A4[0] - 48, 25, f"{doc.page:02d} / {TOTAL_PAGES}")
    canvas.restoreState()


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(OUTPUT), pagesize=A4, rightMargin=48, leftMargin=48,
                                 topMargin=54, bottomMargin=51,
                                 title="Retail Inventory Investigation Service - Engineering and Interview Handbook",
                                 author="Retail Inventory Investigation Project", pageCompression=1)
    document.build(STORY, onFirstPage=decorate, onLaterPages=decorate)
    print(OUTPUT)


if __name__ == "__main__":
    main()
