package org.triplebit.sdk;

import java.util.List;

/** Explicit property domain/range type membership and subclass closure. */
public record DomainRangeMembership(String version, String dataGraph, String schemaGraph,
                                    List<SubclassMembership.Pair> pairs) {
    public DomainRangeMembership { pairs = List.copyOf(pairs); }
    public String profile() { return "domain_range_subclass"; }
}
