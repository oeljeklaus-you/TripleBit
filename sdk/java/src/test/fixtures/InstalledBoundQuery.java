import org.triplebit.sdk.*;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Path;
import java.time.Duration;
import java.util.*;

public class InstalledBoundQuery {
    static final String ALPHA=System.getenv("TB_SYNTHETIC_ALPHA");
    static final String ASK="ASK { <urn:a> <urn:p> <urn:b> }";
    static final String SELECT="SELECT ?s (EXISTS { ?s <urn:p> <urn:b> } AS ?has) ?local { VALUES ?s { <urn:a> <urn:a> <urn:b> UNDEF } }";
    static final String BOOLEAN="<http://www.w3.org/2001/XMLSchema#boolean>";
    interface Action { void call() throws Exception; }
    static void require(boolean ok) {if(!ok)throw new AssertionError("Bound graph query contract mismatch");}
    static TripleBitClient client(String url,String token,String ca,Duration timeout) throws IOException {
        var uri=URI.create(url);
        return url.startsWith("https:") ? TripleBitClient.withTlsToken(uri,timeout,token,ca.equals("-")?null:Path.of(ca))
                : TripleBitClient.withToken(uri,timeout,token);
    }
    static void error(int status,String code,Action action) throws Exception {
        try {action.call();}
        catch(ServiceException problem) {
            require((status<0 || problem.status()==status) && (code==null || problem.code().equals(code))
                    && problem.getCause()==null && !problem.toString().contains(ALPHA));
            return;
        }
        throw new AssertionError("Expected sanitized bound query failure");
    }
    static void illegal(Action action) throws Exception {
        try {action.call();} catch(IllegalArgumentException expected){return;}
        throw new AssertionError("Expected local validation refusal");
    }
    static void exactTsv(String result) {
        var rows=result.split("\n",-1);
        require(rows.length==6&&rows[0].equals("?s\t?has\t?local")&&rows[5].isEmpty());
        Map<String,Integer> actual=new HashMap<>();
        for(int i=1;i<5;i++)actual.merge(rows[i],1,Integer::sum);
        require(actual.equals(Map.of("<urn:a>\t\"true\"^^"+BOOLEAN+"\t",2,
                "<urn:b>\t\"false\"^^"+BOOLEAN+"\t",1,"\t\"true\"^^"+BOOLEAN+"\t",1)));
    }

    public static void main(String[] args) throws Exception {
        String mode=args[0],url=args[1],ca=args[2];
        var alpha=client(url,ALPHA,ca,Duration.ofSeconds(mode.equals("timeout")?3:10));
        switch(mode) {
            case "live" -> {
                var beta=client(url,System.getenv("TB_SYNTHETIC_BETA"),ca,Duration.ofSeconds(10));
                var empty=client(url,System.getenv("TB_SYNTHETIC_EMPTY"),ca,Duration.ofSeconds(10));
                var absent=client(url,System.getenv("TB_SYNTHETIC_ABSENT"),ca,Duration.ofSeconds(10));
                var large=client(url,System.getenv("TB_SYNTHETIC_LARGE"),ca,Duration.ofSeconds(10));
                var invalid=client(url,System.getenv("TB_SYNTHETIC_INVALID"),ca,Duration.ofSeconds(10));
                require(alpha.askBoundGraph(ASK));require(!beta.askBoundGraph(ASK));
                require(!alpha.askBoundGraph("ASK { <urn:only-beta> <urn:p> ?o }"));
                require(!alpha.askBoundGraph("ASK { <urn:default> <urn:p> ?o }"));
                require(!alpha.askBoundGraph("ASK { GRAPH <urn:beta> { ?s ?p ?o } }"));
                require(!alpha.askBoundGraph("ASK { GRAPH ?g { ?s ?p ?o } }"));
                require(beta.askBoundGraph("ASK { <urn:only-beta> <urn:p> ?o }"));
                require(!empty.askBoundGraph("ASK { ?s ?p ?o }"));
                require(empty.selectBoundGraphTsv("SELECT ?s WHERE { ?s ?p ?o }").equals("?s\n"));
                require(alpha.selectBoundGraphTsv("SELECT ?value { <urn:a> <urn:label> ?value }").equals("?value\n\"轴Ω\\nnew\"\n"));
                exactTsv(alpha.selectBoundGraphTsv(SELECT));
                for(String q:List.of("SELECT ?s FROM <urn:beta> { ?s ?p ?o }",
                        "ASK FROM NAMED <urn:beta> { GRAPH ?g { ?s ?p ?o } }",
                        "CONSTRUCT { ?s ?p ?o } WHERE { ?s ?p ?o }","DESCRIBE <urn:a>",
                        "INSERT DATA { <urn:new> <urn:p> <urn:o> }","SELECT {"))
                    error(400,"scoped_query",()->alpha.selectBoundGraphTsv(q));
                error(503,"graph_unavailable",()->absent.askBoundGraph(ASK));
                error(413,"result_too_large",()->large.selectBoundGraphTsv("SELECT ?value { ?s <urn:p> ?value }"));
                error(401,"unauthenticated",()->invalid.askBoundGraph(ASK));
                error(403,"forbidden",()->alpha.select("SELECT * WHERE { ?s ?p ?o }"));
                error(403,"forbidden",alpha::exportBoundGraph);
                error(403,"forbidden",alpha::listGraphs);
                error(200,"response_format",()->alpha.askBoundGraph(SELECT));
                error(200,"response_format",()->alpha.selectBoundGraphTsv(ASK));
                for(String bad:List.of("", "x".repeat(65537), "轴".repeat(22000), "\ud800"))
                    illegal(()->alpha.askBoundGraph(bad));
                illegal(()->alpha.selectBoundGraphTsv(null));
                illegal(()->new TripleBitClient(URI.create("http://127.0.0.1:1")).askBoundGraph(ASK));
                illegal(()->TripleBitClient.withToken(URI.create("http://localhost:1"),ALPHA));
                illegal(()->TripleBitClient.withTlsToken(URI.create("https://127.0.0.2:1"),ALPHA));
            }
            case "v1", "v2" -> error(404,"not_found",()->alpha.askBoundGraph(ASK));
            case "v3", "v5" -> error(403,"forbidden",()->alpha.askBoundGraph(ASK));
            case "unknown" -> error(-1,"transport_error",()->alpha.askBoundGraph(ASK));
            case "timeout" -> error(-1,"timeout",()->alpha.askBoundGraph(ASK));
            case "wire" -> {
                require(alpha.askBoundGraph(ASK));
                require(!alpha.askBoundGraph(ASK));
                exactTsv(alpha.selectBoundGraphTsv(SELECT));
                error(403,"forbidden",()->alpha.askBoundGraph(ASK));
                error(503,"busy",()->alpha.askBoundGraph(ASK));
                for(int i=0;i<15;i++)error(-1,null,()->alpha.askBoundGraph(ASK));
                for(int i=0;i<4;i++)error(-1,null,()->alpha.selectBoundGraphTsv(SELECT));
                error(307,"redirect_refused",()->alpha.askBoundGraph(ASK));
                error(500,"http_status",()->alpha.askBoundGraph(ASK));
                error(-1,null,()->alpha.askBoundGraph(ASK)); // lost reply
            }
            default -> throw new AssertionError("Unexpected bound query fixture mode");
        }
        System.out.println("Packaged Java bound graph query "+mode+" PASS");
    }
}
