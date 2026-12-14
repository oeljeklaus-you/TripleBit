package org.triplebit.sdk;

import java.io.ByteArrayOutputStream;
import java.net.http.HttpResponse;
import java.nio.ByteBuffer;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.Flow;

/** Bounds a managed-read response even when a proxy omits Content-Length. */
final class CatalogBody implements HttpResponse.BodySubscriber<byte[]> {
    private static final int MAX_BYTES = 1024 * 1024;
    private final int status;
    private final int maxBytes;
    private final String description;
    private final CompletableFuture<byte[]> result = new CompletableFuture<>();
    private final ByteArrayOutputStream body = new ByteArrayOutputStream();
    private final byte[] block = new byte[8192];
    private Flow.Subscription subscription;

    CatalogBody(int status, String description) {
        this(status, description, MAX_BYTES);
    }

    CatalogBody(int status, String description, int maxBytes) {
        this.status = status;
        this.maxBytes = maxBytes;
        this.description = description;
    }

    @Override public CompletionStage<byte[]> getBody() { return result; }

    @Override public void onSubscribe(Flow.Subscription incoming) {
        subscription = incoming;
        incoming.request(1);
    }

    @Override public void onNext(List<ByteBuffer> chunks) {
        for (ByteBuffer chunk : chunks) {
            if (chunk.remaining() > maxBytes - body.size()) {
                result.completeExceptionally(new ServiceException(status, "response_too_large",
                        description + (maxBytes == MAX_BYTES ? " exceeds 1 MiB" : " exceeds " + maxBytes + " bytes")));
                subscription.cancel();
                return;
            }
            while (chunk.hasRemaining()) {
                int count = Math.min(chunk.remaining(), block.length);
                chunk.get(block, 0, count);
                body.write(block, 0, count);
            }
        }
        subscription.request(1);
    }

    @Override public void onError(Throwable error) { result.completeExceptionally(error); }

    @Override public void onComplete() { result.complete(body.toByteArray()); }
}
