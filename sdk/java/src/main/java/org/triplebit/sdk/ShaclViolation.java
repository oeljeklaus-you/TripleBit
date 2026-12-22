package org.triplebit.sdk;

import java.math.BigInteger;

/** One native SHACL finding. RDF terms retain their lexical form; fields
 * not applicable to the kind of violation are null. */
public record ShaclViolation(String shape, String focus, String path, String constraint,
                             String inversePredicate, BigInteger count, BigInteger bound,
                             String value, BigInteger length, String language,
                             String expected, String comparisonValue) {}
