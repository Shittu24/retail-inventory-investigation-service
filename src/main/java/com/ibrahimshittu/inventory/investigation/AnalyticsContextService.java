package com.ibrahimshittu.inventory.investigation;

import com.ibrahimshittu.inventory.security.InvestigationAccess;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

@Service
public class AnalyticsContextService {
    private final JdbcClient jdbc;
    private final JsonMapper json;
    private final InvestigationService investigations;
    private final InvestigationAccess access;

    public AnalyticsContextService(JdbcClient jdbc, JsonMapper json,
                                   InvestigationService investigations, InvestigationAccess access) {
        this.jdbc = jdbc;
        this.json = json;
        this.investigations = investigations;
        this.access = access;
    }

    public record Snapshot(AnalyticsContextRequest data, String attachedBy, Instant attachedAt) {}
    public record View(String status, LocalDate reviewDate, String riskFreshness,
                       String forecastFreshness, Snapshot snapshot) {}
    public record Attachment(boolean created, Snapshot snapshot) {}

    @Transactional
    public Attachment attach(UUID id, AnalyticsContextRequest request) {
        access.requireManager();
        Investigation investigation = investigations.find(id);
        validate(investigation, request);

        // Serialize attachments for this investigation, including equal-date retries.
        jdbc.sql("SELECT id FROM investigations WHERE id = :id FOR UPDATE")
                .param("id", id).query(UUID.class).single();
        Snapshot previous = find(id, request.asOf());
        if (previous != null) {
            if (!previous.data().equals(request)) {
                throw new ContextConflictException();
            }
            return new Attachment(false, previous);
        }

        jdbc.sql("""
                INSERT INTO investigation_analytics_context
                    (investigation_id, as_of, payload, attached_by)
                VALUES (:id, :asOf, CAST(:payload AS jsonb), :actor)
                """)
                .param("id", id).param("asOf", request.asOf())
                .param("payload", json.writeValueAsString(request))
                .param("actor", access.username()).update();
        return new Attachment(true, find(id, request.asOf()));
    }

    public View read(UUID id, LocalDate reviewDate) {
        // Ownership is checked even when no predictions have been attached.
        investigations.find(id);
        String sql = """
                SELECT payload::text, attached_by, attached_at
                FROM investigation_analytics_context WHERE investigation_id = :id
                """;
        if (reviewDate != null) sql += " AND as_of <= :reviewDate";
        sql += " ORDER BY as_of DESC LIMIT 1";
        var query = jdbc.sql(sql).param("id", id);
        if (reviewDate != null) query = query.param("reviewDate", reviewDate);
        Snapshot snapshot = query.query((rs, n) -> new Snapshot(
                        json.readValue(rs.getString(1), AnalyticsContextRequest.class),
                        rs.getString(2), rs.getTimestamp(3).toInstant())).optional().orElse(null);
        if (snapshot == null) {
            return new View(reviewDate == null ? "UNAVAILABLE" : "UNAVAILABLE_AT_REVIEW_DATE",
                    reviewDate, "UNAVAILABLE", "UNAVAILABLE", null);
        }
        // This is a frozen simulation, so default to its explicit decision date,
        // not the machine's wall clock. A reviewer may choose a later date.
        var data = snapshot.data();
        LocalDate reference = reviewDate == null ? data.asOf() : reviewDate;
        String riskFreshness = data.risk().coverage() == AnalyticsContextRequest.RiskCoverage.UNKNOWN
                ? "UNKNOWN" : freshness(reference, data.asOf(), data.risk().targetEnd());
        String forecastFreshness = data.forecast().coverage() == AnalyticsContextRequest.ForecastCoverage.UNAVAILABLE
                ? "UNAVAILABLE" : freshness(reference, data.asOf(), data.asOf().plusDays(14));
        return new View("AVAILABLE", reference, riskFreshness, forecastFreshness, snapshot);
    }

    private Snapshot find(UUID id, LocalDate asOf) {
        return jdbc.sql("""
                SELECT payload::text, attached_by, attached_at FROM investigation_analytics_context
                WHERE investigation_id = :id AND as_of = :asOf
                """).param("id", id).param("asOf", asOf)
                .query((rs, n) -> new Snapshot(json.readValue(rs.getString(1), AnalyticsContextRequest.class),
                        rs.getString(2), rs.getTimestamp(3).toInstant())).optional().orElse(null);
    }

    private String freshness(LocalDate review, LocalDate issue, LocalDate end) {
        if (review.isBefore(issue)) return "NOT_YET_AVAILABLE";
        if (review.isAfter(end)) return "EXPIRED";
        return "WITHIN_TARGET_WINDOW";
    }

    private void validate(Investigation investigation, AnalyticsContextRequest data) {
        boolean identityMatches = investigation.sourceSystem().equals("phase2-reconciliation")
                && investigation.sourceRunId().equals(data.runId())
                && investigation.storeId().equals(data.storeId())
                && investigation.sku().equals(data.sku());
        if (!identityMatches) throw new InvalidContextException();
        LocalDate countDate = investigation.observedAt().atOffset(ZoneOffset.UTC).toLocalDate();
        if (data.asOf().isBefore(countDate) || data.trainingLabelsEnd().isAfter(data.asOf())) {
            throw new InvalidContextException();
        }
        var risk = data.risk();
        if (!countDate.isBefore(data.asOf().minusDays(27)) && risk.completedCountsLast28Days() < 1) {
            // This investigation itself proves a count occurred in that window.
            throw new InvalidContextException();
        }
        if (!risk.targetStart().equals(data.asOf().plusDays(1))
                || !risk.targetEnd().equals(data.asOf().plusDays(28))) {
            throw new InvalidContextException();
        }
        if (risk.coverage() == AnalyticsContextRequest.RiskCoverage.UNKNOWN) {
            if (risk.completedCountsLast28Days() != 0 || risk.riskClass() != null
                    || risk.pLow() != null || risk.pMedium() != null || risk.pHigh() != null) {
                throw new InvalidContextException();
            }
        } else {
            if (risk.completedCountsLast28Days() < 1 || risk.riskClass() == null) throw new InvalidContextException();
            Double[] probabilities = {risk.pLow(), risk.pMedium(), risk.pHigh()};
            double total = 0;
            int highest = 0;
            for (int index = 0; index < probabilities.length; index++) {
                Double probability = probabilities[index];
                if (probability == null || !Double.isFinite(probability) || probability < 0 || probability > 1) {
                    throw new InvalidContextException();
                }
                total += probability;
                if (probability > probabilities[highest]) highest = index;
            }
            if (Math.abs(total - 1) > 0.00000001
                    || risk.riskClass() != Investigation.Priority.values()[highest]) throw new InvalidContextException();
        }
        var forecast = data.forecast();
        if (forecast.coverage() == AnalyticsContextRequest.ForecastCoverage.UNAVAILABLE) {
            if (!forecast.days().isEmpty()) throw new InvalidContextException();
        } else {
            if (forecast.days().size() != 14) throw new InvalidContextException();
            for (int index = 0; index < 14; index++) {
                var day = forecast.days().get(index);
                if (day.horizon() != index + 1 || !day.targetDate().equals(data.asOf().plusDays(index + 1))
                        || !Double.isFinite(day.predictedUnits())) throw new InvalidContextException();
            }
        }
    }

    public static class InvalidContextException extends RuntimeException {}
    public static class ContextConflictException extends RuntimeException {}
}
