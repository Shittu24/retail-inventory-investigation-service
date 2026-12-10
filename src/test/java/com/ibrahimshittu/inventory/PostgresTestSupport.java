package com.ibrahimshittu.inventory;

import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** One disposable real PostgreSQL instance per test JVM; never the developer database. */
abstract class PostgresTestSupport {
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer("postgres:17-alpine");
    static { POSTGRES.start(); }

    @DynamicPropertySource
    static void databaseProperties(DynamicPropertyRegistry registry) {
        registry.add("app.security.manager-password", () -> "test-only-password");
        registry.add("app.security.associate-one-password", () -> "test-only-password");
        registry.add("app.security.associate-two-password", () -> "test-only-password");
        registry.add("spring.datasource.url", POSTGRES::getJdbcUrl);
        registry.add("spring.datasource.username", POSTGRES::getUsername);
        registry.add("spring.datasource.password", POSTGRES::getPassword);
    }
}
