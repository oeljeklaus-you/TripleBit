package org.triplebit.sdk;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.PosixFilePermissions;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.HexFormat;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class VerifiedBulkExportTest {
    static final String TOKEN = "m".repeat(43), VERSION = "123-456";
    static final String QUERY = "SELECT ?s ?v WHERE { ?s <urn:p> ?v }";
    static final byte[] DATA = "?s\t?v\n<urn:Ω>\t\"01\"^^<http://www.w3.org/2001/XMLSchema#integer>\n<urn:Ω>\t\n".getBytes(StandardCharsets.UTF_8);
    static final String SHA = sha(DATA);
    static String sha(byte[] data) {
        try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(data)); }
        catch (Exception e) { throw new AssertionError(e); }
    }
    static String header(long n, String digest) {
        return "HTTP/1.1 200 OK\r\nX-TripleBit-API-Version: 1\r\nContent-Type: text/tab-separated-values; charset=utf-8\r\n"
             + "Content-Length: " + n + "\r\nX-TripleBit-Dataset-Version: " + VERSION
             + "\r\nX-TripleBit-Result-SHA256: " + digest + "\r\nCache-Control: no-store\r\n";
    }
    static long spoolCount() throws IOException {
        try (var files = Files.list(Path.of(System.getProperty("java.io.tmpdir")))) {
            return files.filter(p -> p.getFileName().toString().startsWith("triplebit-bulk-")).count();
        }
    }
    static final class Endpoint implements AutoCloseable {
        final ServerSocket server = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"));
        final AtomicReference<String> request = new AtomicReference<>();
        final AtomicReference<Throwable> error = new AtomicReference<>();
        final Thread thread;
        Endpoint(String headers, byte[] data, long pause) throws IOException {
            server.setSoTimeout(3000);
            thread = new Thread(() -> {
                try (var socket = server.accept()) {
                    socket.setSoTimeout(3000);
                    var in = socket.getInputStream(); var out = socket.getOutputStream();
                    var text = new ByteArrayOutputStream();
                    while (!text.toString(StandardCharsets.US_ASCII).endsWith("\r\n\r\n")) {
                        int b = in.read(); if (b < 0 || text.size() > 16384) throw new IOException("request");
                        text.write(b);
                    }
                    request.set(text.toString(StandardCharsets.US_ASCII));
                    int len = request.get().lines().filter(x -> x.startsWith("Content-Length: "))
                            .mapToInt(x -> Integer.parseInt(x.substring(16))).findFirst().orElseThrow();
                    if (!QUERY.equals(new String(in.readNBytes(len), StandardCharsets.UTF_8))) throw new IOException("query");
                    out.write((headers + "\r\n").getBytes(StandardCharsets.US_ASCII));
                    if (pause == -1) { out.write(data, 0, 1); out.flush(); in.read(); }
                    else if (pause > 0) { out.write(data, 0, 1); out.flush(); Thread.sleep(pause); out.write(data, 1, data.length-1); }
                    else out.write(data);
                    out.flush();
                } catch (Throwable problem) { error.set(problem); }
            });
            thread.start();
        }
        TripleBitClient client(Duration timeout) {
            return TripleBitClient.withToken(URI.create("http://127.0.0.1:" + server.getLocalPort()), timeout, TOKEN);
        }
        public void close() throws Exception { server.close(); thread.join(5000); assertFalse(thread.isAlive()); }
    }

    @Test void exactBytesMetadataAndCleanup() throws Exception {
        long before = spoolCount();
        try (var endpoint = new Endpoint(header(DATA.length, SHA), DATA, 0)) {
            var result = endpoint.client(Duration.ofSeconds(3))
                    .exportNamedQueryTsv("urn:report:%2F+&name#北京", QUERY, VERSION, "query_1");
            try (result) {
                assertEquals(VERSION, result.datasetVersion()); assertEquals(DATA.length, result.byteCount());
                assertEquals(SHA, result.sha256()); assertEquals(before+1, spoolCount());
                try (var paths = Files.list(Path.of(System.getProperty("java.io.tmpdir")))) {
                    for (Path directory : paths.filter(p -> p.getFileName().toString().startsWith("triplebit-bulk-")).toList()) {
                        assertEquals(PosixFilePermissions.fromString("rwx------"), Files.getPosixFilePermissions(directory));
                        assertEquals(PosixFilePermissions.fromString("rw-------"), Files.getPosixFilePermissions(directory.resolve("result.tsv")));
                    }
                }
                assertArrayEquals(DATA, result.openStream().readAllBytes());
                assertThrows(IOException.class, result::openStream);
            }
            result.close(); assertThrows(IOException.class, result::openStream);
            assertEquals(before, spoolCount()); assertNull(endpoint.error.get());
            assertTrue(endpoint.request.get().startsWith("POST /v1/export-query?graph=urn%3Areport%3A%252F%2B%26name%23%E5%8C%97%E4%BA%AC HTTP/1.1"));
            assertTrue(endpoint.request.get().contains("X-TripleBit-Expect-Version: "+VERSION+"\r\n"));
            assertTrue(endpoint.request.get().contains("X-TripleBit-Query-ID: query_1\r\n"));
            assertTrue(endpoint.request.get().contains("Authorization: Bearer "+TOKEN+"\r\n"));
        }
    }

    @Test void failClosedMalformedAndTruncated() throws Exception {
        long before = spoolCount();
        String h = header(DATA.length, SHA);
        for (String malformed : new String[]{h.replace("123-456","123-457"), h.replace(SHA,"0".repeat(64)),
                h.replace("Content-Length: "+DATA.length,"Content-Length: 67108865"),
                h.replace("Content-Length: "+DATA.length,"Content-Length: 0"),
                h.replace("Content-Length: "+DATA.length,"Content-Length: "+(DATA.length+1)),
                h+"Content-Length: "+DATA.length+"\r\n", h+"Transfer-Encoding: chunked\r\n",
                h+"Content-Encoding: gzip\r\n", h+"X-TripleBit-Dataset-Version: "+VERSION+"\r\n",
                h.replace("charset=utf-8", "charset=ascii"), h.replace("Cache-Control: no-store\r\n",""),
                h.replace("HTTP/1.1 200 OK","HTTP/1.1 302 Found")+"Location: /other\r\n",
                h.replace("X-TripleBit-API-Version: 1","X-TripleBit-API-Version: 2"),
                h+"X-TripleBit-Result-SHA256: "+SHA+"\r\n"}) {
            try (var endpoint = new Endpoint(malformed, DATA, 0)) {
                var e = assertThrows(ServiceException.class, () -> endpoint.client(Duration.ofSeconds(3))
                        .exportDefaultQueryTsv(QUERY, VERSION, null));
                assertFalse(e.getMessage().contains(TOKEN)); assertEquals(before, spoolCount(), malformed);
            }
        }
        byte[] invalid = {(byte)0xc0, (byte)0xaf};
        try (var endpoint = new Endpoint(header(invalid.length, sha(invalid)), invalid, 0)) {
            assertEquals("response_format", assertThrows(ServiceException.class, () -> endpoint.client(Duration.ofSeconds(3))
                .exportDefaultQueryTsv(QUERY, VERSION, null)).code());
        }
        for (String malformed : new String[]{"v\n<urn:s>\n", "?v\t?v\n", "?v\t?w\n<urn:s>\n", "?v\n<urn:s>", "?v\n<urn:s>\r\n"}) {
            byte[] bytes = malformed.getBytes(StandardCharsets.UTF_8);
            try (var endpoint = new Endpoint(header(bytes.length, sha(bytes)), bytes, 0)) {
                assertEquals("response_format", assertThrows(ServiceException.class, () -> endpoint.client(Duration.ofSeconds(3))
                        .exportDefaultQueryTsv(QUERY, VERSION, null)).code());
            }
        }
        try (var endpoint = new Endpoint(h, DATA, 600)) {
            assertEquals("timeout", assertThrows(ServiceException.class, () -> endpoint.client(Duration.ofMillis(150))
                .exportDefaultQueryTsv(QUERY, VERSION, null)).code());
        }
        assertEquals(before, spoolCount());
    }

    @Test void bodyBeyondInteractiveCapAndConfirmedRefusal() throws Exception {
        long before = spoolCount();
        // A result just larger than the ordinary interactive 16 MiB cap.
        byte[] large = ("?v\n" + ("\"" + "x".repeat(1024) + "\"\n").repeat(16400)).getBytes(StandardCharsets.UTF_8);
        assertTrue(large.length > 16 * 1024 * 1024);
        try (var endpoint = new Endpoint(header(large.length, sha(large)), large, 0);
                var result = endpoint.client(Duration.ofSeconds(15)).exportDefaultQueryTsv(QUERY, VERSION, null)) {
            assertEquals(large.length, result.byteCount());
            var digest = MessageDigest.getInstance("SHA-256");
            byte[] chunk = new byte[8192]; long count = 0;
            try (var in = result.openStream()) {
                for (int n; (n = in.read(chunk)) != -1;) { count += n; digest.update(chunk,0,n); }
            }
            assertEquals(large.length, count);
            assertEquals(sha(large), HexFormat.of().formatHex(digest.digest()));
        }
        byte[] error = ("{\"code\":\"stale_dataset\",\"message\":\"" + TOKEN + "\"}").getBytes(StandardCharsets.UTF_8);
        String headers = "HTTP/1.1 409 Conflict\r\nX-TripleBit-API-Version: 1\r\nContent-Type: application/json\r\nCache-Control: no-store\r\nContent-Length: " + error.length + "\r\n";
        try (var endpoint = new Endpoint(headers, error, 0)) {
            var refusal = assertThrows(ServiceException.class, () -> endpoint.client(Duration.ofSeconds(3))
                    .exportDefaultQueryTsv(QUERY, VERSION, null));
            assertEquals("stale_dataset", refusal.code()); assertEquals(409, refusal.status());
            assertFalse(refusal.getMessage().contains(TOKEN));
        }
        assertEquals(before, spoolCount());
    }

    @Test void interruptionWhileBodyPendingRemovesSpool() throws Exception {
        long before = spoolCount();
        try (var endpoint = new Endpoint(header(DATA.length, SHA), DATA, -1)) {
            AtomicReference<Throwable> result = new AtomicReference<>();
            Thread read = new Thread(() -> {
                try (var unexpected = endpoint.client(Duration.ofSeconds(5)).exportDefaultQueryTsv(QUERY, VERSION, null)) {
                    result.set(new AssertionError("unexpected completed read"));
                } catch (Throwable failure) { result.set(failure); }
            });
            read.start();
            long deadline = System.nanoTime() + Duration.ofSeconds(2).toNanos();
            try {
                while (spoolCount() == before && System.nanoTime() < deadline) Thread.sleep(5);
                assertEquals(before+1, spoolCount());
            } finally {
                read.interrupt(); read.join(3000);
            }
            assertFalse(read.isAlive());
            assertInstanceOf(InterruptedException.class, result.get());
            assertEquals(before, spoolCount());
        }
    }

    @Test void validateBeforeNetwork() {
        var client = TripleBitClient.withToken(URI.create("http://127.0.0.1:1"), TOKEN);
        for (String bad : new String[]{"", "relative", "urn:", "urn:bad%2", "urn:space x", "urn:\ud800", "urn:x\u0085", "urn:"+"a".repeat(2048)})
            assertThrows(IllegalArgumentException.class, () -> client.exportNamedQueryTsv(bad, QUERY, VERSION, null));
        for (String bad : new String[]{"", "\ud800", "京".repeat(22000)})
            assertThrows(IllegalArgumentException.class, () -> client.exportDefaultQueryTsv(bad, VERSION, null));
        assertThrows(IllegalArgumentException.class, () -> client.exportDefaultQueryTsv(QUERY, "v1", null));
        assertThrows(IllegalArgumentException.class, () -> client.exportDefaultQueryTsv(QUERY, VERSION, "bad\r\n"));
        assertThrows(IllegalArgumentException.class, () -> new TripleBitClient(URI.create("http://127.0.0.1:1"))
                .exportDefaultQueryTsv(QUERY, VERSION, null));
    }
}
