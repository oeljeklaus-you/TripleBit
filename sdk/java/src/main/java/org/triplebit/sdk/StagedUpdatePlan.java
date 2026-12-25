package org.triplebit.sdk;

import java.math.BigInteger;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.regex.Pattern;

/** Exact immutable original script and catalog fence. Contains no credentials. */
public final class StagedUpdatePlan {
    static final int MAX_FRAGMENTS = 32, MAX_FRAGMENT_BYTES = 65536, MAX_BYTES = 1048576;
    private static final Pattern VERSION = Pattern.compile("(0|[1-9][0-9]{0,19})-(0|[1-9][0-9]{0,19})");
    private final String requestId, expectedVersion, scriptSha256;
    private final int byteCount;
    private final List<byte[]> fragments;
    private final List<Prefix> prefixes;
    record Prefix(int bytes, String sha256) {}

    public static StagedUpdatePlan fromStrings(String requestId, String expectedVersion, List<String> fragments) {
        validateIdentity(requestId, expectedVersion);
        int count = count(fragments);
        var bytes = new ArrayList<byte[]>(count);
        for (int i = 0; i < count; i++) {
            String fragment = fragments.get(i);
            if (fragment == null || fragment.isEmpty() || fragment.length() > MAX_FRAGMENT_BYTES) throw invalidFragment();
            try {
                ByteBuffer buffer = StandardCharsets.UTF_8.newEncoder()
                        .onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
                        .encode(CharBuffer.wrap(fragment));
                if (buffer.remaining() > MAX_FRAGMENT_BYTES) throw invalidFragment();
                byte[] copy = new byte[buffer.remaining()];
                buffer.get(copy);
                bytes.add(copy);
            } catch (CharacterCodingException invalid) {
                throw invalidFragment();
            }
        }
        return new StagedUpdatePlan(requestId, expectedVersion, bytes);
    }

    public static StagedUpdatePlan fromBytes(String requestId, String expectedVersion, List<byte[]> fragments) {
        validateIdentity(requestId, expectedVersion);
        return new StagedUpdatePlan(requestId, expectedVersion, fragments);
    }

    private static int count(List<?> fragments) {
        if (fragments == null) throw new IllegalArgumentException("Expected 1..32 UTF-8 update fragments");
        int count = fragments.size();
        if (count < 1 || count > MAX_FRAGMENTS) throw new IllegalArgumentException("Expected 1..32 UTF-8 update fragments");
        return count;
    }

    private static IllegalArgumentException invalidFragment() {
        return new IllegalArgumentException("Each fragment must be 1..65536 valid UTF-8 bytes");
    }

    private static void validateIdentity(String id, String version) {
        if (id == null || !id.matches("[0-9a-f]{32}")) throw new IllegalArgumentException("Expected a lowercase 32-hex transaction ID");
        var match = VERSION.matcher(version == null ? "" : version);
        if (!match.matches()) throw new IllegalArgumentException("Expected the original canonical catalog version");
        BigInteger high = new BigInteger(match.group(1)), low = new BigInteger(match.group(2));
        if (high.bitLength() > 64 || low.bitLength() > 64 || high.signum() == 0 && low.signum() == 0)
            throw new IllegalArgumentException("Expected the original canonical catalog version");
    }

    private static String digest(List<byte[]> bytes) {
        try {
            var digest = MessageDigest.getInstance("SHA-256");
            for (byte[] value : bytes) digest.update(value);
            return HexFormat.of().formatHex(digest.digest());
        } catch (NoSuchAlgorithmException impossible) { throw new IllegalStateException("SHA-256 unavailable"); }
    }

    private StagedUpdatePlan(String requestId, String expectedVersion, List<byte[]> input) {
        int count = count(input), size = 0;
        var copies = new ArrayList<byte[]>(count);
        var hashes = new ArrayList<Prefix>(count + 1);
        hashes.add(new Prefix(0, digest(copies)));
        for (int i = 0; i < count; i++) {
            byte[] value = input.get(i);
            if (value == null || value.length < 1 || value.length > MAX_FRAGMENT_BYTES) throw invalidFragment();
            byte[] copy = value.clone();
            try {
                StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
                        .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(copy));
            } catch (CharacterCodingException invalid) { throw invalidFragment(); }
            size += copy.length;
            if (size > MAX_BYTES) throw new IllegalArgumentException("Complete transaction script exceeds 1 MiB");
            copies.add(copy);
            hashes.add(new Prefix(size, digest(copies)));
        }
        this.requestId = requestId;
        this.expectedVersion = expectedVersion;
        this.fragments = List.copyOf(copies);
        this.prefixes = List.copyOf(hashes);
        this.byteCount = size;
        this.scriptSha256 = hashes.get(count).sha256();
    }

    public String requestId() { return requestId; }
    public String expectedVersion() { return expectedVersion; }
    public String scriptSha256() { return scriptSha256; }
    public int byteCount() { return byteCount; }
    public int fragmentCount() { return fragments.size(); }

    /** Fresh copies; mutating returned arrays cannot alter this plan. */
    public List<byte[]> fragments() { return fragments.stream().map(byte[]::clone).toList(); }
    byte[] fragment(int index) { return fragments.get(index).clone(); }
    Prefix prefix(int index) { return prefixes.get(index); }

    @Override public String toString() {
        return "StagedUpdatePlan[requestId=" + requestId + ", expectedVersion=" + expectedVersion
                + ", scriptSha256=" + scriptSha256 + ", byteCount=" + byteCount + ", fragmentCount=" + fragmentCount() + "]";
    }
}
