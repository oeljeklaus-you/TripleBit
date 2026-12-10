package org.triplebit.sdk;

import java.net.URI;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class ReadDatasetTest {
    @Test void protectsTheSelectedScopeFromCallerMutation() {
        var defaults = new ArrayList<>(List.of("urn:a"));
        var names = new ArrayList<>(List.of("urn:b"));
        var scope = new ReadDataset(defaults, names);
        defaults.clear();
        names.add("urn:c");
        assertEquals(List.of("urn:a"), scope.defaultGraphUris());
        assertEquals(List.of("urn:b"), scope.namedGraphUris());
        assertThrows(UnsupportedOperationException.class, scope.defaultGraphUris()::clear);
        assertThrows(UnsupportedOperationException.class, scope.namedGraphUris()::clear);
    }

    @Test void rejectsAnEmptyOrOverLimitExplicitScope() {
        var eight = Collections.nCopies(8, "urn:graph");
        assertDoesNotThrow(() -> new ReadDataset(eight, eight));
        assertThrows(IllegalArgumentException.class, () -> new ReadDataset(eight, Collections.nCopies(9, "urn:other")));
        assertThrows(IllegalArgumentException.class, () -> new ReadDataset(List.of(), List.of()));
        assertThrows(NullPointerException.class, () -> new ReadDataset(null, List.of("urn:a")));
        assertThrows(NullPointerException.class, () -> new ReadDataset(Arrays.asList("urn:a", null), List.of()));
    }

    @Test void rejectsNullScopeBeforeSendingAnUnscopedQuery() {
        var client = new TripleBitClient(URI.create("http://127.0.0.1:0"));
        assertThrows(NullPointerException.class, () -> client.select("SELECT ?s { ?s ?p ?o }", null));
        assertThrows(NullPointerException.class, () -> client.ask("ASK {}", null));
        assertThrows(NullPointerException.class, () -> client.graph("DESCRIBE <urn:a>", null));
    }
}
