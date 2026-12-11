package com.ibrahimshittu.inventory.notification;

import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Component;

@Component
@ConditionalOnProperty(name = "app.messaging.publisher-enabled", havingValue = "true")
public class OutboxSchedule {

    private final OutboxPublisher publisher;

    public OutboxSchedule(OutboxPublisher publisher) {
        this.publisher = publisher;
    }

    @Scheduled(fixedDelay = 1000)
    public void publishPendingEvents() {
        // A separate bean call ensures Spring opens a transaction for each event.
        for (int count = 0; count < 5; count++) {
            if (!publisher.publishOne()) {
                break;
            }
        }
    }
}
