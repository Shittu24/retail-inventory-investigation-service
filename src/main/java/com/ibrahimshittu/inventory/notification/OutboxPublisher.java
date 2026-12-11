package com.ibrahimshittu.inventory.notification;

import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import io.micrometer.core.instrument.MeterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.amqp.core.MessageBuilder;
import org.springframework.amqp.core.MessageDeliveryMode;
import org.springframework.amqp.rabbit.connection.CorrelationData;
import org.springframework.amqp.rabbit.core.RabbitTemplate;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
@ConditionalOnProperty(name = "app.messaging.publisher-enabled", havingValue = "true")
public class OutboxPublisher {

    private static final Logger logger = LoggerFactory.getLogger(OutboxPublisher.class);
    private final JdbcClient jdbc;
    private final RabbitTemplate rabbit;
    private final MeterRegistry metrics;

    public OutboxPublisher(JdbcClient jdbc, RabbitTemplate rabbit, MeterRegistry metrics) {
        this.jdbc = jdbc;
        this.rabbit = rabbit;
        this.metrics = metrics;
    }

    @Transactional(timeout = 10)
    public boolean publishOne() {
        // SKIP LOCKED lets two API publishers process different events safely.
        var pending = jdbc.sql("""
                SELECT event_id, request_id, attempts FROM resolution_outbox
                WHERE published_at IS NULL AND available_at <= CURRENT_TIMESTAMP
                ORDER BY available_at, created_at LIMIT 1 FOR UPDATE SKIP LOCKED
                """).query((row, number) -> new Pending(
                        row.getObject("event_id", UUID.class), row.getString("request_id"), row.getInt("attempts")))
                .optional();

        if (pending.isEmpty()) {
            return false;
        }

        Pending event = pending.get();
        try {
            var message = MessageBuilder.withBody(event.id().toString().getBytes(StandardCharsets.UTF_8))
                    .setContentType("text/plain")
                    .setDeliveryMode(MessageDeliveryMode.PERSISTENT)
                    .setMessageId(event.id().toString())
                    .setHeader("requestId", event.requestId())
                    .build();
            var confirmation = new CorrelationData(event.id().toString());
            rabbit.send("", MessagingConfiguration.WORK_QUEUE, message, confirmation);

            var result = confirmation.getFuture().get(3, TimeUnit.SECONDS);
            if (!result.isAck() || confirmation.getReturned() != null) {
                throw new IllegalStateException("Broker did not confirm a routed message");
            }

            jdbc.sql("UPDATE resolution_outbox SET published_at = CURRENT_TIMESTAMP, last_error = NULL WHERE event_id = :id")
                    .param("id", event.id()).update();
            metrics.counter("notifications.publish", "outcome", "confirmed").increment();
        } catch (Exception exception) {
            if (exception instanceof InterruptedException) {
                Thread.currentThread().interrupt();
            }
            // Retry indefinitely with a bounded delay for outages. A confirm followed
            // by a crash can cause redelivery; the worker must remain idempotent.
            long delaySeconds = Math.min(60, 1L << Math.min(event.attempts() + 1, 6));
            jdbc.sql("""
                    UPDATE resolution_outbox SET attempts = attempts + 1, available_at = :nextAttempt,
                        last_error = :error WHERE event_id = :id
                    """)
                    .param("nextAttempt", OffsetDateTime.now().plusSeconds(delaySeconds))
                    .param("error", exception.getClass().getSimpleName())
                    .param("id", event.id()).update();
            metrics.counter("notifications.publish", "outcome", "retry").increment();
            logger.warn("Notification publish delayed; eventId={} requestId={}", event.id(), event.requestId());
        }

        return true;
    }

    private record Pending(UUID id, String requestId, int attempts) {
    }
}
