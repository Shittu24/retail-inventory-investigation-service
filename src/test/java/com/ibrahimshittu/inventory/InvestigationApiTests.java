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

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
class InvestigationApiTests extends PostgresTestSupport {
    @LocalServerPort int port;
    @Autowired JdbcClient jdbc;
    private final JsonMapper json = JsonMapper.builder().build();

    @BeforeEach void clearInvestigations() { jdbc.sql("DELETE FROM investigations").update(); }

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
        try (var client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5)).build()) {
            var builder = HttpRequest.newBuilder(URI.create("http://localhost:" + port + path))
                    .timeout(Duration.ofSeconds(10));
            if (body == null) builder.GET();
            else builder.header("Content-Type", "application/json")
                    .method(method, HttpRequest.BodyPublishers.ofString(body));
            return client.send(builder.build(), HttpResponse.BodyHandlers.ofString());
        }
    }
    private HttpResponse<String> post(ObjectNode body) throws Exception {
        return call("POST", "/investigations", body.toString());
    }
    private JsonNode tree(HttpResponse<String> response) { return json.readTree(response.body()); }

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
}
