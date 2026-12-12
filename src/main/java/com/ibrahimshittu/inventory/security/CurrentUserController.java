package com.ibrahimshittu.inventory.security;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class CurrentUserController {

    private final InvestigationAccess access;

    public CurrentUserController(InvestigationAccess access) {
        this.access = access;
    }

    @GetMapping("/api/me")
    public CurrentUser currentUser() {
        // The browser uses this to present relevant controls. Hiding a button
        // is not authorization: the existing services still enforce permissions.
        return new CurrentUser(access.username(), access.isManager() ? "MANAGER" : "ASSOCIATE");
    }

    public record CurrentUser(String username, String role) {
    }
}
