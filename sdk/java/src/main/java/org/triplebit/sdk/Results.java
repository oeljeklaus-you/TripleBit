package org.triplebit.sdk;

import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

final class Results {
    private static final ObjectMapper JSON = new ObjectMapper()
            .enable(DeserializationFeature.FAIL_ON_TRAILING_TOKENS);

    private Results() {}

    static ServiceException httpError(int status, byte[] body) {
        try {
            JsonNode error = JSON.readTree(body);
            if (error.path("code").isTextual() && error.path("message").isTextual()) {
                return new ServiceException(status, error.get("code").textValue(), error.get("message").textValue());
            }
        } catch (IOException ignored) {
            // A proxy may supply an HTML or empty error page.
        }
        return new ServiceException(status, "http_error", "HTTP " + status);
    }

    private static ServiceException invalid(String message) {
        return new ServiceException(200, "response_format", message);
    }

    private static JsonNode json(byte[] body) throws ServiceException {
        try {
            return JSON.readTree(body);
        } catch (IOException cause) {
            ServiceException error = invalid("Invalid SPARQL Results JSON");
            error.initCause(cause);
            throw error;
        }
    }

    static boolean ask(byte[] body) throws ServiceException {
        JsonNode value = json(body).path("boolean");
        if (!value.isBoolean()) throw invalid("Expected an ASK boolean");
        return value.booleanValue();
    }

    static SelectResult select(byte[] body) throws ServiceException {
        JsonNode root = json(body);
        JsonNode variables = root.path("head").path("vars");
        JsonNode bindings = root.path("results").path("bindings");
        if (!variables.isArray() || !bindings.isArray()) throw invalid("Expected a SELECT result");
        List<String> columns = new ArrayList<>();
        Set<String> projected = new HashSet<>();
        for (JsonNode variable : variables) {
            if (!variable.isTextual() || !projected.add(variable.textValue())) throw invalid("Invalid SELECT header");
            columns.add(variable.textValue());
        }
        List<Map<String, SelectResult.Term>> rows = new ArrayList<>();
        for (JsonNode binding : bindings) {
            if (!binding.isObject()) throw invalid("Expected a SELECT binding");
            Map<String, SelectResult.Term> row = new HashMap<>();
            for (var entry : binding.properties()) {
                if (!projected.contains(entry.getKey())) throw invalid("Binding outside SELECT header");
                row.put(entry.getKey(), term(entry.getValue()));
            }
            rows.add(row);
        }
        return new SelectResult(columns, rows);
    }

    private static SelectResult.Term term(JsonNode node) throws ServiceException {
        String value = node.path("value").textValue();
        if (value == null) throw invalid("Expected an RDF lexical value");
        var kind = switch (node.path("type").asText("")) {
            case "uri" -> SelectResult.Kind.IRI;
            case "bnode" -> SelectResult.Kind.BLANK_NODE;
            case "literal" -> SelectResult.Kind.LITERAL;
            default -> throw invalid("Unknown RDF term type");
        };
        String language = optionalText(node, "xml:lang");
        String datatype = optionalText(node, "datatype");
        if ((language != null && datatype != null) ||
                (kind != SelectResult.Kind.LITERAL && (language != null || datatype != null))) {
            throw invalid("Invalid RDF term metadata");
        }
        return new SelectResult.Term(kind, value, language, datatype);
    }

    private static String optionalText(JsonNode node, String name) throws ServiceException {
        if (!node.has(name)) return null;
        if (!node.get(name).isTextual()) throw invalid("Expected text for " + name);
        return node.get(name).textValue();
    }
}
