package com.ibrahimshittu.inventory.notification;

import org.springframework.amqp.core.Queue;
import org.springframework.amqp.core.QueueBuilder;
import org.springframework.boot.autoconfigure.condition.ConditionalOnExpression;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;

@Configuration
@EnableScheduling
@ConditionalOnExpression("${app.messaging.publisher-enabled:false} or ${app.messaging.worker-enabled:false}")
public class MessagingConfiguration {

    public static final String WORK_QUEUE = "investigation.resolved.v1";
    public static final String DEAD_QUEUE = "investigation.resolved.dead.v1";

    @Bean
    Queue resolutionQueue() {
        return QueueBuilder.durable(WORK_QUEUE)
                .deadLetterExchange("")
                .deadLetterRoutingKey(DEAD_QUEUE)
                .build();
    }

    @Bean
    Queue deadLetterQueue() {
        return QueueBuilder.durable(DEAD_QUEUE).build();
    }
}
