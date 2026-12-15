package com.ibrahimshittu.inventory.investigation;

import java.time.LocalDate;
import java.util.UUID;
import jakarta.validation.Valid;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/investigations/{id}/analytics-context")
public class AnalyticsContextController {
    private final AnalyticsContextService service;

    public AnalyticsContextController(AnalyticsContextService service) {
        this.service = service;
    }

    @PostMapping
    public ResponseEntity<AnalyticsContextService.Attachment> attach(
            @PathVariable UUID id, @Valid @RequestBody AnalyticsContextRequest request) {
        var result = service.attach(id, request);
        return ResponseEntity.status(result.created() ? 201 : 200).body(result);
    }

    @GetMapping
    public AnalyticsContextService.View read(@PathVariable UUID id,
                                            @RequestParam(required = false) LocalDate reviewDate) {
        return service.read(id, reviewDate);
    }
}
