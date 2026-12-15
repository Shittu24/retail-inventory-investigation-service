package com.ibrahimshittu.inventory.investigation;

import com.ibrahimshittu.inventory.security.InvestigationAccess;
import java.time.Instant;
import java.time.LocalDate;
import java.util.*;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;

@Service
public class AiBriefingService {
    private final InvestigationService investigations;
    private final AnalyticsContextService analytics;
    private final InvestigationAccess access;
    private final AiBriefingProvider provider;
    private final JdbcClient jdbc;

    public AiBriefingService(InvestigationService investigations, AnalyticsContextService analytics,
                            InvestigationAccess access, AiBriefingProvider provider, JdbcClient jdbc) {
        this.investigations = investigations;
        this.analytics = analytics;
        this.access = access;
        this.provider = provider;
        this.jdbc = jdbc;
    }

    public record Fact(String reference, String text) {}
    public record Check(String text, List<String> references) {}
    public record Evidence(List<Fact> facts, Map<String, Check> allowedChecks) {}
    public record Briefing(String status, Instant generatedAt, List<Fact> facts, List<Check> suggestedChecks) {}

    public Briefing generate(UUID id, LocalDate reviewDate) {
        access.requireManager();
        var item = investigations.find(id);
        var context = analytics.read(id, reviewDate);
        if (!provider.configured()) throw new AiBriefingProvider.UnavailableException();

        // A shared database gate applies across both API instances. Failed calls also consume a slot.
        // The update commits before the network request; no database lock spans the provider call.
        int admitted = jdbc.sql("""
                UPDATE ai_request_gate SET last_request = clock_timestamp()
                WHERE id = 1 AND last_request <= clock_timestamp() - interval '10 seconds'
                """).update();
        if (admitted == 0) throw new BusyException();

        var evidence = evidence(item, context);
        var selected = provider.selectChecks(evidence.facts(), evidence.allowedChecks());
        var checks = selected.stream().map(evidence.allowedChecks()::get).toList();
        return new Briefing("AI_ASSISTED_DRAFT", Instant.now(), evidence.facts(), checks);
    }

    static Evidence evidence(Investigation item, AnalyticsContextService.View context) {
        List<Fact> facts = new ArrayList<>();
        Map<String, Check> checks = new LinkedHashMap<>();
        facts.add(new Fact("COUNT", "Expected " + item.expectedQuantity() + ", counted "
                + item.countedQuantity() + ", variance " + item.varianceQuantity()
                + " units (counted minus expected). This difference does not establish its cause."));
        facts.add(new Fact("SOURCE", "Store " + item.storeId() + ", product " + item.sku()
                + "; source " + item.sourceSystem() + "/" + item.sourceRunId() + "/" + item.reconciliationId()
                + "; observed " + item.observedAt() + "."));
        facts.add(new Fact("STATE", "Workflow status: " + item.status()
                + ". Operational priority: " + item.priority() + "; priority is separate from predicted risk."));
        // Free-text descriptions, comments and resolutions are deliberately excluded from the provider.
        // Even convincing or malicious notes cannot become a model instruction or an asserted fact.
        facts.add(new Fact("LIMIT", "Free-text notes are not interpreted. Review the original notes yourself; "
                + "they may conflict with counts. This draft cannot assign, resolve, order stock or change inventory."));
        checks.put("RECOUNT", new Check("Consider verifying the physical count and unit of measure.", List.of("COUNT")));
        checks.put("RECORDS", new Check("Compare the source count with sales, receipts and recorded adjustments.", List.of("SOURCE", "COUNT")));
        checks.put("NOTES", new Check("Review original notes and resolve conflicting claims using independent evidence.", List.of("LIMIT")));
        if (context.snapshot() == null) {
            facts.add(new Fact("CONTEXT", "No compatible prediction snapshot is available for this review. Missing risk is not LOW."));
            checks.put("COVERAGE", new Check("Check prediction coverage and dataset identity before using model context.", List.of("CONTEXT")));
        } else {
            var data = context.snapshot().data();
            facts.add(new Fact("CONTEXT", "Saved simulation snapshot " + data.asOf() + "; review date "
                    + context.reviewDate() + ". Risk coverage " + data.risk().coverage()
                    + ", temporal status " + context.riskFreshness() + "; forecast coverage "
                    + data.forecast().coverage() + ", temporal status " + context.forecastFreshness()
                    + ". These are saved predictions, not observed outcomes or live store data."));
            if (data.risk().coverage() == AnalyticsContextRequest.RiskCoverage.AVAILABLE) {
                facts.add(new Fact("RISK", "Saved next-28-day count-discovered shortage risk class: "
                        + data.risk().riskClass() + "; target " + data.risk().targetStart() + " through "
                        + data.risk().targetEnd() + ". Temporal status: " + context.riskFreshness()
                        + ". This is neither theft detection nor a confirmed future loss."));
            } else {
                facts.add(new Fact("RISK", "Risk is UNKNOWN, not LOW. No eligible counts support this risk display."));
            }
            if (data.forecast().coverage() == AnalyticsContextRequest.ForecastCoverage.AVAILABLE) {
                var total = data.forecast().days().stream()
                        .map(day -> java.math.BigDecimal.valueOf(day.predictedUnits()))
                        .reduce(java.math.BigDecimal.ZERO, java.math.BigDecimal::add)
                        .setScale(2, java.math.RoundingMode.HALF_UP);
                facts.add(new Fact("FORECAST", String.format(Locale.ROOT,
                        "Saved forecast total: %s fulfilled-sales units over 14 days after %s. Temporal status: %s. "
                        + "This is not a reorder quantity or unconstrained demand.", total, data.asOf(), context.forecastFreshness())));
            } else {
                facts.add(new Fact("FORECAST", "Sales forecast unavailable; missing predictions are not zero."));
            }
            checks.put("CONTEXT_REVIEW", new Check("Review snapshot dates, coverage and original model outputs before relying on predictions.", List.of("CONTEXT")));
        }
        return new Evidence(List.copyOf(facts), Collections.unmodifiableMap(checks));
    }

    public static class BusyException extends RuntimeException {}
}
