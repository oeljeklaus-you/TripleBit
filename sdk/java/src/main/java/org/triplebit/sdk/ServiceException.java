package org.triplebit.sdk;

import java.io.IOException;

/** An HTTP error or an incompatible response from the TripleBit endpoint. */
public final class ServiceException extends IOException {
    private final int status;
    private final String code;

    ServiceException(int status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public int status() { return status; }

    public String code() { return code; }
}
