import java.net.URI;
import java.math.BigInteger;
import java.util.List;
import org.triplebit.sdk.*;

class InstalledShacl {
    interface Task { void run() throws Exception; }
    static void error(Task task, int status, String code) throws Exception {
        try {
            task.run();
            throw new AssertionError("missing error: " + code);
        } catch (ServiceException failure) {
            if (failure.status() != status || !failure.code().equals(code))
                throw new AssertionError("wrong error " + failure.status() + " " + failure.code(), failure);
        }
    }
    static void require(boolean value) { if (!value) throw new AssertionError("unexpected SHACL result"); }
    public static void main(String[] args) throws Exception {
        URI uri = URI.create(args[0]);
        var client = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_OPERATOR"));
        String version = args[1], stale = args[2], named = args[3], rules = "urn:rules";
        if (args[4].equals("timeout")) {
            error(() -> client.validateShacl("DEFAULT", rules, version), 504, "timeout");
            return;
        }
        var expected = new ShaclViolation("<urn:property>", "<urn:focus>", "<urn:required>", "minCount",
                null, BigInteger.ZERO, BigInteger.ONE, null, null, null, null, null);
        require(client.validateShacl("DEFAULT", rules, version).equals(new ShaclReport(false, version, null, rules, List.of(expected))));
        var annotated = client.validateShacl("DEFAULT", "urn:messages", version).results().get(0);
        require(annotated.messages().equals(List.of("\"Required\"@en", "\"必填\"@zh")));
        require("<http://www.w3.org/ns/shacl#Warning>".equals(annotated.severity()));
        require(client.validateShacl(named, rules).equals(new ShaclReport(true, version, named, rules, List.of())));
        var choice = new ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "or",
                null, null, null, "\"7\"^^<http://www.w3.org/2001/XMLSchema#integer>", null, null,
                "<urn:choiceList>", null);
        require(client.validateShacl("DEFAULT", "urn:disjunction", version).equals(
                new ShaclReport(false, version, null, "urn:disjunction", List.of(choice))));
        require(client.validateShacl(named, "urn:disjunction", version).equals(
                new ShaclReport(true, version, named, "urn:disjunction", List.of())));
        var conjunction = new ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "and",
                null, null, null, "\"7\"^^<http://www.w3.org/2001/XMLSchema#integer>", null, null,
                "<urn:choiceList>", null);
        var exclusive = new ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "xone",
                null, null, null, "\"yes\"", null, null, "<urn:choiceList>", null);
        require(client.validateShacl("DEFAULT", "urn:logical", version).equals(
                new ShaclReport(false, version, null, "urn:logical", List.of(conjunction))));
        require(client.validateShacl(named, "urn:logical", version).equals(
                new ShaclReport(false, version, named, "urn:logical", List.of(exclusive))));
        error(() -> client.validateShacl("DEFAULT", "urn:logical", stale), 409, "stale_dataset");
        var negated = new ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "not",
                null, null, null, "\"yes\"", null, null, "<urn:stringLeaf>", null);
        require(client.validateShacl("DEFAULT", "urn:negation", version).equals(
                new ShaclReport(true, version, null, "urn:negation", List.of())));
        require(client.validateShacl(named, "urn:negation", version).equals(
                new ShaclReport(false, version, named, "urn:negation", List.of(negated))));
        error(() -> client.validateShacl("DEFAULT", "urn:negation", stale), 409, "stale_dataset");
        var nested = new ShaclViolation("<urn:nodeRule>", "<urn:focus>", "<urn:choice>", "node",
                null, null, null, "\"7\"^^<http://www.w3.org/2001/XMLSchema#integer>", null, null,
                "<urn:nested>", null);
        require(client.validateShacl("DEFAULT", "urn:nodeRules", version).equals(
                new ShaclReport(false, version, null, "urn:nodeRules", List.of(nested))));
        require(client.validateShacl(named, "urn:nodeRules", version).equals(
                new ShaclReport(true, version, named, "urn:nodeRules", List.of())));
        error(() -> client.validateShacl("DEFAULT", "urn:nodeRules", stale), 409, "stale_dataset");
        var qMin = new ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "qualifiedMinCount",
                null, BigInteger.ZERO, BigInteger.ONE, null, null, null, "<urn:stringLeaf>", null);
        var qMax = new ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "qualifiedMaxCount",
                null, BigInteger.TWO, BigInteger.ONE, null, null, null, "<urn:stringLeaf>", null);
        require(client.validateShacl("DEFAULT", "urn:qualified", version).equals(
                new ShaclReport(false, version, null, "urn:qualified", List.of(qMin))));
        require(client.validateShacl(named, "urn:qualified", version).equals(
                new ShaclReport(true, version, named, "urn:qualified", List.of())));
        require(client.validateShacl("urn:qualifiedMany", "urn:qualified", version).equals(
                new ShaclReport(false, version, "urn:qualifiedMany", "urn:qualified", List.of(qMax))));
        error(() -> client.validateShacl("DEFAULT", "urn:qualified", stale), 409, "stale_dataset");
        var excluded = new ShaclViolation("<urn:choiceRule>", "<urn:focus>", "<urn:choice>", "qualifiedMinCount",
                null, BigInteger.ZERO, BigInteger.ONE, null, null, null, "<urn:literalLeaf>", null);
        require(client.validateShacl("DEFAULT", "urn:qualifiedDisjoint", version).equals(
                new ShaclReport(true, version, null, "urn:qualifiedDisjoint", List.of())));
        require(client.validateShacl(named, "urn:qualifiedDisjoint", version).equals(
                new ShaclReport(false, version, named, "urn:qualifiedDisjoint", List.of(excluded))));
        error(() -> client.validateShacl("DEFAULT", "urn:qualifiedDisjoint", stale), 409, "stale_dataset");
        error(() -> client.validateShacl("DEFAULT", rules, stale), 409, "stale_dataset");
        error(() -> client.validateShacl("urn:missing", rules), 404, "graph_not_found");
        error(() -> client.validateShacl("DEFAULT", "urn:invalid"), 400, "invalid_shacl");
        var reader = TripleBitClient.withToken(uri, System.getenv("TB_SYNTHETIC_READ"));
        error(() -> reader.validateShacl("DEFAULT", rules), 403, "forbidden");
        error(() -> reader.validateShacl("DEFAULT", "urn:logical", version), 403, "forbidden");
        error(() -> reader.validateShacl("DEFAULT", "urn:negation", version), 403, "forbidden");
        error(() -> reader.validateShacl("DEFAULT", "urn:nodeRules", version), 403, "forbidden");
        error(() -> reader.validateShacl("DEFAULT", "urn:qualified", version), 403, "forbidden");
        error(() -> reader.validateShacl("DEFAULT", "urn:qualifiedDisjoint", version), 403, "forbidden");
        try {
            new TripleBitClient(uri).validateShacl("DEFAULT", rules);
            throw new AssertionError("anonymous validation accepted");
        } catch (IllegalArgumentException expectedError) {}
        for (String invalid : List.of("relative", "DEFAULT", rules)) {
            try {
                client.validateShacl(rules, invalid);
                throw new AssertionError("invalid shapes accepted");
            } catch (IllegalArgumentException expectedError) {}
        }
        System.out.println("Packaged Java SHACL typed reports, exact scope, authorization and errors verified");
    }
}
