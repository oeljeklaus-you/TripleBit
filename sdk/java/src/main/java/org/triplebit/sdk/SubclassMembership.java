package org.triplebit.sdk;

import java.util.List;

/** Direct and subclass-derived type membership at an exact catalog. */
public record SubclassMembership(String version, String dataGraph, String schemaGraph, List<Pair> pairs) {
    public record Pair(String entity, String classIri) {}
    public SubclassMembership { pairs = List.copyOf(pairs); }
}
