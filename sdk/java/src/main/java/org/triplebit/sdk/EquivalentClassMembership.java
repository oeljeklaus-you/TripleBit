package org.triplebit.sdk;

import java.util.List;

/** Explicit named equivalent-class and subclass membership; not general OWL inference. */
public record EquivalentClassMembership(String version, String dataGraph, String schemaGraph,
                                        List<SubclassMembership.Pair> pairs) {
    public EquivalentClassMembership { pairs = List.copyOf(pairs); }
    public String profile() { return "equivalent_class_subclass"; }
}
