package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;
import java.util.List;
import org.junit.jupiter.api.Test;

class ShaclReportTest {
    private static final String REPORT = """
        {"conforms":false,"version":"1-2","data_graph":null,"shapes_graph":"urn:rules","results":[
           {"shape":"<urn:s>","focus":"<urn:f>","path":"<urn:p>","constraint":"minCount","count":0,"bound":18446744073709551615},
           {"shape":"<urn:s>","focus":"<urn:f>","path":null,"constraint":"minLength","value":"_:b","length":null,"bound":2},
           {"shape":"<urn:s>","focus":"<urn:f>","path":"_:i","inverse_predicate":"<urn:p>","constraint":"lessThan","value":"1","expected":"<urn:q>","comparison_value":"0"}]}
        """;

    private static ShaclReport read(String report, String graph, String version) throws ServiceException {
        return Results.shaclReport(report.getBytes(StandardCharsets.UTF_8), graph, "urn:rules", version);
    }
    @Test void typedResultsAreImmutable() throws ServiceException {
        ShaclReport result = read(REPORT, null, "1-2");
        assertFalse(result.conforms());
        assertEquals(3, result.results().size());
        assertEquals(new BigInteger("18446744073709551615"), result.results().get(0).bound());
        assertNull(result.results().get(1).length());
        assertEquals("<urn:p>", result.results().get(2).inversePredicate());
        assertEquals("0", result.results().get(2).comparisonValue());
        assertThrows(UnsupportedOperationException.class, () -> result.results().clear());
        assertEquals(List.of(), result.results().get(0).messages());
        ShaclViolation annotated = read(REPORT.replace("\"count\":0", "\"count\":0,\"messages\":[\"Required\",\"必填\"]"), null, "1-2").results().get(0);
        assertEquals(List.of("Required", "必填"), annotated.messages());
        assertNull(annotated.severity());
        var severity = read(REPORT.replace("\"count\":0", "\"count\":0,\"severity\":\"<urn:custom:severity>\""), null, "1-2");
        assertEquals("<urn:custom:severity>", severity.results().get(0).severity());
        assertThrows(UnsupportedOperationException.class, () -> annotated.messages().clear());
        assertEquals(new ShaclReport(true, "1-2", "urn:data", "urn:rules", List.of()),
                read("{\"conforms\":true,\"version\":\"1-2\",\"data_graph\":\"urn:data\",\"shapes_graph\":\"urn:rules\",\"results\":[]}",
                        "urn:data", null));
    }
    @Test void logicalRuleRequiresResourceReference() throws ServiceException {
        String report = """
            {"conforms":false,"version":"1-2","data_graph":null,"shapes_graph":"urn:rules",
             "results":[{"shape":"<urn:s>","focus":"<urn:f>","path":null,"constraint":"or",
                         "value":"<urn:v>","expected":"_:list"}]}
            """;
        for (String kind : List.of("or", "and", "xone", "not", "node")) {
            String doc = report.replace("\"or\"", "\"" + kind + "\"");
            assertEquals("_:list", read(doc, null, "1-2").results().get(0).expected());
            assertEquals("<urn:list>", read(doc.replace("_:list", "<urn:list>"), null, "1-2").results().get(0).expected());
            for (String invalid : List.of(doc.replace("_:list", "relative"), doc.replace("_:list", "_:"),
                    doc.replace("\"_:list\"", "null"), doc.replace(",\"expected\":\"_:list\"", ""))) {
                assertEquals("response_format", assertThrows(ServiceException.class,
                        () -> read(invalid, null, "1-2")).code());
            }
            if (kind.equals("node")) {
                for (String invalid : List.of(doc.replace("\"expected\":\"_:list\"", "\"expected\":\"_:list\",\"count\":1"),
                        doc.replace("\"value\":\"<urn:v>\",", ""))) {
                    assertEquals("response_format", assertThrows(ServiceException.class,
                            () -> read(invalid, null, "1-2")).code());
                }
            }
        }
    }
    @Test void qualifiedCountsRequireResourceAndActualViolation() throws ServiceException {
        for (String[] example : List.of(new String[]{"qualifiedMinCount", "0", "18446744073709551615"},
                                        new String[]{"qualifiedMaxCount", "18446744073709551615", "0"})) {
            String report = ("""
                {"conforms":false,"version":"1-2","data_graph":null,"shapes_graph":"urn:rules",
                 "results":[{"shape":"<urn:s>","focus":"<urn:f>","path":"<urn:p>","constraint":"%s",
                             "count":%s,"bound":%s,"expected":"_:leaf"}]}
                """).formatted(example[0], example[1], example[2]);
            var row = read(report,null,"1-2").results().get(0);
            assertEquals(new BigInteger(example[1]),row.count());
            assertEquals(new BigInteger(example[2]),row.bound());
            assertEquals("_:leaf",row.expected());
            for (String bad : List.of(report.replace("\"count\":"+example[1],"\"count\":"+example[2]),
                report.replace("\"count\":"+example[1],"\"count\":true"),
                report.replace("\"bound\":"+example[2],"\"bound\":18446744073709551616"),
                report.replace("_:leaf","relative"), report.replace("\"_:leaf\"","null"),
                report.replace("\"expected\":\"_:leaf\"","\"expected\":\"_:leaf\",\"value\":\"<urn:v>\""),
                report.replace(",\"expected\":\"_:leaf\"",""))) {
                assertEquals("response_format",assertThrows(ServiceException.class,()->read(bad,null,"1-2")).code());
            }
        }
    }
    @Test void rejectsInvalidReportOrScope() {
        for (String bad : new String[] {REPORT.replace("false", "true"), REPORT.replace("false", "0"),
                REPORT.replace("18446744073709551615", "18446744073709551616"),
                REPORT.replace("\"count\":0", "\"count\":true"),
                REPORT.replace("\"count\":0", "\"count\":-1"),
                REPORT.replace("\"count\":0", "\"count\":0,\"count\":0"),
                REPORT.replace("\"count\":0", "\"unexpected\":0"),
                REPORT.replace("\"count\":0", "\"count\":0,\"messages\":[]"),
                REPORT.replace("\"count\":0", "\"count\":0,\"severity\":null"),
                REPORT.replace("\"count\":0", "\"count\":0,\"severity\":\"warning\""),
                REPORT.replace("\"count\":0", "\"count\":0,\"messages\":\"x\""),
                REPORT.replace("\"count\":0", "\"count\":0,\"messages\":[1]"),
                REPORT.replace("\"count\":0", "\"count\":0,\"messages\":[\"x\",\"x\"]"),
                REPORT.replace("minCount", "unknown"),
                REPORT.replace(",\"comparison_value\":\"0\"", ""),
                REPORT.replace("urn:rules", "urn:other"),
                REPORT.replace("\"data_graph\":null", "\"other\":null"),
                REPORT + "{}"}) {
            assertEquals("response_format", assertThrows(ServiceException.class, () -> read(bad, null, "1-2")).code(), bad);
        }
        assertThrows(ServiceException.class, () -> read(REPORT, "urn:other", "1-2"));
        assertThrows(ServiceException.class, () -> read(REPORT, null, "2-3"));
    }
}
