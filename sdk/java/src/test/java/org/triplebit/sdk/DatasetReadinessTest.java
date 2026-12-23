package org.triplebit.sdk;

import static org.junit.jupiter.api.Assertions.*;
import org.junit.jupiter.api.Test;
import java.math.BigInteger;
import java.nio.charset.StandardCharsets;

class DatasetReadinessTest {
    static final String GOOD="{\"status\":\"ready\",\"check\":\"metadata\",\"graphs\":2,\"named_graphs\":1,\"wal_segments\":18446744073709551615,\"version\":\"1-2\"}";
    static final String BAD="{\"status\":\"not_ready\",\"check\":\"metadata\",\"reason\":\"stale_dataset\"}";
    static DatasetReadiness read(int status,String data) throws ServiceException {
        return Results.datasetReadiness(status,data.getBytes(StandardCharsets.UTF_8));
    }
    @Test void exactCountersAndUnavailable() throws Exception {
        assertEquals(new DatasetReadiness(true,null,BigInteger.TWO,BigInteger.ONE,new BigInteger("18446744073709551615"),"1-2"),read(200,GOOD));
        assertNull(read(200,GOOD.replace(",\"version\":\"1-2\"","")).version());
        assertEquals(new DatasetReadiness(false,"stale_dataset",null,null,null,null),read(503,BAD));
        for(String bad:new String[]{GOOD.replace("\"graphs\":2","\"graphs\":3"),GOOD.replace("\"graphs\":2","\"graphs\":2.0"),
                GOOD.replace("18446744073709551615","18446744073709551616"),GOOD.replace("\"graphs\":2","\"graphs\":2,\"graphs\":2"),
                GOOD.replace("\"version\":\"1-2\"","\"version\":null"),BAD}){
            assertEquals("response_format",assertThrows(ServiceException.class,()->read(200,bad)).code());
        }
        assertEquals("response_format",assertThrows(ServiceException.class,()->read(503,GOOD)).code());
        assertEquals("response_format",assertThrows(ServiceException.class,()->read(503,BAD.replace("stale_dataset","unknown"))).code());
    }
}
