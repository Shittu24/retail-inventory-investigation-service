package com.ibrahimshittu.inventory.investigation;

import java.net.URI;
import java.util.UUID;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.Pattern;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/investigations")
public class InvestigationController {
    // The controller handles HTTP; the service owns business decisions.
    private final InvestigationService service;

    public InvestigationController(InvestigationService service) {
        this.service = service;
    }

    @PostMapping
    public ResponseEntity<Investigation> create(@Valid @RequestBody CreateInvestigationRequest request) {
        Investigation result = service.create(request);
        return ResponseEntity.created(URI.create("/investigations/" + result.id())).body(result);
    }

    @GetMapping("/{id}")
    public Investigation find(@PathVariable UUID id) {
        return service.find(id);
    }

    @GetMapping
    public InvestigationService.SearchResult search(
            @RequestParam(required = false) @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String storeId,
            @RequestParam(required = false) @Pattern(regexp = "[A-Za-z0-9_-]{1,64}") String sku,
            @RequestParam(required = false) Investigation.Status status,
            @RequestParam(defaultValue = "0") @Min(0) @Max(100000) int page,
            @RequestParam(defaultValue = "20") @Min(1) @Max(100) int size) {
        return service.search(storeId, sku, status, page, size);
    }
}
