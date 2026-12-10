package com.ibrahimshittu.inventory.security;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;

import static org.junit.jupiter.api.Assertions.*;

class SecurityConfigurationTests {

    private final SecurityConfiguration configuration = new SecurityConfiguration();

    @Test
    void accountDirectoryStoresHashesAndFixedRoles() {
        var encoder = configuration.passwordEncoder();
        var users = configuration.users(encoder, "test-only-manager", "test-only-first", "test-only-second");
        var manager = users.loadUserByUsername("manager-1");
        var associate = users.loadUserByUsername("associate-1");

        assertNotEquals("test-only-manager", manager.getPassword());
        assertTrue(encoder.matches("test-only-manager", manager.getPassword()));
        assertFalse(encoder.matches("wrong-password", manager.getPassword()));
        assertEquals("ROLE_MANAGER", manager.getAuthorities().iterator().next().getAuthority());
        assertEquals("ROLE_ASSOCIATE", associate.getAuthorities().iterator().next().getAuthority());
    }

    @ParameterizedTest
    @ValueSource(strings = {"", "short", "            ",
            "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"})
    void rejectsMissingWeakOrOversizedPasswords(String password) {
        var exception = assertThrows(IllegalArgumentException.class,
                () -> configuration.users(configuration.passwordEncoder(), password,
                        "test-only-first", "test-only-second"));
        assertEquals("Account passwords must contain at least 12 characters and at most 72 UTF-8 bytes.",
                exception.getMessage());
    }
}
