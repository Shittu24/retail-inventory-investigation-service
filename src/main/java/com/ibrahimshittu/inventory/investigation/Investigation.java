package com.ibrahimshittu.inventory.investigation;

import java.time.Instant;
import java.util.UUID;

// A record is a simple response object. Java supplies its constructor and accessors.
public record Investigation(
        UUID id,
        String sourceSystem,
        String sourceRunId,
        String reconciliationId,
        String storeId,
        String sku,
        int expectedQuantity,
        int countedQuantity,
        int varianceQuantity,
        Instant observedAt,
        String description,
        Priority priority,
        Status status,
        Instant createdAt,
        String assignee,
        String resolution,
        Instant resolvedAt) {

    public enum Priority {
        LOW, MEDIUM, HIGH
    }

    public enum Status {
        OPEN, IN_PROGRESS, RESOLVED
    }
}
