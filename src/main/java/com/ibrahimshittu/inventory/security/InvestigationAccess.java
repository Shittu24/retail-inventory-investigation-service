package com.ibrahimshittu.inventory.security;

import com.ibrahimshittu.inventory.investigation.Investigation;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.security.provisioning.InMemoryUserDetailsManager;
import org.springframework.stereotype.Component;

@Component
public class InvestigationAccess {

    private final InMemoryUserDetailsManager users;

    public InvestigationAccess(InMemoryUserDetailsManager users) {
        this.users = users;
    }

    public String username() {
        return authentication().getName();
    }

    public boolean isManager() {
        return hasRole(authentication().getAuthorities(), "ROLE_MANAGER");
    }

    public void requireManager() {
        if (!isManager()) {
            throw new AccessDeniedException("Manager access required.");
        }
    }

    public void requireAccess(Investigation investigation) {
        if (isManager()) {
            return;
        }

        if (!username().equals(investigation.assignee())) {
            throw new AccessDeniedException("You do not have access to this investigation.");
        }
    }

    public void requireKnownAssociate(String username) {
        try {
            UserDetails user = users.loadUserByUsername(username);

            if (user.isEnabled() && hasRole(user.getAuthorities(), "ROLE_ASSOCIATE")) {
                return;
            }
        } catch (UsernameNotFoundException ignored) {
            // Use the same response for a nonexistent user and a non-associate.
        }

        throw new InvalidAssigneeException();
    }

    private Authentication authentication() {
        // Spring Security stores the authenticated caller in the current request's
        // security context. Never use an actor name supplied in a JSON body.
        Authentication caller = SecurityContextHolder.getContext().getAuthentication();

        if (caller == null || !caller.isAuthenticated()) {
            throw new AccessDeniedException("Authentication is required.");
        }

        boolean manager = hasRole(caller.getAuthorities(), "ROLE_MANAGER");
        boolean associate = hasRole(caller.getAuthorities(), "ROLE_ASSOCIATE");

        if (!manager && !associate) {
            throw new AccessDeniedException("A project account is required.");
        }

        return caller;
    }

    private boolean hasRole(Iterable<? extends GrantedAuthority> authorities, String requiredRole) {
        // Spring represents roles as authorities prefixed with ROLE_.
        for (GrantedAuthority authority : authorities) {
            if (authority.getAuthority().equals(requiredRole)) {
                return true;
            }
        }

        return false;
    }

    public static class InvalidAssigneeException extends RuntimeException {
    }
}
