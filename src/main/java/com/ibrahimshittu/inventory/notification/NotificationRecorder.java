package com.ibrahimshittu.inventory.notification;

import java.util.UUID;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class NotificationRecorder {

    private static final Logger logger = LoggerFactory.getLogger(NotificationRecorder.class);
    private final JdbcClient jdbc;
    private final MeterRegistry metrics;

    public NotificationRecorder(JdbcClient jdbc, MeterRegistry metrics) {
        this.jdbc = jdbc;
        this.metrics = metrics;
    }

    @Transactional
    public void record(UUID eventId) {
        String requestId = jdbc.sql("SELECT request_id FROM resolution_outbox WHERE event_id = :id")
                .param("id", eventId).query(String.class).optional()
                .orElseThrow(() -> new IllegalArgumentException("Unknown resolution event"));

        int inserted = jdbc.sql("""
                INSERT INTO notification_receipts (event_id, investigation_id, request_id)
                SELECT event_id, investigation_id, request_id FROM resolution_outbox WHERE event_id = :id
                ON CONFLICT (event_id) DO NOTHING
                """).param("id", eventId).update();

        metrics.counter("notifications.consume", "outcome", inserted == 1 ? "recorded" : "duplicate").increment();
        logger.info("Simulated notification handled; eventId={} requestId={} inserted={}", eventId, requestId, inserted);
        // No external email is sent. A real provider would need its own idempotency contract.
    }
}
