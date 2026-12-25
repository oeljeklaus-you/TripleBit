package org.triplebit.sdk;

import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLEngine;
import javax.net.ssl.SSLParameters;
import javax.net.ssl.TrustManager;
import javax.net.ssl.TrustManagerFactory;
import javax.net.ssl.X509ExtendedTrustManager;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.net.Socket;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.security.cert.CertificateException;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import java.util.List;

/** Private trust construction. No application-supplied SSLContext or hostname bypass. */
final class LocalTlsTrust {
    private static final int MAX_CA_BYTES = 1024 * 1024;

    private LocalTlsTrust() {}

    static SSLParameters parameters() {
        var parameters = new SSLParameters();
        parameters.setProtocols(new String[]{"TLSv1.3", "TLSv1.2"});
        parameters.setEndpointIdentificationAlgorithm("HTTPS");
        return parameters;
    }

    static SSLContext context(Path caFile) throws IOException {
        try {
            KeyStore trust = null;
            if (caFile != null) {
                if (!Files.isRegularFile(caFile)) throw new IOException("Expected a regular TLS CA file");
                byte[] bundle;
                try (var input = Files.newInputStream(caFile)) {
                    bundle = input.readNBytes(MAX_CA_BYTES + 1);
                }
                if (bundle.length == 0 || bundle.length > MAX_CA_BYTES)
                    throw new IOException("TLS CA bundle must be 1..1048576 bytes");
                var certificates = CertificateFactory.getInstance("X.509")
                        .generateCertificates(new ByteArrayInputStream(bundle));
                if (certificates.isEmpty()) throw new IOException("Expected a TLS CA certificate");
                trust = KeyStore.getInstance(KeyStore.getDefaultType());
                trust.load(null, null);
                int index = 0;
                for (var certificate : certificates) {
                    if (!(certificate instanceof X509Certificate))
                        throw new IOException("Expected X.509 TLS CA certificates");
                    trust.setCertificateEntry("triplebit-ca-" + index++, certificate);
                }
            }
            var factory = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
            factory.init(trust); // null selects the runtime's standard trust store
            for (var manager : factory.getTrustManagers()) {
                if (manager instanceof X509ExtendedTrustManager x509) {
                    var context = SSLContext.getInstance("TLS");
                    context.init(null, new TrustManager[]{new LoopbackTrust(x509)}, null);
                    return context;
                }
            }
            throw new IOException("No verifying TLS trust manager is available");
        } catch (GeneralSecurityException error) {
            throw new IOException("Cannot initialize local TLS trust");
        }
    }

    private static final class LoopbackTrust extends X509ExtendedTrustManager {
        private final X509ExtendedTrustManager delegate;

        LoopbackTrust(X509ExtendedTrustManager delegate) { this.delegate = delegate; }

        private static void exactIp(X509Certificate[] chain) throws CertificateException {
            // Enforce the IP SAN independently of HttpClient/JVM endpoint
            // verification switches. A common name or DNS SAN is not an IP SAN.
            if (chain != null && chain.length > 0) {
                var names = chain[0].getSubjectAlternativeNames();
                if (names != null) {
                    for (List<?> name : names) {
                        if (name.size() == 2 && Integer.valueOf(7).equals(name.get(0))
                                && "127.0.0.1".equals(name.get(1))) return;
                    }
                }
            }
            throw new CertificateException("TLS server requires an exact numeric loopback IP SAN");
        }

        @Override public void checkServerTrusted(X509Certificate[] chain, String authType)
                throws CertificateException {
            delegate.checkServerTrusted(chain, authType);
            exactIp(chain);
        }

        @Override public void checkServerTrusted(X509Certificate[] chain, String authType, Socket socket)
                throws CertificateException {
            delegate.checkServerTrusted(chain, authType, socket);
            exactIp(chain);
        }

        @Override public void checkServerTrusted(X509Certificate[] chain, String authType, SSLEngine engine)
                throws CertificateException {
            delegate.checkServerTrusted(chain, authType, engine);
            exactIp(chain);
        }

        @Override public void checkClientTrusted(X509Certificate[] chain, String authType)
                throws CertificateException { delegate.checkClientTrusted(chain, authType); }

        @Override public void checkClientTrusted(X509Certificate[] chain, String authType, Socket socket)
                throws CertificateException { delegate.checkClientTrusted(chain, authType, socket); }

        @Override public void checkClientTrusted(X509Certificate[] chain, String authType, SSLEngine engine)
                throws CertificateException { delegate.checkClientTrusted(chain, authType, engine); }

        @Override public X509Certificate[] getAcceptedIssuers() { return delegate.getAcceptedIssuers(); }
    }
}
