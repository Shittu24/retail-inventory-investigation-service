package com.ibrahimshittu.inventory.investigation;

import java.util.List;
import java.util.UUID;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

// Controllers translate HTTP requests into service calls. Business rules belong
// in WorkflowService, where they can be applied consistently in a transaction.
@RestController
@RequestMapping("/investigations/{id}")
public class WorkflowController {

    private final WorkflowService service;

    public WorkflowController(WorkflowService service) {
        this.service = service;
    }

    @PostMapping("/assignment")
    public Investigation assign(@PathVariable UUID id, @Valid @RequestBody WorkflowRequests.Assignment request) {
        return service.assign(id, request);
    }

    @PostMapping("/start")
    public Investigation start(@PathVariable UUID id, @Valid @RequestBody WorkflowRequests.Start request) {
        return service.start(id, request);
    }

    @PostMapping("/resolution")
    public Investigation resolve(@PathVariable UUID id, @Valid @RequestBody WorkflowRequests.Resolution request) {
        return service.resolve(id, request);
    }

    @PostMapping("/comments")
    public ResponseEntity<Void> comment(@PathVariable UUID id, @Valid @RequestBody WorkflowRequests.Comment request) {
        service.comment(id, request);
        return ResponseEntity.noContent().build();
    }

    @GetMapping("/history")
    public List<InvestigationEvent> history(
            @PathVariable UUID id,
            @RequestParam(defaultValue = "0") @Min(0) long afterId,
            @RequestParam(defaultValue = "20") @Min(1) @Max(100) int size) {
        return service.history(id, afterId, size);
    }
}
