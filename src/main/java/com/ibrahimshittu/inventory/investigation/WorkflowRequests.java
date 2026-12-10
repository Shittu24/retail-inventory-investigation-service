package com.ibrahimshittu.inventory.investigation;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

// Request objects keep HTTP input validation separate from workflow decisions.
public final class WorkflowRequests {

    private WorkflowRequests() {
    }

    public record Assignment(
            @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String actor,
            @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String assignee) {
    }

    public record Comment(
            @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String actor,
            @NotBlank @Size(max = 2000) String text) {
    }

    public record Start(
            @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String actor) {
    }

    public record Resolution(
            @NotBlank @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String actor,
            @NotBlank @Size(max = 2000) String resolution) {
    }
}
