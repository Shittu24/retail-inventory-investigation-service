package com.ibrahimshittu.inventory.investigation;

import java.time.Instant;
import java.util.UUID;

public record Investigation(UUID id, String sourceSystem, String sourceRunId,
        String reconciliationId, String storeId, String sku, int expectedQuantity,
        int countedQuantity, int varianceQuantity, Instant observedAt, String description,
        Priority priority, Status status, Instant createdAt) {
    public enum Priority { LOW, MEDIUM, HIGH }
    public enum Status { OPEN, IN_PROGRESS, RESOLVED }
}
