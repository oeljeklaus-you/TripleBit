package org.triplebit.sdk;

import java.util.regex.Pattern;

/**
 * The version and positive offset needed together to continue a graph catalog listing.
 *
 * @param version the server's catalog version token
 * @param offset the first entry of the next page, as a positive signed long
 */
public record GraphCatalogCursor(String version, long offset) {
    private static final Pattern VERSION = Pattern.compile("[0-9]{1,20}-[0-9]{1,20}");

    public GraphCatalogCursor {
        if (!validVersion(version) || offset <= 0) {
            throw new IllegalArgumentException("Invalid graph catalog cursor");
        }
    }

    static boolean validVersion(String version) {
        return version != null && VERSION.matcher(version).matches();
    }
}
