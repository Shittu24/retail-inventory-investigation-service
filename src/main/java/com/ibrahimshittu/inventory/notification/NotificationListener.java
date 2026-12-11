package com.ibrahimshittu.inventory.notification;

import java.nio.charset.StandardCharsets;
import java.util.UUID;
import org.springframework.amqp.core.Message;
import org.springframework.amqp.rabbit.annotation.RabbitListener;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;

@Component
@ConditionalOnProperty(name = "app.messaging.worker-enabled", havingValue = "true")
public class NotificationListener {

    private final NotificationRecorder recorder;

    public NotificationListener(NotificationRecorder recorder) {
        this.recorder = recorder;
    }

    @RabbitListener(queues = MessagingConfiguration.WORK_QUEUE)
    public void receive(Message message) {
        if (message.getBody().length != 36) {
            throw new IllegalArgumentException("Expected a UUID event identifier");
        }

        UUID eventId = UUID.fromString(new String(message.getBody(), StandardCharsets.UTF_8));
        recorder.record(eventId);
        // Spring acknowledges after this method returns, after the DB transaction commits.
        // Three bounded attempts precede rejection to the dead-letter queue on failure.
    }
}
