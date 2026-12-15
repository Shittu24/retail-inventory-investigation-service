package com.ibrahimshittu.inventory;

import java.net.URI;
import java.net.http.*;
import java.sql.DriverManager;
import java.time.Duration;
import java.util.UUID;
import java.util.concurrent.*;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.simple.JdbcClient;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;
import static org.junit.jupiter.api.Assertions.*;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT,
        properties = "management.prometheus.metrics.export.enabled=true")
class InvestigationApiTests extends PostgresTestSupport {
    @LocalServerPort int port;
    @Autowired JdbcClient jdbc;
    @org.springframework.test.context.bean.override.mockito.MockitoBean
    com.ibrahimshittu.inventory.investigation.AiBriefingProvider aiProvider;
    private final JsonMapper json = JsonMapper.builder().build();

    @BeforeEach void clearInvestigations() { jdbc.sql("DELETE FROM notification_receipts").update(); jdbc.sql("DELETE FROM resolution_outbox").update(); jdbc.sql("DELETE FROM investigation_events").update(); jdbc.sql("DELETE FROM investigations").update(); }

    @Test void aiBriefingIsManagerOnlyAndCsrfProtected() throws Exception {
        String path = "/investigations/" + tree(post(request("ai-security"))).path("id").asText() + "/ai-briefing";
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", path, "{}", true).statusCode());
        assertEquals(403, callAs("manager-1", "test-only-password", "POST", path, "{}", false).statusCode());
        org.mockito.Mockito.verifyNoInteractions(aiProvider);
        assertEquals(503, call("POST", path, "{}").statusCode());
    }

    @Test void aiBriefingPreservesEvidenceAndUsesSharedThrottle() throws Exception {
        org.mockito.Mockito.when(aiProvider.configured()).thenReturn(true);
        org.mockito.Mockito.when(aiProvider.selectChecks(org.mockito.ArgumentMatchers.any(), org.mockito.ArgumentMatchers.anyMap()))
                .thenReturn(java.util.List.of("RECOUNT"));
        jdbc.sql("UPDATE ai_request_gate SET last_request = '-infinity'").update();
        String path = "/investigations/" + tree(post(request("ai-success"))).path("id").asText();
        String before = call("GET", path, null).body();
        var result = call("POST", path + "/ai-briefing", "{}");
        assertEquals(200, result.statusCode(), result.body());
        assertEquals("AI_ASSISTED_DRAFT", tree(result).path("status").asText());
        assertTrue(result.body().contains("Missing risk is not LOW"));
        assertEquals("COUNT", tree(result).at("/suggestedChecks/0/references/0").asText());
        assertEquals(429, call("POST", path + "/ai-briefing", "{}").statusCode());
        assertEquals(before, call("GET", path, null).body());
        assertEquals("[]", call("GET", path + "/history", null).body());
    }

    @Test void providerFailureDoesNotModifyInvestigation() throws Exception {
        org.mockito.Mockito.when(aiProvider.configured()).thenReturn(true);
        org.mockito.Mockito.when(aiProvider.selectChecks(org.mockito.ArgumentMatchers.any(), org.mockito.ArgumentMatchers.anyMap()))
                .thenThrow(new com.ibrahimshittu.inventory.investigation.AiBriefingProvider.UnavailableException());
        jdbc.sql("UPDATE ai_request_gate SET last_request = '-infinity'").update();
        String path = "/investigations/" + tree(post(request("ai-failure"))).path("id").asText();
        String before = call("GET", path, null).body();
        assertEquals(503, call("POST", path + "/ai-briefing", "{}").statusCode());
        assertEquals(before, call("GET", path, null).body());
    }

    private ObjectNode request(String reconciliation) {
        var node = json.createObjectNode();
        node.put("sourceSystem", "retail-simulator"); node.put("sourceRunId", "phase1-pilot");
        node.put("reconciliationId", reconciliation); node.put("storeId", "ST-0001");
        node.put("sku", "SKU-00001"); node.put("expectedQuantity", 92); node.put("countedQuantity", 89);
        node.put("observedAt", "2026-01-21T10:00:00Z");
        node.put("description", "Three units missing after count."); node.put("priority", "HIGH");
        return node;
    }

    private HttpResponse<String> call(String method, String path, String body) throws Exception {
        return callAs("manager-1", "test-only-password", method, path, body, true);
    }

    private HttpResponse<String> callAs(String username, String password, String method,
                                         String path, String body, boolean includeCsrf) throws Exception {
        var cookies = new java.net.CookieManager(null, java.net.CookiePolicy.ACCEPT_ALL);

        try (var client = HttpClient.newBuilder().cookieHandler(cookies)
                .connectTimeout(Duration.ofSeconds(5)).build()) {
            String authorization = "Basic " + java.util.Base64.getEncoder().encodeToString(
                    (username + ":" + password).getBytes(java.nio.charset.StandardCharsets.UTF_8));
            var builder = HttpRequest.newBuilder(URI.create("http://localhost:" + port + path))
                    .timeout(Duration.ofSeconds(20));

            if (username != null) {
                builder.header("Authorization", authorization);
            }

            if (body != null && includeCsrf) {
                var tokenRequest = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/csrf"))
                        .header("Authorization", authorization).GET().build();
                var tokenResponse = client.send(tokenRequest, HttpResponse.BodyHandlers.ofString());

                if (tokenResponse.statusCode() == 200) {
                    var token = tree(tokenResponse);
                    builder.header(token.path("headerName").asText(), token.path("token").asText());
                }
            }

            if (body == null) {
                builder.GET();
            } else {
                builder.header("Content-Type", "application/json")
                        .method(method, HttpRequest.BodyPublishers.ofString(body));
            }

            return client.send(builder.build(), HttpResponse.BodyHandlers.ofString());
        }
    }
    private HttpResponse<String> post(ObjectNode body) throws Exception {
        return call("POST", "/investigations", body.toString());
    }
    private JsonNode tree(HttpResponse<String> response) { return json.readTree(response.body()); }

    private String analyticsParent() throws Exception {
        return analyticsParent("2027-01-27T22:00:00Z");
    }

    private String analyticsParent(String observedAt) throws Exception {
        var evidence = request("phase2-" + UUID.randomUUID());
        evidence.put("sourceSystem", "phase2-reconciliation");
        evidence.put("sourceRunId", "shrink-392d-seed42-v1");
        evidence.put("observedAt", observedAt);
        return "/investigations/" + tree(post(evidence)).path("id").asText();
    }

    private ObjectNode context(String asOf) {
        var origin = java.time.LocalDate.parse(asOf);
        var node = json.createObjectNode();
        node.put("runId", "shrink-392d-seed42-v1");
        node.put("storeId", "ST-0001"); node.put("sku", "SKU-00001");
        node.put("asOf", asOf); node.put("trainingLabelsEnd", "2026-12-02");
        node.put("historySha256", "a".repeat(64)); node.put("artifactSha256", "b".repeat(64));
        var risk = node.putObject("risk");
        risk.put("coverage", "AVAILABLE"); risk.put("completedCountsLast28Days", 2);
        risk.put("modelSha256", "c".repeat(64));
        risk.put("targetStart", origin.plusDays(1).toString());
        risk.put("targetEnd", origin.plusDays(28).toString());
        risk.put("riskClass", "HIGH"); risk.put("pLow", 0.1); risk.put("pMedium", 0.2); risk.put("pHigh", 0.7);
        var forecast = node.putObject("forecast");
        forecast.put("coverage", "AVAILABLE"); forecast.put("modelSha256", "d".repeat(64));
        var days = forecast.putArray("days");
        for (int horizon = 1; horizon <= 14; horizon++) {
            var day = days.addObject(); day.put("horizon", horizon);
            day.put("targetDate", origin.plusDays(horizon).toString()); day.put("predictedUnits", 3.25);
        }
        return node;
    }

    @Test void contextIsSeparateImmutableAndIdempotent() throws Exception {
        String parent = analyticsParent(), endpoint = parent + "/analytics-context";
        var original = tree(call("GET", parent, null));
        var body = context("2027-01-27");
        assertEquals(201, call("POST", endpoint, body.toString()).statusCode());
        assertEquals(200, call("POST", endpoint, body.toString()).statusCode());
        body.put("artifactSha256", "e".repeat(64));
        assertEquals(409, call("POST", endpoint, body.toString()).statusCode());
        assertEquals(original, tree(call("GET", parent, null)));
        var view = tree(call("GET", endpoint, null));
        assertEquals("manager-1", view.path("snapshot").path("attachedBy").asText());
        assertEquals("b".repeat(64), view.path("snapshot").path("data").path("artifactSha256").asText());
    }

    @Test void contextRejectsUnrelatedRunPositionAndPhase1() throws Exception {
        String parent = analyticsParent();
        for (String field : java.util.List.of("runId", "storeId", "sku")) {
            var body = context("2027-01-27"); body.put(field, "OTHER");
            assertEquals(400, call("POST", parent + "/analytics-context", body.toString()).statusCode());
        }
        String phase1 = "/investigations/" + tree(post(request("phase1"))).path("id").asText();
        assertEquals(400, call("POST", phase1 + "/analytics-context", context("2027-01-27").toString()).statusCode());
        assertEquals("UNAVAILABLE", tree(call("GET", phase1 + "/analytics-context", null)).path("status").asText());
    }

    @Test void contextRequiresManagerCsrfAndReadOwnership() throws Exception {
        String parent = analyticsParent(), endpoint = parent + "/analytics-context";
        var body = context("2027-01-27").toString();
        assertEquals(403, callAs("manager-1", "test-only-password", "POST", endpoint, body, false).statusCode());
        call("POST", parent + "/assignment", "{\"assignee\":\"associate-1\"}");
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", endpoint, body, true).statusCode());
        assertEquals(201, call("POST", endpoint, body).statusCode());
        assertEquals(200, callAs("associate-1", "test-only-password", "GET", endpoint, null, true).statusCode());
        assertEquals(403, callAs("associate-2", "test-only-password", "GET", endpoint, null, true).statusCode());
        assertEquals(401, callAs(null, "", "GET", endpoint, null, false).statusCode());
    }

    @Test void contextNeverTurnsNoCountCoverageIntoLowRisk() throws Exception {
        String endpoint = analyticsParent("2026-12-20T22:00:00Z") + "/analytics-context";
        var body = context("2027-01-27"); var risk = (ObjectNode) body.path("risk");
        risk.put("completedCountsLast28Days", 0);
        assertEquals(400, call("POST", endpoint, body.toString()).statusCode());
        risk.put("coverage", "UNKNOWN");
        for (String key : java.util.List.of("riskClass", "pLow", "pMedium", "pHigh")) risk.putNull(key);
        assertEquals(201, call("POST", endpoint, body.toString()).statusCode());
        var view = tree(call("GET", endpoint, null));
        assertEquals("UNKNOWN", view.path("riskFreshness").asText());
        assertTrue(view.path("snapshot").path("data").path("risk").path("riskClass").isNull());
    }

    @Test void contextValidatesProbabilitiesAndCompleteForecastGrid() throws Exception {
        String endpoint = analyticsParent() + "/analytics-context";
        var body = context("2027-01-27");
        ((ObjectNode) body.path("risk")).put("pLow", 0.8);
        assertEquals(400, call("POST", endpoint, body.toString()).statusCode());
        body = context("2027-01-27");
        ((ObjectNode) body.path("risk")).put("riskClass", "LOW");
        assertEquals(400, call("POST", endpoint, body.toString()).statusCode());
        body = context("2027-01-27");
        ((ObjectNode) body.path("forecast").path("days").get(1)).put("horizon", 1);
        assertEquals(400, call("POST", endpoint, body.toString()).statusCode());
        body = context("2027-01-27");
        ((ObjectNode) body.path("forecast").path("days").get(0)).put("predictedUnits", -1);
        assertEquals(400, call("POST", endpoint, body.toString()).statusCode());
        body = context("2027-01-27");
        ((ObjectNode) body.path("forecast")).putArray("days");
        assertEquals(400, call("POST", endpoint, body.toString()).statusCode());
        ((ObjectNode) body.path("forecast")).put("coverage", "UNAVAILABLE");
        assertEquals(201, call("POST", endpoint, body.toString()).statusCode());
        assertEquals("UNAVAILABLE", tree(call("GET", endpoint, null)).path("forecastFreshness").asText());
    }

    @Test void contextRespectsHistoricalAvailabilityAndExpiry() throws Exception {
        String endpoint = analyticsParent() + "/analytics-context";
        assertEquals(400, call("POST", endpoint, context("2027-01-26").toString()).statusCode());
        var futureTraining = context("2027-01-27"); futureTraining.put("trainingLabelsEnd", "2027-02-01");
        assertEquals(400, call("POST", endpoint, futureTraining.toString()).statusCode());
        assertEquals(201, call("POST", endpoint, context("2027-01-27").toString()).statusCode());
        assertEquals(201, call("POST", endpoint, context("2027-02-10").toString()).statusCode());
        var past = tree(call("GET", endpoint + "?reviewDate=2027-01-26", null));
        assertEquals("UNAVAILABLE_AT_REVIEW_DATE", past.path("status").asText());
        assertTrue(past.path("snapshot").isNull());
        var available = tree(call("GET", endpoint + "?reviewDate=2027-01-28", null));
        assertEquals("2027-01-27", available.path("snapshot").path("data").path("asOf").asText());
        var expired = tree(call("GET", endpoint + "?reviewDate=2027-03-20", null));
        assertEquals("EXPIRED", expired.path("riskFreshness").asText());
        assertEquals("EXPIRED", expired.path("forecastFreshness").asText());
    }

    @Test void browserShellIsPublicButIdentityRequiresAuthentication() throws Exception {
        for (String path : java.util.List.of("/", "/index.html", "/styles.css", "/app.js", "/favicon.svg")) {
            assertEquals(200, callAs(null, "", "GET", path, null, false).statusCode(), path);
        }
        assertEquals(401, callAs(null, "", "GET", "/api/me", null, false).statusCode());
        var manager = tree(call("GET", "/api/me", null));
        assertEquals("manager-1", manager.path("username").asText());
        assertEquals("MANAGER", manager.path("role").asText());
        assertFalse(manager.has("password"));
        var associate = tree(callAs("associate-1", "test-only-password", "GET", "/api/me", null, false));
        assertEquals("ASSOCIATE", associate.path("role").asText());
        assertEquals("associate-1", associate.path("username").asText());
    }

    @Test void createsPersistsAndFetchesEvidence() throws Exception {
        var response = post(request("CNT-1"));
        assertEquals(201, response.statusCode());
        var saved = tree(response);
        assertEquals("OPEN", saved.path("status").asText());
        assertEquals(-3, saved.path("varianceQuantity").asInt());
        assertEquals("HIGH", saved.path("priority").asText());
        assertFalse(saved.path("createdAt").asText().isBlank());
        var location = response.headers().firstValue("Location").orElseThrow();
        assertEquals("/investigations/" + saved.path("id").asText(), location);
        var fetched = call("GET", location, null);
        assertEquals(200, fetched.statusCode()); assertEquals(saved, tree(fetched));
        // Independent connection confirms committed PostgreSQL persistence, not an in-memory map.
        try (var connection = DriverManager.getConnection(POSTGRES.getJdbcUrl(), POSTGRES.getUsername(), POSTGRES.getPassword());
             var statement = connection.prepareStatement("SELECT counted_quantity FROM investigations WHERE id = ?")) {
            statement.setObject(1, UUID.fromString(saved.path("id").asText()));
            try (var rs = statement.executeQuery()) { assertTrue(rs.next()); assertEquals(89, rs.getInt(1)); }
        }
    }

    @Test void overagesAreDiscrepanciesToo() throws Exception {
        var body=request("OVERAGE"); body.put("countedQuantity", 95);
        assertEquals(3, tree(post(body)).path("varianceQuantity").asInt());
    }

    @Test void duplicateIsConflictButAnotherRunIsIndependent() throws Exception {
        var body=request("SAME"); assertEquals(201, post(body).statusCode());
        var duplicate=post(body); assertEquals(409, duplicate.statusCode());
        assertTrue(duplicate.headers().firstValue("Content-Type").orElseThrow().contains("application/problem+json"));
        assertFalse(duplicate.body().contains("uq_investigation_source"));
        body.put("sourceRunId", "another-run"); assertEquals(201, post(body).statusCode());
        assertEquals(2L, jdbc.sql("SELECT count(*) FROM investigations").query(Long.class).single());
    }

    @Test void concurrentDuplicatesCannotCreateTwoRecords() throws Exception {
        var body=request("RACE").toString(); var gate=new CountDownLatch(1);
        try (var pool=Executors.newFixedThreadPool(2)) {
            Callable<Integer> create=() -> { gate.await(); return call("POST", "/investigations", body).statusCode(); };
            var first=pool.submit(create); var second=pool.submit(create); gate.countDown();
            var statuses=new java.util.TreeSet<Integer>();
            statuses.add(first.get(15,TimeUnit.SECONDS));statuses.add(second.get(15,TimeUnit.SECONDS));
            assertEquals(java.util.Set.of(201,409),statuses);
        }
        assertEquals(1L,jdbc.sql("SELECT count(*) FROM investigations").query(Long.class).single());
    }

    @ParameterizedTest
    @ValueSource(strings={"sourceSystem","sourceRunId","reconciliationId","storeId","sku","observedAt","description","priority","expectedQuantity","countedQuantity"})
    void requiredFieldsAreValidated(String field) throws Exception {
        var body=request("MISSING");body.remove(field);
        assertEquals(400,post(body).statusCode());
        assertEquals(0L,jdbc.sql("SELECT count(*) FROM investigations").query(Long.class).single());
    }

    @Test void rejectsInvalidBusinessInputsAndUnrecognizedFields() throws Exception {
        var body=request("INVALID");body.put("expectedQuantity", -1); assertEquals(400,post(body).statusCode());
        body=request("INVALID");body.put("countedQuantity", 92);assertEquals(400,post(body).statusCode());
        body=request("INVALID");body.put("countedQuantity", 1000000001);assertEquals(400,post(body).statusCode());
        body=request("INVALID");body.put("description", " ");assertEquals(400,post(body).statusCode());
        body=request("INVALID");body.put("description", "x".repeat(2001));assertEquals(400,post(body).statusCode());
        body=request("INVALID");body.put("storeId", "' OR 1=1 --");assertEquals(400,post(body).statusCode());
        body=request("INVALID");body.put("priority", "URGENT");assertEquals(400,post(body).statusCode());
        body=request("INVALID");body.put("status", "RESOLVED");assertEquals(400,post(body).statusCode());
        assertEquals(400,call("POST", "/investigations", "{broken").statusCode());
        assertEquals(0L,jdbc.sql("SELECT count(*) FROM investigations").query(Long.class).single());
    }

    @Test void searchesByExactFiltersAndPagesDeterministically() throws Exception {
        for(int i=0;i<3;i++) assertEquals(201,post(request("PAGE-"+i)).statusCode());
        var other=request("OTHER");other.put("storeId","ST-0002");other.put("sku","SKU-00002");post(other);
        var first=tree(call("GET","/investigations?storeId=ST-0001&sku=SKU-00001&status=OPEN&size=2",null));
        assertEquals(2,first.path("items").size());assertTrue(first.path("hasNext").asBoolean());
        var next=tree(call("GET","/investigations?storeId=ST-0001&sku=SKU-00001&status=OPEN&size=2&page=1",null));
        assertEquals(1,next.path("items").size());assertFalse(next.path("hasNext").asBoolean());
        var ids=new java.util.HashSet<String>();
        first.path("items").forEach(r->ids.add(r.path("id").asText()));
        next.path("items").forEach(r->ids.add(r.path("id").asText()));assertEquals(3,ids.size());
        assertEquals(0,tree(call("GET","/investigations?status=RESOLVED",null)).path("items").size());
        assertEquals(0,tree(call("GET","/investigations?storeId=UNKNOWN",null)).path("items").size());
    }

    @ParameterizedTest
    @ValueSource(strings={"size=0","size=101","page=-1","page=100001","page=abc","status=BOGUS","storeId=","sku="})
    void rejectsBadSearchParameters(String query) throws Exception {
        assertEquals(400,call("GET","/investigations?"+query,null).statusCode());
    }

    @Test void missingAndMalformedIdsHaveDifferentResponses() throws Exception {
        assertEquals(404,call("GET","/investigations/"+UUID.randomUUID(),null).statusCode());
        assertEquals(400,call("GET","/investigations/not-a-uuid",null).statusCode());
    }

    @Test void migrationAndDatabaseConstraintsAreReal() throws Exception {
        assertEquals(1L,jdbc.sql("SELECT count(*) FROM flyway_schema_history WHERE version='1' AND success=true").query(Long.class).single());
        var id=UUID.fromString(tree(post(request("DB-CHECK"))).path("id").asText());
        assertThrows(DataIntegrityViolationException.class,()->jdbc.sql("UPDATE investigations SET counted_quantity=expected_quantity WHERE id=:id").param("id",id).update());
        assertThrows(DataIntegrityViolationException.class,()->jdbc.sql("UPDATE investigations SET expected_quantity=-1 WHERE id=:id").param("id",id).update());
        assertEquals(89,jdbc.sql("SELECT counted_quantity FROM investigations WHERE id=:id").param("id",id).query(Integer.class).single());
    }

    @Test
    void completesWorkflowAndPreservesEvidenceAndHistory() throws Exception {
        String path = "/investigations/" + tree(post(request("WORKFLOW"))).path("id").asText();

        assertEquals(409, call("POST", path + "/start", "{}").statusCode());
        assertEquals(200, call("POST", path + "/assignment",
                "{\"assignee\":\"associate-1\"}").statusCode());
        assertEquals(204, call("POST", path + "/comments",
                "{\"text\":\"Checking the back room.\"}").statusCode());
        assertEquals(200, call("POST", path + "/start", "{}").statusCode());

        var resolved = call("POST", path + "/resolution",
                "{\"resolution\":\"  Confirmed discrepancy after recount.  \"}");
        assertEquals(200, resolved.statusCode());
        assertEquals("RESOLVED", tree(resolved).path("status").asText());
        assertEquals("Confirmed discrepancy after recount.", tree(resolved).path("resolution").asText());
        assertFalse(tree(resolved).path("resolvedAt").asText().isBlank());
        assertEquals(92, tree(resolved).path("expectedQuantity").asInt());
        assertEquals(89, tree(resolved).path("countedQuantity").asInt());

        var history = tree(call("GET", path + "/history?size=2", null));
        assertEquals(2, history.size());
        assertEquals("ASSIGNED", history.get(0).path("eventType").asText());
        assertEquals("COMMENTED", history.get(1).path("eventType").asText());
        long cursor = history.get(1).path("id").asLong();
        var remaining = tree(call("GET", path + "/history?afterId=" + cursor, null));
        assertEquals(2, remaining.size());
        assertEquals("STARTED", remaining.get(0).path("eventType").asText());
        assertEquals("RESOLVED", remaining.get(1).path("eventType").asText());

        assertEquals(409, call("POST", path + "/comments",
                "{\"text\":\"Too late\"}").statusCode());
        assertEquals(409, call("POST", path + "/assignment",
                "{\"assignee\":\"associate-2\"}").statusCode());
        assertEquals(409, call("POST", path + "/resolution",
                "{\"resolution\":\"Repeated\"}").statusCode());
        assertEquals(4, tree(call("GET", path + "/history", null)).size());
    }

    @Test
    void rejectsInvalidWorkflowRequestsWithoutHistory() throws Exception {
        String path = "/investigations/" + tree(post(request("INVALID-WORKFLOW"))).path("id").asText();

        assertEquals(409, call("POST", path + "/resolution",
                "{\"resolution\":\"Cannot skip work\"}").statusCode());
        assertEquals(400, call("POST", path + "/assignment",
                "{\"assignee\":\"\"}").statusCode());
        assertEquals(400, call("POST", path + "/comments",
                "{\"text\":\"   \"}").statusCode());
        assertEquals(400, call("POST", path + "/resolution",
                "{\"resolution\":\"\"}").statusCode());
        assertEquals(400, call("POST", path + "/start", "{\"unknown\":true}").statusCode());
        assertEquals(400, call("GET", path + "/history?size=101", null).statusCode());
        assertEquals(400, call("GET", path + "/history?afterId=-1", null).statusCode());
        assertEquals(404, call("POST", "/investigations/" + UUID.randomUUID() + "/start",
                "{}").statusCode());
        assertEquals(404, call("GET", "/investigations/" + UUID.randomUUID() + "/history", null).statusCode());
        assertEquals(0, tree(call("GET", path + "/history", null)).size());
    }

    @Test
    void reassignsWithPreviousOwnerInHistory() throws Exception {
        String path = "/investigations/" + tree(post(request("REASSIGN"))).path("id").asText();

        String first = "{\"assignee\":\"associate-1\"}";
        assertEquals(200, call("POST", path + "/assignment", first).statusCode());
        assertEquals(409, call("POST", path + "/assignment", first).statusCode());
        assertEquals(200, call("POST", path + "/assignment",
                "{\"assignee\":\"associate-2\"}").statusCode());
        var history = tree(call("GET", path + "/history", null));
        assertEquals(2, history.size());
        assertTrue(history.get(1).path("details").asText().contains("associate-1 to associate-2"));
    }

    @Test
    void concurrentStartsOnlyProduceOneTransition() throws Exception {
        String path = "/investigations/" + tree(post(request("RACE-START"))).path("id").asText();
        call("POST", path + "/assignment", "{\"assignee\":\"associate-1\"}");
        CountDownLatch ready = new CountDownLatch(1);

        try (var executor = Executors.newFixedThreadPool(2)) {
            Callable<Integer> start = () -> {
                ready.await();
                return call("POST", path + "/start", "{}").statusCode();
            };
            var first = executor.submit(start);
            var second = executor.submit(start);
            ready.countDown();

            assertEquals(java.util.Set.of(200, 409), java.util.Set.of(first.get(), second.get()));
        }

        assertEquals(2, tree(call("GET", path + "/history", null)).size());
    }

    @Test
    void rollsBackAssignmentIfHistoryCannotBeSaved() throws Exception {
        String path = "/investigations/" + tree(post(request("ROLLBACK"))).path("id").asText();
        // This temporary constraint injects a history-write failure in the test database.
        jdbc.sql("ALTER TABLE investigation_events ADD CONSTRAINT test_reject_events CHECK (event_type <> 'ASSIGNED')").update();

        try {
            assertEquals(503, call("POST", path + "/assignment",
                    "{\"assignee\":\"associate-1\"}").statusCode());
            assertTrue(tree(call("GET", path, null)).path("assignee").isNull());
            assertEquals(0, tree(call("GET", path + "/history", null)).size());
        } finally {
            jdbc.sql("ALTER TABLE investigation_events DROP CONSTRAINT test_reject_events").update();
        }
    }

    @Test
    void requiresCredentialsAndRejectsIncorrectPasswords() throws Exception {
        assertEquals(401, callAs(null, "", "GET", "/investigations", null, false).statusCode());
        assertEquals(401, callAs("manager-1", "wrong-password", "GET", "/investigations", null, false).statusCode());
        assertEquals(401, callAs("unknown-user", "test-only-password", "GET", "/investigations", null, false).statusCode());
        assertEquals(200, callAs("associate-1", "test-only-password", "GET", "/investigations", null, false).statusCode());
    }

    @Test
    void associatesCannotCreateOrAssignAndCannotReadOtherWork() throws Exception {
        String path = "/investigations/" + tree(post(request("PERMISSIONS"))).path("id").asText();
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", "/investigations",
                request("DENIED-CREATE").toString(), true).statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", path + "/assignment",
                "{\"assignee\":\"associate-1\"}", true).statusCode());

        assertEquals(200, call("POST", path + "/assignment", "{\"assignee\":\"associate-2\"}").statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "GET", path, null, false).statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "GET", path + "/history", null, false).statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", path + "/comments",
                "{\"text\":\"Not mine\"}", true).statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", path + "/start", "{}", true).statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", path + "/resolution",
                "{\"resolution\":\"Not mine\"}", true).statusCode());
        assertEquals(1, tree(call("GET", path + "/history", null)).size());
        assertEquals("OPEN", tree(call("GET", path, null)).path("status").asText());
    }

    @Test
    void assignedAssociateCanCompleteWorkWithVerifiedHistoryIdentity() throws Exception {
        String path = "/investigations/" + tree(post(request("ASSOCIATE-LIFECYCLE"))).path("id").asText();
        call("POST", path + "/assignment", "{\"assignee\":\"associate-1\"}");

        assertEquals(200, callAs("associate-1", "test-only-password", "GET", path, null, false).statusCode());
        assertEquals(204, callAs("associate-1", "test-only-password", "POST", path + "/comments",
                "{\"text\":\"Recounting\"}", true).statusCode());
        assertEquals(200, callAs("associate-1", "test-only-password", "POST", path + "/start", "{}", true).statusCode());
        assertEquals(200, callAs("associate-1", "test-only-password", "POST", path + "/resolution",
                "{\"resolution\":\"Recount confirmed shortage\"}", true).statusCode());

        var history = tree(callAs("associate-1", "test-only-password", "GET", path + "/history", null, false));
        assertEquals("manager-1", history.get(0).path("actor").asText());
        assertEquals("associate-1", history.get(1).path("actor").asText());
        assertEquals("associate-1", history.get(2).path("actor").asText());
        assertEquals("associate-1", history.get(3).path("actor").asText());
    }

    @Test
    void searchesOnlyAssignedWorkAndRevokesAccessAfterReassignment() throws Exception {
        String mine = "/investigations/" + tree(post(request("MINE"))).path("id").asText();
        String other = "/investigations/" + tree(post(request("OTHER"))).path("id").asText();
        post(request("UNASSIGNED"));
        call("POST", mine + "/assignment", "{\"assignee\":\"associate-1\"}");
        call("POST", other + "/assignment", "{\"assignee\":\"associate-2\"}");

        var result = tree(callAs("associate-1", "test-only-password", "GET",
                "/investigations?storeId=ST-0001&status=OPEN&size=1", null, false));
        assertEquals(1, result.path("items").size());
        assertEquals("associate-1", result.path("items").get(0).path("assignee").asText());
        assertFalse(result.path("hasNext").asBoolean());
        assertEquals(3, tree(call("GET", "/investigations", null)).path("items").size());

        call("POST", mine + "/assignment", "{\"assignee\":\"associate-2\"}");
        assertEquals(403, callAs("associate-1", "test-only-password", "POST", mine + "/start", "{}", true).statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "GET", mine, null, false).statusCode());
        assertEquals(0, tree(callAs("associate-1", "test-only-password", "GET",
                "/investigations", null, false)).path("items").size());
        assertEquals(200, callAs("associate-2", "test-only-password", "POST", mine + "/start", "{}", true).statusCode());
    }

    @Test
    void rejectsSpoofedActorsAndUnknownAssignees() throws Exception {
        String path = "/investigations/" + tree(post(request("SPOOF"))).path("id").asText();
        assertEquals(400, call("POST", path + "/assignment", "{\"assignee\":\"unknown-user\"}").statusCode());
        assertEquals(400, call("POST", path + "/assignment", "{\"assignee\":\"manager-1\"}").statusCode());
        assertEquals(400, call("POST", path + "/assignment",
                "{\"actor\":\"someone-else\",\"assignee\":\"associate-1\"}").statusCode());
        assertEquals(400, call("POST", path + "/comments",
                "{\"actor\":\"someone-else\",\"text\":\"Spoofed\"}").statusCode());
        assertEquals(0, tree(call("GET", path + "/history", null)).size());
    }

    @Test
    void writeRequiresCsrfTokenEvenWithValidCredentials() throws Exception {
        var response = callAs("manager-1", "test-only-password", "POST", "/investigations",
                request("NO-CSRF").toString(), false);
        assertEquals(403, response.statusCode());
        assertEquals(0, tree(call("GET", "/investigations", null)).path("items").size());
    }

    @Test
    void csrfSessionDoesNotReplaceCredentialsAndInvalidTokenIsRejected() throws Exception {
        var cookies = new java.net.CookieManager(null, java.net.CookiePolicy.ACCEPT_ALL);
        String authorization = "Basic " + java.util.Base64.getEncoder().encodeToString(
                "manager-1:test-only-password".getBytes(java.nio.charset.StandardCharsets.UTF_8));

        try (var client = HttpClient.newBuilder().cookieHandler(cookies).build()) {
            var tokenRequest = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/csrf"))
                    .header("Authorization", authorization).GET().build();
            assertEquals(200, client.send(tokenRequest, HttpResponse.BodyHandlers.ofString()).statusCode());
            assertFalse(cookies.getCookieStore().getCookies().isEmpty());

            var withoutCredentials = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/investigations"))
                    .GET().build();
            assertEquals(401, client.send(withoutCredentials, HttpResponse.BodyHandlers.ofString()).statusCode());

            var invalidToken = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/investigations"))
                    .header("Authorization", authorization)
                    .header("X-CSRF-TOKEN", "invalid-token")
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(request("INVALID-CSRF").toString())).build();
            assertEquals(403, client.send(invalidToken, HttpResponse.BodyHandlers.ofString()).statusCode());
        }

        assertEquals(0, tree(call("GET", "/investigations", null)).path("items").size());
    }

    @Test
    void metricsAreManagerOnlyAndIncludeRequestMeasurements() throws Exception {
        call("GET", "/investigations", null);
        assertEquals(401, callAs(null, "", "GET", "/actuator/metrics", null, false).statusCode());
        assertEquals(403, callAs("associate-1", "test-only-password", "GET",
                "/actuator/prometheus", null, false).statusCode());
        var metrics = call("GET", "/actuator/metrics/http.server.requests", null);
        assertEquals(200, metrics.statusCode());
        assertEquals("http.server.requests", tree(metrics).path("name").asText());
        assertTrue(call("GET", "/actuator/prometheus", null).body().contains("http_server_requests_seconds"));
    }

    @Test
    void requestIdsAreSanitizedAndReturnedEvenForUnauthorizedRequests() throws Exception {
        try (var client = HttpClient.newHttpClient()) {
            var request = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/investigations"))
                    .header("X-Request-ID", "safe-request-123").GET().build();
            var response = client.send(request, HttpResponse.BodyHandlers.ofString());
            assertEquals(401, response.statusCode());
            assertEquals("safe-request-123", response.headers().firstValue("X-Request-ID").orElseThrow());

            var invalid = HttpRequest.newBuilder(URI.create("http://localhost:" + port + "/actuator/health"))
                    .header("X-Request-ID", "invalid value").GET().build();
            var sanitized = client.send(invalid, HttpResponse.BodyHandlers.ofString());
            assertDoesNotThrow(() -> UUID.fromString(sanitized.headers().firstValue("X-Request-ID").orElseThrow()));
        }
    }

    @Test
    void resolutionAndOutboxRollBackTogether() throws Exception {
        String path = "/investigations/" + tree(post(request("OUTBOX-ROLLBACK"))).path("id").asText();
        call("POST", path + "/assignment", "{\"assignee\":\"associate-1\"}");
        call("POST", path + "/start", "{}");
        jdbc.sql("ALTER TABLE resolution_outbox ADD CONSTRAINT reject_test_event CHECK (attempts < 0)").update();

        try {
            assertEquals(503, call("POST", path + "/resolution", "{\"resolution\":\"Confirmed\"}").statusCode());
            assertEquals("IN_PROGRESS", tree(call("GET", path, null)).path("status").asText());
            assertEquals(2, tree(call("GET", path + "/history", null)).size());
            assertEquals(0, tree(call("GET", "/operations/outbox", null)).size());
        } finally {
            jdbc.sql("ALTER TABLE resolution_outbox DROP CONSTRAINT reject_test_event").update();
        }

        assertEquals(200, call("POST", path + "/resolution", "{\"resolution\":\"Confirmed\"}").statusCode());
        assertEquals(1, tree(call("GET", "/operations/outbox", null)).size());
        assertEquals(403, callAs("associate-1", "test-only-password", "GET", "/operations/outbox", null, false).statusCode());
    }
}
