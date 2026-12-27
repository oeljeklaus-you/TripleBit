package org.triplebit.sdk;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;

/**
 * An exact, fully received and verified bulk TSV result. The original UTF-8
 * bytes are retained in an owner-only private temporary directory until close.
 * Use try-with-resources; no temporary path is exposed.
 */
public final class VerifiedBulkExport implements AutoCloseable {
    private final Path directory;
    private final Path file;
    private final String datasetVersion;
    private final long byteCount;
    private final String sha256;
    private InputStream stream;
    private boolean closing;
    private boolean removed;

    private VerifiedBulkExport(Path directory, String version, long bytes, String sha256) {
        this.directory = directory;
        this.file = directory.resolve("result.tsv");
        this.datasetVersion = version;
        this.byteCount = bytes;
        this.sha256 = sha256;
    }

    static VerifiedBulkExport allocate(String version, long bytes, String digest) throws IOException {
        // Unsupported POSIX permissions must fail closed, not fall back to an
        // ordinary temporary file with platform-dependent access permissions.
        Path directory = Files.createTempDirectory("triplebit-bulk-", PosixFilePermissions.asFileAttribute(
                PosixFilePermissions.fromString("rwx------")));
        return new VerifiedBulkExport(directory, version, bytes, digest);
    }

    OutputStream createOutput() throws IOException {
        Files.createFile(file, PosixFilePermissions.asFileAttribute(PosixFilePermissions.fromString("rw-------")));
        return Files.newOutputStream(file);
    }

    InputStream verificationStream() throws IOException { return Files.newInputStream(file); }

    public String datasetVersion() { return datasetVersion; }
    public long byteCount() { return byteCount; }
    public String sha256() { return sha256; }

    /** Open the verified result once; closing the result also closes this stream. */
    public synchronized InputStream openStream() throws IOException {
        if (closing || stream != null) throw new IOException("Bulk result closed or already opened");
        try { stream = Files.newInputStream(file); }
        catch (IOException error) { throw new IOException("Bulk result unavailable"); }
        return stream;
    }

    /** Close and remove the private spool; repeated close is safe. */
    @Override public synchronized void close() throws IOException {
        closing = true;
        if (removed) return;
        boolean failed = false;
        if (stream != null) {
            try { stream.close(); } catch (IOException error) { failed = true; }
        }
        try {
            Files.deleteIfExists(file);
            Files.deleteIfExists(directory);
            removed = true;
        } catch (IOException error) { failed = true; }
        if (failed) throw new IOException("Bulk result cleanup failed");
    }
}
