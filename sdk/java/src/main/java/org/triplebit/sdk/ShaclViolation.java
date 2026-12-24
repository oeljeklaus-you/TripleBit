package org.triplebit.sdk;

import java.math.BigInteger;
import java.util.List;

/** One native SHACL finding. RDF terms retain their lexical form; fields
 * not applicable to the kind of violation are null. */
public record ShaclViolation(String shape, String focus, String path, String constraint,
                             String inversePredicate, BigInteger count, BigInteger bound,
                             String value, BigInteger length, String language,
                             String expected, String comparisonValue, List<String> messages, String severity) {
    public ShaclViolation { messages = List.copyOf(messages); }
    public ShaclViolation(String shape, String focus, String path, String constraint,
                          String inversePredicate, BigInteger count, BigInteger bound,
                          String value, BigInteger length, String language,
                          String expected, String comparisonValue, List<String> messages) {
        this(shape, focus, path, constraint, inversePredicate, count, bound, value,
             length, language, expected, comparisonValue, messages, null);
    }
    public ShaclViolation(String shape, String focus, String path, String constraint,
                          String inversePredicate, BigInteger count, BigInteger bound,
                          String value, BigInteger length, String language,
                          String expected, String comparisonValue) {
        this(shape, focus, path, constraint, inversePredicate, count, bound, value,
             length, language, expected, comparisonValue, List.of(), null);
    }
}
