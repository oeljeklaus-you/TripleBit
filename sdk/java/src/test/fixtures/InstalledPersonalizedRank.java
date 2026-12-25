import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.triplebit.sdk.PersonalizedRankOptions;
import org.triplebit.sdk.PersonalizedRankResult;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class InstalledPersonalizedRank {
    interface Action { void run() throws Exception; }
    static void check(boolean pass) {
        if (!pass) throw new AssertionError("Java rank assertion failed");
    }
    static void invalid(Action fn) throws Exception {
        try { fn.run(); throw new AssertionError("Expected invalid rank options"); }
        catch (IllegalArgumentException expected) {}
    }
    static void frozen(Action fn) throws Exception {
        try { fn.run(); throw new AssertionError("Expected immutable rank list"); }
        catch (UnsupportedOperationException expected) {}
    }
    static void error(Action fn,int status,String code) throws Exception {
        try { fn.run(); throw new AssertionError("Expected rank refusal"); }
        catch (ServiceException e) {
            if(e.status()!=status || !code.equals(e.code())) {
                String observed=List.of("response_format","transport_error","version_mismatch","http_status",
                        "response_too_large","timeout","busy","rank_parameters","unauthenticated","forbidden",
                        "stale_dataset","duplicate_query","query_cancelled").contains(e.code()) ? e.code() : "[unexpected]";
                throw new AssertionError("Expected "+status+":"+code+" got "+e.status()+":"+observed);
            }
            for (String role : List.of("READ","WRITE","OPERATOR","RECEIPT_MONITOR","INVALID","SCOPED")) {
                String token=System.getenv("TB_RANK_"+role);
                check(token==null || !e.getMessage().contains(token) && !e.code().contains(token));
            }
            check(e.getCause()==null);
        }
    }
    static PersonalizedRankOptions options(String graph,String version,String id,int nodes,int edges) {
        return new PersonalizedRankOptions(List.of("urn:q","urn:p"),graph,1,nodes,edges,1,20,version,id);
    }
    static TripleBitClient client(URI base,String role) throws Exception {
        String token=System.getenv("TB_RANK_"+role);
        if ("https".equals(base.getScheme()))
            return TripleBitClient.withTlsToken(base,Duration.ofSeconds(25),token,Path.of(System.getenv("TB_RANK_CA")));
        return TripleBitClient.withToken(base,Duration.ofSeconds(25),token);
    }
    static PersonalizedRankResult read(TripleBitClient c,PersonalizedRankOptions o) throws Exception {
        return c.personalizedRank("urn:A",o);
    }

    public static void main(String[] args) throws Exception {
        String mode=args[0], version=args[2];
        URI base=URI.create(args[1]);
        var reader=client(base,"READ");
        var opts=options(null,null,null,512,1000);
        switch(mode) {
            case "live" -> {
                var actual=read(reader,opts);
                var named=read(reader,options("urn:named",version,"rank-unique",512,1000));
                check(actual.status().equals("complete") && actual.version().equals(version));
                check(actual.ranks().stream().map(n->n.iri()).toList().equals(List.of("<urn:B>","<urn:A>","<urn:C>")));
                double[] scores={.425,.3625,.2125};
                for(int i=0;i<3;i++) check(Math.abs(actual.ranks().get(i).score()-scores[i])<1e-12);
                check(read(reader,opts.withVersion(version)).equals(actual));
                check(named.graph().equals("<urn:named>"));
                frozen(()->actual.ranks().clear()); frozen(()->actual.predicates().clear());
                var input=new ArrayList<>(List.of("urn:q","urn:p"));
                var copy=PersonalizedRankOptions.defaults(input);
                input.clear();check(copy.predicates().equals(List.of("<urn:p>","<urn:q>")));
                frozen(()->copy.predicates().clear());
                check(PersonalizedRankOptions.defaults(List.of("urn:"+new String(Character.toChars(0x10000)),
                        "urn:"+Character.toString(0xe000))).predicates().equals(
                        List.of("<urn:"+Character.toString(0xe000)+">","<urn:"+new String(Character.toChars(0x10000))+">")));
                var unknown=reader.personalizedRank("urn:unknown",opts);
                check(unknown.status().equals("unknown_seed") && unknown.ranks().isEmpty() && unknown.totalMass()==0);
                for(var capped : List.of(read(reader,options(null,null,null,2,1000)),
                                          read(reader,options(null,null,null,512,4))))
                    check(capped.ranks().isEmpty() && capped.totalMass()==0 &&
                            List.of("node_limit","edge_limit").contains(capped.status()));
                error(()->read(client(base,"WRITE"),opts),403,"forbidden");
                error(()->read(client(base,"RECEIPT_MONITOR"),opts),403,"forbidden");
                error(()->read(client(base,"INVALID"),opts),401,"unauthenticated");
                check(read(client(base,"OPERATOR"),opts).equals(actual));
                System.out.println(new ObjectMapper().writeValueAsString(Map.of("actual",actual,"named",named)));
            }
            case "untrusted" -> error(()->read(reader,opts),0,"transport_error");
            case "redirect" -> error(()->read(reader,opts),307,"http_status");
            case "disabled" -> error(()->read(reader,opts),404,"not_found");
            case "scoped" -> error(()->read(client(base,"SCOPED"),opts),403,"forbidden");
            case "stale" -> {
                error(()->read(reader,opts.withVersion(version)),409,"stale_dataset");
                var fresh=read(reader,opts);
                check(!fresh.version().equals(version)&&fresh.discoveredNodes()==4);
            }
            case "cancel" -> error(()->read(reader,options(null,version,"rank-java-active",512,1000)),
                    409,"query_cancelled");
            case "duplicate" -> error(()->read(reader,options(null,version,"rank-java-active",512,1000)),
                    409,"duplicate_query");
            case "fake" -> {
                var fixed=options(null,"1-2","rank-test",512,1000);
                // Argument entries are expected wire outcomes in exact order.
                for(int i=3;i<args.length;i++) {
                    String[] pair=args[i].split(":",2);
                    if(pair[1].equals("complete")) check(read(reader,fixed).status().equals("complete"));
                    else error(()->read(reader,fixed),Integer.parseInt(pair[0]),pair[1]);
                }
                // All must fail locally without dispatch.
                invalid(()->read(new TripleBitClient(base),fixed));
                invalid(()->read(new TripleBitClient(URI.create("http://localhost:1")),fixed));
                invalid(()->reader.personalizedRank("_:b",fixed));
                invalid(()->reader.personalizedRank("urn:bad%ZZ",fixed));
                invalid(()->reader.personalizedRank("urn:x\u0085",fixed));
                invalid(()->PersonalizedRankOptions.defaults(List.of()));
                invalid(()->PersonalizedRankOptions.defaults(List.of("urn:p","<urn:p>")));
                invalid(()->options("DEFAULT",null,null,512,1000));
                invalid(()->options(null,"1-2\n",null,512,1000));
                invalid(()->options(null,null,"rank-test\n",512,1000));
                invalid(()->options(null,null,null,1025,1000));
                invalid(()->options(null,null,null,512,1001));
                invalid(()->new PersonalizedRankOptions(List.of("urn:p"),null,9,512,1000,1,20,null,null));
                invalid(()->new PersonalizedRankOptions(List.of("urn:p"),null,1,512,1000,33,20,null,null));
                invalid(()->new PersonalizedRankOptions(List.of("urn:p"),null,1,512,1000,1,33,null,null));
                invalid(()->read(reader,PersonalizedRankOptions.defaults(
                        java.util.stream.IntStream.range(0,8).mapToObj(i->"urn:"+i+"x".repeat(1800)).toList())));
            }
            default -> throw new AssertionError("Unknown rank mode");
        }
    }
}
