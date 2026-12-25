package org.triplebit.sdk;

import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLEngine;
import javax.net.ssl.SSLEngineResult;
import java.io.EOFException;
import java.io.IOException;
import java.nio.ByteBuffer;

/** Bounded TLS framing over the existing one-shot, deadline-aware channel.
 * No blocking SSLSocket, extra executor, redial, or plaintext fallback. */
final class LocalTlsWire {
    private static final int BUFFER_SIZE = 64 * 1024;
    private final SSLEngine engine;
    private final Raw raw;
    private final ByteBuffer encryptedInput = ByteBuffer.allocate(BUFFER_SIZE);
    private final ByteBuffer encryptedOutput = ByteBuffer.allocate(BUFFER_SIZE);
    private final ByteBuffer plaintext = ByteBuffer.allocate(BUFFER_SIZE);

    interface Raw {
        void checkDeadline() throws IOException, InterruptedException;
        void sendRaw(ByteBuffer source) throws IOException, InterruptedException;
        int receiveRaw(ByteBuffer destination) throws IOException, InterruptedException;
    }

    LocalTlsWire(SSLContext context, int port, Raw raw) throws IOException, InterruptedException {
        this.raw = raw;
        engine = context.createSSLEngine("127.0.0.1", port);
        engine.setUseClientMode(true);
        engine.setSSLParameters(LocalTlsTrust.parameters());
        encryptedInput.limit(0);
        plaintext.limit(0);
        engine.beginHandshake();
        handshake();
        if (plaintext.hasRemaining()) throw new IOException("Unsolicited TLS application bytes");
    }

    boolean hasBufferedPlaintext() { return plaintext.hasRemaining(); }

    private void handshake() throws IOException, InterruptedException {
        while (true) {
            raw.checkDeadline();
            var before = engine.getHandshakeStatus();
            switch (before) {
                case FINISHED, NOT_HANDSHAKING -> { return; }
                case NEED_TASK -> {
                    Runnable task = engine.getDelegatedTask();
                    if (task == null) throw new IOException("TLS handshake task unavailable");
                    do {
                        raw.checkDeadline();
                        try { task.run(); }
                        catch (RuntimeException failure) { throw new IOException("TLS provider task failed"); }
                        raw.checkDeadline();
                    } while ((task = engine.getDelegatedTask()) != null);
                }
                case NEED_WRAP -> {
                    var result = wrap(ByteBuffer.allocate(0));
                    if (result.bytesProduced() == 0 && engine.getHandshakeStatus() == before)
                        throw new IOException("TLS handshake made no progress");
                }
                case NEED_UNWRAP, NEED_UNWRAP_AGAIN -> {
                    var result = unwrap();
                    if (result.getStatus() == SSLEngineResult.Status.CLOSED)
                        throw new EOFException("TLS handshake closed");
                    if (result.bytesConsumed() == 0 && result.bytesProduced() == 0
                            && engine.getHandshakeStatus() == before)
                        throw new IOException("TLS handshake made no progress");
                }
            }
        }
    }

    private SSLEngineResult wrap(ByteBuffer source) throws IOException, InterruptedException {
        raw.checkDeadline();
        encryptedOutput.clear();
        SSLEngineResult result;
        try { result = engine.wrap(source, encryptedOutput); }
        catch (RuntimeException failure) { throw new IOException("TLS output failed"); }
        if (result.getStatus() != SSLEngineResult.Status.OK)
            throw new IOException("TLS output exceeds the supported frame or is closed");
        encryptedOutput.flip();
        raw.sendRaw(encryptedOutput);
        return result;
    }

    private void refill() throws IOException, InterruptedException {
        encryptedInput.compact();
        if (!encryptedInput.hasRemaining()) throw new IOException("TLS input frame exceeds buffer");
        int read = raw.receiveRaw(encryptedInput);
        encryptedInput.flip();
        if (read < 0) throw new EOFException("TLS transport closed");
    }

    private SSLEngineResult unwrap() throws IOException, InterruptedException {
        while (true) {
            raw.checkDeadline();
            plaintext.compact();
            SSLEngineResult result;
            try { result = engine.unwrap(encryptedInput, plaintext); }
            catch (RuntimeException failure) { throw new IOException("TLS input failed"); }
            plaintext.flip();
            switch (result.getStatus()) {
                case OK, CLOSED -> { return result; }
                case BUFFER_OVERFLOW -> throw new IOException("TLS plaintext exceeds buffer");
                case BUFFER_UNDERFLOW -> {
                    var next = engine.getHandshakeStatus();
                    if (next == SSLEngineResult.HandshakeStatus.NEED_UNWRAP_AGAIN)
                        throw new IOException("TLS handshake underflow without input boundary");
                    if (next == SSLEngineResult.HandshakeStatus.NEED_WRAP
                            || next == SSLEngineResult.HandshakeStatus.NEED_TASK) return result;
                    refill();
                }
            }
        }
    }

    void send(ByteBuffer source) throws IOException, InterruptedException {
        while (source.hasRemaining()) {
            handshake();
            var result = wrap(source);
            if (result.bytesConsumed() == 0 && result.bytesProduced() == 0
                    && engine.getHandshakeStatus() == SSLEngineResult.HandshakeStatus.NOT_HANDSHAKING)
                throw new IOException("TLS write made no progress");
        }
        handshake();
    }

    int receive(ByteBuffer destination) throws IOException, InterruptedException {
        while (!plaintext.hasRemaining()) {
            raw.checkDeadline();
            if (engine.isInboundDone()) return -1;
            handshake();
            if (plaintext.hasRemaining()) break;
            var result = unwrap();
            if (result.getStatus() == SSLEngineResult.Status.CLOSED && !plaintext.hasRemaining())
                return -1;
            if (result.bytesConsumed() == 0 && result.bytesProduced() == 0
                    && engine.getHandshakeStatus() == SSLEngineResult.HandshakeStatus.NOT_HANDSHAKING)
                throw new IOException("TLS read made no progress");
        }
        int count = Math.min(destination.remaining(), plaintext.remaining());
        int limit = plaintext.limit();
        plaintext.limit(plaintext.position() + count);
        destination.put(plaintext);
        plaintext.limit(limit);
        return count;
    }
}
