package com.ibrahimshittu.inventory.investigation;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.HashMap;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class InvestigationRepository {
    private final JdbcClient jdbc;

    public InvestigationRepository(JdbcClient jdbc) { this.jdbc = jdbc; }

    public Investigation insert(CreateInvestigationRequest r) {
        return jdbc.sql("""
                INSERT INTO investigations (id, source_system, source_run_id, reconciliation_id,
                    store_id, sku, expected_quantity, counted_quantity, observed_at, description, priority)
                VALUES (:id, :source, :run, :reconciliation, :store, :sku, :expected, :counted,
                    :observed, :description, :priority)
                RETURNING *
                """)
                .param("id", UUID.randomUUID()).param("source", r.sourceSystem())
                .param("run", r.sourceRunId()).param("reconciliation", r.reconciliationId())
                .param("store", r.storeId()).param("sku", r.sku())
                .param("expected", r.expectedQuantity()).param("counted", r.countedQuantity())
                .param("observed", r.observedAt()).param("description", r.description().strip())
                .param("priority", r.priority().name()).query(InvestigationRepository::map).single();
    }

    public Optional<Investigation> find(UUID id) {
        return jdbc.sql("SELECT * FROM investigations WHERE id = :id")
                .param("id", id).query(InvestigationRepository::map).optional();
    }

    public List<Investigation> search(String storeId, String sku, Investigation.Status status,
                                      int page, int size, String visibleAssignee) {
        StringBuilder sql = new StringBuilder("SELECT * FROM investigations WHERE 1=1");
        var params = new HashMap<String, Object>();
        if (storeId != null) { sql.append(" AND store_id = :store"); params.put("store", storeId); }
        if (sku != null) { sql.append(" AND sku = :sku"); params.put("sku", sku); }
        if (status != null) { sql.append(" AND status = :status"); params.put("status", status.name()); }
        if (visibleAssignee != null) {
            sql.append(" AND assignee = :visibleAssignee");
            params.put("visibleAssignee", visibleAssignee);
        }

        sql.append(" ORDER BY created_at DESC, id DESC LIMIT :limit OFFSET :offset");
        params.put("limit", size + 1);
        params.put("offset", (long) page * size);
        return jdbc.sql(sql.toString()).params(params).query(InvestigationRepository::map).list();
    }

    private static Investigation map(ResultSet rs, int rowNum) throws SQLException {
        int expected = rs.getInt("expected_quantity"), counted = rs.getInt("counted_quantity");
        return new Investigation(rs.getObject("id", UUID.class), rs.getString("source_system"),
                rs.getString("source_run_id"), rs.getString("reconciliation_id"),
                rs.getString("store_id"), rs.getString("sku"), expected, counted, counted - expected,
                rs.getObject("observed_at", OffsetDateTime.class).toInstant(), rs.getString("description"),
                Investigation.Priority.valueOf(rs.getString("priority")),
                Investigation.Status.valueOf(rs.getString("status")),
                rs.getObject("created_at", OffsetDateTime.class).toInstant(),
                rs.getString("assignee"), rs.getString("resolution"),
                rs.getObject("resolved_at", OffsetDateTime.class) == null ? null :
                        rs.getObject("resolved_at", OffsetDateTime.class).toInstant());
    }
}
