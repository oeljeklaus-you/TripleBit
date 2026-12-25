import java.io.IOException;
import java.math.BigInteger;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.triplebit.sdk.*;

/** Compiled against the packaged SDK JAR; actual TLS service is owned by the Python fixture. */
public class InstalledTls {
    static final String BODY = "INSERT DATA { <urn:tls> <urn:p> \"once\" }";
    static final String RDF = "<urn:created> <urn:p> \"once\" .\n";
    static final String ID = "c".repeat(32);
    static final String LOST = "d".repeat(32);
    static final String ORDINARY = "e".repeat(32);

    interface Action { void run() throws Exception; }
    static void require(boolean value) {
        if (!value) throw new AssertionError("Java TLS fixture mismatch");
    }
    static void illegal(Action call) throws Exception {
        try { call.run(); } catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("Expected local TLS target or unsupported operation rejection");
    }
    static void error(int status, String code, Action call) throws Exception {
        try { call.run(); } catch (ServiceException expected) {
            require(expected.status() == status && expected.code().equals(code));
            return;
        }
        throw new AssertionError("Expected typed TLS API rejection");
    }
    static void unknown(String id, String code, Action call) throws Exception {
        try { call.run(); } catch (WriteOutcomeUnknownException expected) {
            require(expected.requestId().equals(id));
            if (code != null) require(expected.getCause() instanceof ServiceException problem && problem.code().equals(code));
            return;
        }
        throw new AssertionError("Expected uncertain TLS write");
    }

    static TripleBitClient client(String url, String role, Path ca) throws IOException {
        return TripleBitClient.withTlsToken(URI.create(url), Duration.ofSeconds(5),
                System.getenv("TB_SYNTHETIC_" + role), ca);
    }

    public static void main(String[] args) throws Exception {
        String mode = args[0], url = args[1];
        Path ca = Path.of(args[2]);
        String token = System.getenv("TB_SYNTHETIC_WRITE");
        var writer = client(url, "WRITE", ca);
        var reader = client(url, "READ", ca);
        switch (mode) {
            case "live" -> {
                for (String invalid : List.of("http://127.0.0.1:7878", "https://localhost:7878",
                        "https://127.0.0.2:7878", "https://127.0.0.1", "https://127.0.0.1:0",
                        "https://127.0.0.1:65536", "https://127.0.0.1:7878/v1",
                        "https://127.0.0.1:7878?x", "https://x@127.0.0.1:7878")) {
                    illegal(() -> TripleBitClient.withTlsToken(URI.create(invalid), token, ca));
                }
                illegal(() -> TripleBitClient.withToken(URI.create(url), token));
                illegal(() -> TripleBitClient.withTlsToken(URI.create(url), null, ca));
                illegal(() -> writer.update(BODY));
                error(403, "forbidden", () -> writer.cancelQuery("unsafe"));
                illegal(() -> writer.cancelQuery("../unsafe"));
                require(reader.ask("ASK { <urn:default> <urn:p> \"default\" }"));
                var page = reader.listGraphs();
                require(page.graphs().contains("urn:orders"));
                require(reader.getNamedGraph("urn:orders", page.version()).contains("<urn:start> <urn:step> <urn:middle>"));
                require(reader.select("SELECT ?o { <urn:start> <urn:step> ?o }",
                        new ReadDataset(List.of("urn:orders"), List.of())).rows().size() == 1);
                var graph = reader.graph("CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }",
                        new ReadDataset(List.of("urn:orders"), List.of()));
                require(graph.contains("<urn:middle> <urn:step> <urn:goal>"));
                require(!reader.explain("SELECT ?s { ?s <urn:p> ?o }").isBlank());
                var options = new NeighborhoodOptions("urn:orders", false, List.of("urn:step"),
                        NeighborhoodOptions.Direction.OUT, 8, 200, page.version());
                var path = reader.shortestPath("urn:start", "urn:goal", options);
                require(path.status() == ShortestPathResult.Status.FOUND && path.edges().size() == 2);
                require(reader.neighborhood("urn:start", options).edges().size() == 2);
                String version = writer.writeReceiptUsage().version();
                error(403, "forbidden", () -> reader.updateRecordedAt(BODY, ID, version));
                writer.updateRecordedAt(BODY, ID, version);
                var receipt = writer.writeReceipt(ID).orElseThrow();
                require(receipt.inserted().equals(BigInteger.ONE) && receipt.previousVersion().equals(version));
                var usage = writer.writeReceiptUsage();
                writer.updateRecordedAt(BODY, ID, version);
                require(usage.equals(writer.writeReceiptUsage()) && receipt.equals(writer.writeReceipt(ID).orElseThrow()));
                require(reader.ask("ASK { <urn:tls> <urn:p> \"once\" }"));
                String created = writer.createGraph(RDF);
                require(reader.getNamedGraph(created).equals(RDF));
                // Guarded one-shot mode shares TLS transport, framing and exact receipt semantics.
                String prior = writer.writeReceiptUsage().version();
                var guarded = writer.updateRecordedValidatedAt(
                        "INSERT DATA { <urn:focus> <urn:p> <urn:new> }", "a".repeat(32), prior,
                        "DEFAULT", "urn:rules");
                require(guarded.shaclConforms() && guarded instanceof GuardedWriteCommitted);
                require(guarded.equals(writer.updateRecordedValidatedAt(
                        "INSERT DATA { <urn:focus> <urn:p> <urn:new> }", "a".repeat(32), prior,
                        "DEFAULT", "urn:rules")));
            }
            case "lost" -> {
                String proxy = args[3], operation = args[4];
                var dropped = client(proxy, "WRITE", ca);
                if (operation.equals("create")) {
                    var before = reader.listGraphs();
                    try { dropped.createGraph("<urn:lost-create> <urn:p> \"once\" ."); }
                    catch (GraphCreationOutcomeUnknownException expected) {
                        var after = reader.listGraphs();
                        var newGraphs = after.graphs().stream().filter(name -> !before.graphs().contains(name)).toList();
                        require(newGraphs.size() == 1 && reader.getNamedGraph(newGraphs.get(0)).contains("urn:lost-create"));
                        break;
                    }
                    throw new AssertionError("Unconfirmed graph creation became success");
                }
                String version = writer.writeReceiptUsage().version();
                String id = operation.equals("ordinary") ? ORDINARY : LOST;
                String update = "INSERT DATA { <urn:" + operation + "> <urn:p> \"lost acknowledgement\" }";
                if (operation.equals("ordinary")) {
                    unknown(id, null, () -> dropped.updateRecorded(update, id));
                    var receipt = writer.writeReceipt(id).orElseThrow();
                    var before = writer.writeReceiptUsage();
                    writer.updateRecorded(update, id);
                    require(receipt.equals(writer.writeReceipt(id).orElseThrow()) && before.equals(writer.writeReceiptUsage()));
                } else {
                    unknown(id, null, () -> dropped.updateRecordedAt(update, id, version));
                    var receipt = writer.writeReceipt(id).orElseThrow();
                    var before = writer.writeReceiptUsage();
                    writer.updateRecordedAt(update, id, version);
                    require(receipt.equals(writer.writeReceipt(id).orElseThrow()) && before.equals(writer.writeReceiptUsage()));
                }
                require(reader.select("SELECT ?o { <urn:" + operation + "> <urn:p> ?o }").rows().size() == 1);
            }
            case "default" -> require(TripleBitClient.withTlsToken(URI.create(url), System.getenv("TB_SYNTHETIC_READ"))
                    .ask("ASK {}"));
            case "untrusted", "wrong" -> {
                var denied = mode.equals("untrusted")
                        ? TripleBitClient.withTlsToken(URI.create(url), token) : writer;
                try { denied.ask("ASK {}"); throw new AssertionError("Unverified TLS read"); }
                catch (IOException expected) {}
                unknown(ID, null, () -> denied.updateRecordedAt(BODY, ID, "1-1"));
            }
            case "redirect" -> {
                error(307, "redirect_refused", () -> reader.ask("ASK {}"));
                unknown(ID, "redirect_refused", () -> writer.updateRecordedAt(BODY, ID, "1-1"));
            }
            case "busy" -> error(503, "busy", () -> writer.updateRecordedAt(BODY, ID, args[3]));
            case "tls12" -> {
                writer.updateRecordedAt(BODY, ID, args[3]);
                require(writer.writeReceipt(ID).isPresent() && reader.ask("ASK { <urn:tls> <urn:p> ?o }"));
            }
            case "closed" -> unknown(ID, null, () -> writer.updateRecordedAt(BODY, ID, args[3]));
            case "timeout" -> {
                var slow = TripleBitClient.withTlsToken(URI.create(url), Duration.ofMillis(400), token, ca);
                long begin = System.nanoTime();
                unknown(ID, "timeout", () -> slow.updateRecordedAt(BODY, ID, "1-1"));
                require(System.nanoTime() - begin < Duration.ofSeconds(3).toNanos());
            }
            case "interrupt" -> {
                var marker = Path.of(args[3]);
                var failure = new AtomicReference<Throwable>();
                var worker = new Thread(() -> {
                    try {
                        writer.updateRecordedAt(BODY, ID, "1-1");
                        failure.set(new AssertionError("Interrupted call returned success"));
                    } catch (InterruptedException expected) {
                        if (!Thread.currentThread().isInterrupted())
                            failure.set(new AssertionError("Interrupted flag lost"));
                    } catch (Throwable e) { failure.set(e); }
                });
                worker.start();
                long deadline = System.nanoTime() + Duration.ofSeconds(4).toNanos();
                while (!Files.exists(marker) && System.nanoTime() < deadline) Thread.sleep(10);
                require(Files.exists(marker));
                worker.interrupt();
                worker.join(3000);
                require(!worker.isAlive());
                if (failure.get() != null) throw new AssertionError("Interrupted recorded write mismatch", failure.get());
            }
            case "oversized", "extra" -> unknown(ID, "response_format",
                    () -> writer.updateRecordedAt(BODY, ID, "1-1"));
            case "append" -> {
                require(writer.appendBoundGraph("<urn:bound> <urn:p> \"tls\" .").equals(BigInteger.ONE));
                error(403, "forbidden", () -> writer.ask("ASK {}"));
            }
            case "recorded-append" -> {
                String data = "<urn:bound2> <urn:p> \"receipt\" .", version = args[3];
                var receipt = writer.appendBoundGraphRecordedAt(data, ID, version);
                require(receipt.inserted().equals(BigInteger.ONE));
                require(receipt.equals(writer.appendBoundGraphRecordedAt(data, ID, version)));
            }
            case "export" -> {
                String rdf = reader.exportBoundGraph();
                require(rdf.contains("receipt") && rdf.contains("tls") && !rdf.contains("urn:wrong"));
                error(403, "forbidden", () -> reader.ask("ASK {}"));
            }
            default -> throw new AssertionError("Unknown fixture mode");
        }
        System.out.println("Packaged Java verified TLS " + mode + " PASS");
    }
}
