package org.triplebit.sdk;

import java.io.IOException;

/** An HTTP error or an incompatible response from the TripleBit endpoint. */
public class ServiceException extends IOException {
    private final int status;
    private final String code;
    private final boolean confirmedPrecommitConflict;

    ServiceException(int status, String code, String message) {
        this(status, code, message, false);
    }

    ServiceException(int status, String code, String message, boolean confirmedPrecommitConflict) {
        super(message);
        this.status = status;
        this.code = code;
        this.confirmedPrecommitConflict = confirmedPrecommitConflict;
    }

    public int status() { return status; }

    public String code() { return code; }

    boolean confirmedPrecommitConflict() { return confirmedPrecommitConflict; }
}
