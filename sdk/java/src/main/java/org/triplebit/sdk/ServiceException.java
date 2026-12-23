package org.triplebit.sdk;

import java.io.IOException;

/** An HTTP error or an incompatible response from the TripleBit endpoint. */
public class ServiceException extends IOException {
    private final int status;
    private final String code;
    private final boolean confirmedPrecommitRefusal;

    ServiceException(int status, String code, String message) {
        this(status, code, message, false);
    }

    ServiceException(int status, String code, String message, boolean confirmedPrecommitRefusal) {
        super(message);
        this.status = status;
        this.code = code;
        this.confirmedPrecommitRefusal = confirmedPrecommitRefusal;
    }

    public int status() { return status; }

    public String code() { return code; }

    boolean confirmedPrecommitRefusal() { return confirmedPrecommitRefusal; }
    boolean confirmedPrecommitConflict() { return status == 409 && "conflict".equals(code) && confirmedPrecommitRefusal; }
}
