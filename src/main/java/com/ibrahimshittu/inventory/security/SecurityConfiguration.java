package com.ibrahimshittu.inventory.security;

import jakarta.servlet.DispatcherType;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.userdetails.User;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.provisioning.InMemoryUserDetailsManager;
import org.springframework.security.web.SecurityFilterChain;

@Configuration
public class SecurityConfiguration {

    @Bean
    @org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication
    SecurityFilterChain securityFilterChain(HttpSecurity http) throws Exception {
        http.authorizeHttpRequests(authorize -> authorize
                // Allow internal error rendering without changing an original 400/404 to 401.
                .dispatcherTypeMatchers(DispatcherType.ERROR).permitAll()
                // Only the static interface is public. Its API calls still require
                // credentials, CSRF protection on writes and server-side permissions.
                .requestMatchers(HttpMethod.GET, "/", "/index.html", "/styles.css", "/app.js", "/favicon.svg").permitAll()
                .requestMatchers(HttpMethod.GET, "/actuator/health", "/actuator/health/liveness",
                        "/actuator/health/readiness").permitAll()
                .requestMatchers("/operations/**").hasRole("MANAGER")
                .requestMatchers("/actuator/metrics", "/actuator/metrics/**", "/actuator/prometheus").hasRole("MANAGER")
                .requestMatchers("/api/me", "/csrf", "/investigations", "/investigations/**").authenticated()
                .anyRequest().denyAll());

        http.httpBasic(Customizer.withDefaults());

        // Basic credentials are checked on each request. CSRF protection remains
        // enabled: browsers can automatically resend Basic credentials too.
        // CSRF uses a session cookie; the session is NOT an authentication token.
        http.sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS));
        http.csrf(Customizer.withDefaults());
        http.requestCache(cache -> cache.disable());
        http.formLogin(form -> form.disable());
        http.logout(logout -> logout.disable());

        return http.build();
    }

    @Bean
    PasswordEncoder passwordEncoder() {
        return new BCryptPasswordEncoder();
    }

    @Bean
    InMemoryUserDetailsManager users(
            PasswordEncoder encoder,
            @Value("${app.security.manager-password}") String managerPassword,
            @Value("${app.security.associate-one-password}") String associateOnePassword,
            @Value("${app.security.associate-two-password}") String associateTwoPassword) {

        // This small local account directory keeps the first security increment
        // understandable. A production identity provider can replace it later.
        return new InMemoryUserDetailsManager(
                account("manager-1", managerPassword, "MANAGER", encoder),
                account("associate-1", associateOnePassword, "ASSOCIATE", encoder),
                account("associate-2", associateTwoPassword, "ASSOCIATE", encoder));
    }

    private UserDetails account(String username, String password, String role, PasswordEncoder encoder) {
        if (password.isBlank() || password.length() < 12 || password.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 72) {
            throw new IllegalArgumentException("Account passwords must contain at least 12 characters and at most 72 UTF-8 bytes.");
        }

        return User.withUsername(username)
                .password(encoder.encode(password))
                .roles(role)
                .build();
    }
}
