package org.triplebit.sdk;

/** An original lexical RDF IRI token, shortest hop from the seed and rank score. Never dereference as a URL. */
public record PersonalizedRankNode(String iri, int hop, double score) {}
