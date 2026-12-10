package com.ibrahimshittu.inventory.investigation;

import java.time.OffsetDateTime;
import jakarta.validation.constraints.*;

public record CreateInvestigationRequest(
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String sourceSystem,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,100}") String sourceRunId,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,100}") String reconciliationId,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String storeId,
        @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String sku,
        @NotNull @Min(0) @Max(1000000000) Integer expectedQuantity,
        @NotNull @Min(0) @Max(1000000000) Integer countedQuantity,
        @NotNull OffsetDateTime observedAt,
        @NotBlank @Size(max = 2000) String description,
        @NotNull Investigation.Priority priority) {
}
