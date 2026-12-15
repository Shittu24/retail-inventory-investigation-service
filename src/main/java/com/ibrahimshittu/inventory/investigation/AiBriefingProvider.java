package com.ibrahimshittu.inventory.investigation;

import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;

/** The model chooses checklist IDs. It never supplies displayed facts or executes tools. */
@Component
public class AiBriefingProvider {
    private final JsonMapper json;
    private final String key;
    private final String model;
    private final boolean enabled;
    private final URI endpoint;
    private final Duration timeout;

    @org.springframework.beans.factory.annotation.Autowired
    public AiBriefingProvider(JsonMapper json,
            @Value("${app.ai.enabled:false}") boolean enabled,
            @Value("${app.ai.key:}") String key,
            @Value("${app.ai.model:}") String model) {
        this(json, enabled, key, model, URI.create("https://api.openai.com/v1/responses"), Duration.ofSeconds(8));
    }

    // Only tests replace the endpoint. Production cannot redirect the API key to another host.
    AiBriefingProvider(JsonMapper json, boolean enabled, String key, String model, URI endpoint, Duration timeout) {
        this.json = json;
        this.enabled = enabled;
        this.key = key;
        this.model = model;
        this.endpoint = endpoint;
        this.timeout = timeout;
    }

    public boolean configured() { return enabled && !key.isBlank() && !model.isBlank(); }

    public List<String> selectChecks(Object evidence, Map<String, AiBriefingService.Check> allowed) {
        if (!configured()) throw new UnavailableException();

        var array = Map.of("type", "array", "minItems", 1, "maxItems", 3,
                "items", Map.of("type", "string", "enum", allowed.keySet()));
        var schema = Map.of("type", "object", "properties", Map.of("checks", array),
                "required", List.of("checks"), "additionalProperties", false);
        var body = Map.of("model", model, "store", false, "max_output_tokens", 600,
                "instructions", "Select up to three useful next checks in priority order from the allowed checklist. "
                        + "Use only supplied evidence. Counts do not establish theft or cause. Predictions are uncertain. "
                        + "Return checklist IDs only, never instructions or new facts. No tools are available.",
                "input", json.writeValueAsString(Map.of("evidence", evidence, "allowedChecks", allowed)),
                "text", Map.of("format", Map.of("type", "json_schema", "name", "investigation_checks",
                        "strict", true, "schema", schema)));

        // No automatic retries: a lost response may already have incurred provider cost.
        try (var client = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(5))
                .followRedirects(HttpClient.Redirect.NEVER).build()) {
            var request = HttpRequest.newBuilder(endpoint).timeout(timeout)
                    .header("Authorization", "Bearer " + key).header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(json.writeValueAsString(body))).build();
            var response = client.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() != 200 || response.body().length() > 65536) throw new UnavailableException();
            var root = json.readTree(response.body());
            if (!"completed".equals(root.path("status").asText())) throw new UnavailableException();
            String output = null;
            for (var message : root.path("output")) {
                for (var content : message.path("content")) {
                    if ("refusal".equals(content.path("type").asText())) throw new UnavailableException();
                    if ("output_text".equals(content.path("type").asText())) {
                        if (output != null) throw new UnavailableException();
                        output = content.path("text").asText();
                    }
                }
            }
            if (output == null) throw new UnavailableException();
            var selection = json.readTree(output);
            var checks = selection.path("checks");
            if (!selection.isObject() || selection.size() != 1 || !checks.isArray()
                    || checks.size() < 1 || checks.size() > 3) throw new UnavailableException();
            List<String> result = new ArrayList<>();
            for (var check : checks) {
                if (!check.isTextual() || !allowed.containsKey(check.asText()) || result.contains(check.asText())) {
                    throw new UnavailableException();
                }
                result.add(check.asText());
            }
            return List.copyOf(result);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new UnavailableException();
        } catch (Exception exception) {
            // Provider bodies, keys and raw exceptions are never returned or logged.
            throw new UnavailableException();
        }
    }

    public static class UnavailableException extends RuntimeException {}
}
