package com.ibrahimshittu.inventory.notification;

import java.util.List;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class NotificationStatusController {

    private final OutboxRepository repository;

    public NotificationStatusController(OutboxRepository repository) {
        this.repository = repository;
    }

    @GetMapping("/operations/outbox")
    public List<Map<String, Object>> outbox() {
        return repository.pendingAndRecent();
    }

    @GetMapping("/operations/notifications")
    public List<Map<String, Object>> notifications() {
        return repository.receipts();
    }
}
