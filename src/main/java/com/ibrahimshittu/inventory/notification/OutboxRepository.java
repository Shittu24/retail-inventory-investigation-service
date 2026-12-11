package com.ibrahimshittu.inventory.notification;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.slf4j.MDC;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class OutboxRepository {

    private final JdbcClient jdbc;

    public OutboxRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public void enqueueResolution(UUID investigationId) {
        String requestId = MDC.get("requestId");
        if (requestId == null) {
            requestId = UUID.randomUUID().toString();
        }

        // The caller's existing transaction also saves status and audit history.
        // We never contact RabbitMQ inside the user's resolution request.
        jdbc.sql("""
                INSERT INTO resolution_outbox (event_id, investigation_id, request_id)
                VALUES (:eventId, :investigationId, :requestId)
                """)
                .param("eventId", UUID.randomUUID())
                .param("investigationId", investigationId)
                .param("requestId", requestId)
                .update();
    }

    public List<Map<String, Object>> pendingAndRecent() {
        return jdbc.sql("""
                SELECT event_id, investigation_id, attempts, published_at, last_error, created_at
                FROM resolution_outbox ORDER BY created_at DESC, event_id DESC LIMIT 50
                """).query().listOfRows();
    }

    public List<Map<String, Object>> receipts() {
        return jdbc.sql("""
                SELECT event_id, investigation_id, request_id, recorded_at
                FROM notification_receipts ORDER BY recorded_at DESC, event_id DESC LIMIT 50
                """).query().listOfRows();
    }
}
