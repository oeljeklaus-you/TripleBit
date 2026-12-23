package org.triplebit.sdk;

import java.util.List;

/** Explicit subproperty-inherited domain/range type membership and subclass closure. */
public record SubpropertyMembership(String version, String dataGraph, String schemaGraph,
                                    List<SubclassMembership.Pair> pairs) {
    public SubpropertyMembership { pairs = List.copyOf(pairs); }
    public String profile() { return "subproperty_domain_range_subclass"; }
}
