"""Prepend a dated integration update to the two existing analytics handbooks.

Older pages are preserved as historical documentation. Run only after reading
the current acceptance evidence. Original PDFs are retained as audit backups.
"""
import argparse
from io import BytesIO
from pathlib import Path
import shutil
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, KeepTogether


def update(path, phase, audit):
    reader = PdfReader(path)
    old_prefix = int((reader.metadata or {}).get("/InvestigationIntegrationPrefixPages", "0"))
    audit.mkdir(parents=True, exist_ok=True)
    backup = audit / path.name
    if not backup.exists():
        shutil.copy2(path, backup)
    styles = getSampleStyleSheet()
    styles["Normal"].fontSize = 10
    styles["Normal"].leading = 13
    styles["Heading2"].spaceBefore = 7
    styles["Heading2"].spaceAfter = 4
    story = []
    def paragraph(text, style="Normal"):
        story.extend([Paragraph(text, styles[style]), Spacer(1, 5)])
    paragraph(f"Phase {phase}: investigation integration update", "Title")
    paragraph("December 14, 2026 | Local implementation | Earlier handbook pages follow unchanged")
    if phase == 1:
        sections = [
            ("What now works", "A manually invoked Python importer in the sibling retail-inventory-investigation-service repository reads local Phase 1 Gold exports and original physical-count CSVs. It submits observed shortages to the authenticated Spring Boot API. Users can inspect the original source evidence, assign, investigate and resolve each case. No simulation, source file or cloud pipeline was changed."),
            ("Data contract and business purpose", "Reconciliation.count_id becomes reconciliationId; store_id and sku identify the position. expected_system_qty becomes expectedQuantity, counted_qty becomes countedQuantity, and the matching raw counted_at becomes observedAt. Expected = baseline_system_qty - sales_since_snapshot_qty. Variance = counted - expected. Preserve the pre-correction quantity: the first verified source case has 73 expected, 67 counted and a shortage of 6."),
            ("Missing metadata is explicit", "The dashboard export lacks count timestamps and pipeline run IDs. Raw count files supply timestamps after identity/status/date/quantity validation. sourceRunId is an operator-supplied dataset namespace, phase1-20260101-20260121-v1. Keep it stable on reruns. The naive simulation timestamps are explicitly interpreted using +00:00; real store timezone information was not recovered. Default MEDIUM priority is an import setting, not a risk prediction."),
            ("How to run", "In the service repository, run python scripts/import_phase1.py --help. Supply --export-dir pointing to powerbi/data, --counts-dir pointing to source/physical_count, --dataset-id, --source-offset=+00:00 and a new --report path. Dry-run is the default. Add --limit 3 --apply --base-url with the local browser workspace origin to submit a sample. The manager password is prompted, not stored in the report. Full commands are in that service's README.md."),
            ("Phase 1 import verification (December 13)", "11 importer tests passed. Full dry-run: 10,178 reconciliations validated, 2,339 shortages selected, 7,839 nonshortages skipped. Isolated local acceptance imported three genuine source records, reran with three duplicate references and no extra records, checked desktop/mobile evidence, ownership, assignment, resolution, history and the simulated receipt. Evidence lives in the service's evidence/phase1-import-acceptance.json and phase1-import-dry-run.json. These are the Phase 1 integration results. The later Phase 2 integration and its current Java checks are documented in the Phase 2 handbook."),
            ("Failure behavior and limits", "Export hashes, unique IDs and completed-count coverage are checked before writes. Per-row invalid evidence is reported. Each write has a fresh CSRF token and checkpointed report. 409 means duplicate reference, not verified equality; existing cases are never overwritten. A lost response or server error may follow a commit, so the importer stops without automatically retrying. Inspect state and rerun with the same dataset ID. Same-run Phase 2 enrichment is now available separately. It is not attached to these unrelated Phase 1 cases. Scheduling and inventory adjustments remain unimplemented."),
        ]
    else:
        sections = [
            ("What now works", "The investigation service displays saved 28-day count-discovered shortage risk and 14 daily fulfilled-sales forecasts beside an observed count from the same Phase 2 run. The adapter reads local artifacts and submits through the API. It does not retrain or deserialize models, change source files or start cloud resources. Existing Phase 1 cases retain their own evidence and do not receive unrelated predictions."),
            ("Identity and observation contract", "The example uses shrink-392d-seed42-v1 and simulation as-of 2027-01-27. Store, SKU and run must match the parent investigation. Source shortages come from the same run and issue day. Expected stock = prior baseline + receipts - sales; variance = counted - expected. The importer compares original count fields and baseline snapshots with fingerprinted operational exports, preserving pre-correction quantities. Naive simulation times are explicitly interpreted as UTC."),
            ("Prediction contract and provenance", "Context identifies the run, store/SKU, issue date, training-label cutoff, history/artifact SHA-256 and both model SHA-256 values. Risk has LOW/MEDIUM/HIGH probabilities, a selected class and next-28-day target dates. Forecasts contain exactly 14 unique consecutive dates after issue and finite nonnegative fractional sales units. The importer checks all 4,500 risk and 63,000 forecast rows, model files, source-manifest identity and the exact operational-history fingerprint used by the saved batches. No diagnostic hidden-shrink data is used."),
            ("Decision time is explicit", "Predictions are issued after the simulated day closes. They are later context for a count already observed that day, not evidence that the model forecast that past shortage. The browser defaults to the simulation issue date, not the current computer date. A selected earlier review date returns only snapshots issued by that date. After day 14 the sales forecast is EXPIRED; after day 28 the risk snapshot is EXPIRED. Within-target-window expresses temporal applicability, not accuracy, calibration or real-store freshness."),
            ("Unknown and unavailable are not zero", "The integration display policy withholds risk class/probabilities when the preceding 28 days contain no completed counts. It shows UNKNOWN without changing the trained model or its stored output. The investigation's own count prevents a contradictory zero-count claim when within that window. Missing context stays unavailable; missing forecasts have no substituted zero values. Future outcomes remain unobserved. Risk is a prediction about count-discovered shortage, not theft; forecast sales alone do not determine replenishment."),
            ("API and database decisions", "POST /investigations/{id}/analytics-context is manager-only and CSRF-protected. GET enforces current case ownership, including absent context. Flyway V6 adds an append-only JSONB table keyed by investigation ID and issue date, with authenticated attachment actor/time. Identical repeats return 200; a conflicting same-date snapshot returns 409. Review-date reads choose the latest eligible snapshot and exclude future snapshots. The original counts, operational priority, workflow and notification behavior are unchanged."),
            ("Failure handling and reproduction", "Parent creation and context attachment are separate requests, not one transaction. The importer checkpoints parent identity before attachment. On partial/uncertain writes it stops without automatic POST retry. Reruns compare duplicate-parent source/count/time evidence before reuse and never overwrite conflicting context. A failed context read clears stale model output while preserving visible count evidence. Run python scripts/import_phase2.py --analytics-root ../walmart-inventory-reconciliation --report target/phase2-preview.json from the service repository. Default is a three-case dry-run; add --apply --base-url with a local origin and a new report path to submit. Passwords are prompted or supplied by environment, never report fields."),
            ("Verification for this deliverable", "The Java suite passed 60 tests, including six new API scenarios with PostgreSQL. Both importer suites passed 19 tests (11 Phase 1, eight Phase 2). Real saved-batch acceptance validates full batch provenance, imports/enriches three cases, repeats without duplicates, and checks permissions, historical selection, expiry, desktop/mobile context and optional-read failure. See service evidence/phase2-context-acceptance.json and phase2-context-verification.json. Earlier model-quality, SQL-performance and AWS results remain historical. Models were not retrained or re-evaluated for accuracy in this change."),
            ("Limitations and future work", "This is an explicitly run local integration for the saved artifacts, not a live model registry client or scheduled scoring pipeline. The server validates the request contract but trusts the authorized producer for provenance; checksums are not signatures. Future work includes scheduled ingestion, source authentication and a controlled scoring/refresh lifecycle. Count requests, automated ordering and model-driven priority changes are not implemented."),
            ("Interview questions and answers", "Why not join Phase 1 and Phase 2 by SKU? They are different synthetic runs; matching strings do not prove compatible evidence. Why keep model output separate? A prediction must not rewrite the observed count or imply a known cause. Why store immutable snapshots? Reproducibility and duplicate-safe retries require knowing which version was shown. What if attachment fails? The parent remains saved, the report records progress, and a verified rerun can attach context without another case. What does passing schema validation prove? Contract validity, not predictive accuracy."),
        ]
    for index, (title, text) in enumerate(sections):
        if phase == 2 and index == 5:
            story.append(PageBreak())
            paragraph("Phase 2 integration: engineering and verification", "Title")
            paragraph("December 14, 2026 | API, recovery, evidence and interview preparation")
        story.append(KeepTogether([Paragraph(title, styles["Heading2"]), Paragraph(text, styles["Normal"]), Spacer(1, 8)]))
    if phase == 2:
        story.append(PageBreak())
        paragraph("Optional AI assistance in the investigation service", "Title")
        paragraph("December 14, 2026 | Implemented adapter; live provider disabled")
        ai_sections = [
            ("Purpose and scope", "The manager can request an AI-assisted briefing for an investigation. Java supplies a plain-language summary of the observed count and compatible saved prediction context. The model selects up to three suggested checks from an approved checklist. Java supplies all displayed wording and evidence references. It does not retrain models, change scores, establish theft or perform workflow actions."),
            ("Engineering boundary", "Schema validity alone does not prove truth. The model returns checklist IDs only; unknown IDs, duplicate selections or extra fields are rejected. Descriptions, comments and resolutions are excluded from model input, so malicious or conflicting notes are not treated as instructions or confirmed facts. Managers review those notes manually. Missing context remains unavailable, UNKNOWN is not LOW, and expired predictions retain expiry warnings."),
            ("Flow and failure handling", "Manager authentication and CSRF precede loading the case and eligible snapshot. A shared PostgreSQL throttle admits one attempt every ten seconds across both API instances. The OpenAI Responses request has a strict schema, no tools, store=false, 600 output tokens and an eight-second timeout. Provider errors, refusals, incomplete or invalid replies show unavailable without modifying the case. The browser clears an earlier draft after failure. No automatic provider retries occur."),
            ("Configuration and cost", "AI_ENABLED, OPENAI_API_KEY and OPENAI_MODEL must be explicitly configured outside source control before live use. No key is placed in browser code or generated evidence. The shared throttle is not a spending cap; configure a provider budget before enabling. No default model is selected. The first deliverable uses simulated-provider tests only, as requested by the user."),
            ("Current verification versus historical results", "Current evidence is recorded in service evidence/ai-briefing-verification.json: Java adapter/API tests and browser acceptance with a UI fixture, plus importer regressions. These verify engineering behavior, not live model usefulness. Earlier forecasting, risk-quality, performance and cloud results in this handbook remain historical; no models were retrained or re-scored and no AWS resources were created for AI assistance."),
            ("Tradeoffs, limitations and interview answer", "The small fixed checklist can be explained and tested, but a rules-only version may be equally useful. Drafts are request-time views, not saved decisions. No free-form note interpretation, RAG, vector database or autonomous agent is implemented. Explain: deterministic code owns facts and authorization; AI only prioritizes approved checks. Future work is a reviewed comparison against a deterministic baseline, measured latency/cost, and an explicit privacy and audit policy before expanding the input or output surface."),
        ]
        for title, text in ai_sections:
            story.append(KeepTogether([Paragraph(title, styles["Heading2"]), Paragraph(text, styles["Normal"]), Spacer(1, 8)]))
    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, topMargin=36, bottomMargin=36, leftMargin=44, rightMargin=44).build(story)
    additions = PdfReader(buffer)
    writer = PdfWriter()
    for page in additions.pages:
        writer.add_page(page)
    for page in reader.pages[old_prefix:]:
        writer.add_page(page)
    writer.add_metadata({"/Title": f"Phase {phase} handbook - integration update", "/InvestigationIntegrationPrefixPages": str(len(additions.pages))})
    temporary = path.with_suffix(".updated.pdf")
    writer.write(temporary)
    temporary.replace(path)
    print(f"{path.name}: {len(additions.pages)} update pages, {len(reader.pages)-old_prefix} preserved pages")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analytics-root", type=Path, required=True)
    args = parser.parse_args()
    for phase, name in [(1, "phase1-data-engineering-handbook.pdf"), (2, "phase2-data-science-handbook.pdf")]:
        update(args.analytics_root / "output/pdf" / name, phase, args.analytics_root / "output/verification/investigation-integration-originals")
