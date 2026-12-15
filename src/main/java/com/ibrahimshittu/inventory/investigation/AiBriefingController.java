package com.ibrahimshittu.inventory.investigation;

import java.time.LocalDate;
import java.util.UUID;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/investigations/{id}/ai-briefing")
public class AiBriefingController {
    private final AiBriefingService service;

    public AiBriefingController(AiBriefingService service) { this.service = service; }

    @PostMapping
    public AiBriefingService.Briefing generate(@PathVariable UUID id,
            @RequestParam(required = false) LocalDate reviewDate) {
        return service.generate(id, reviewDate);
    }
}
