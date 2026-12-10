package com.ibrahimshittu.inventory.investigation;

import java.time.Instant;

public record InvestigationEvent(
        long id,
        String eventType,
        String actor,
        String details,
        Instant createdAt) {
}
