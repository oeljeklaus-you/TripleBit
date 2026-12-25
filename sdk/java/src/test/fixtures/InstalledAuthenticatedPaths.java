import java.net.URI;
import java.util.List;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.NeighborhoodOptions;
import org.triplebit.sdk.ShortestPathResult;
import org.triplebit.sdk.ServiceException;

class InstalledAuthenticatedPaths {
    static void check(boolean condition) {
        if (!condition) throw new AssertionError("authenticated traversal mismatch");
    }
    interface Action { void run() throws Exception; }
    static void error(Action action,int status,String code) throws Exception {
        try { action.run(); throw new AssertionError("Expected traversal refusal"); }
        catch(ServiceException e) {
            check(e.status()==status && e.code().equals(code));
        }
    }
    public static void main(String[] args) throws Exception {
        String mode=args[0], iri=args[2], version=args[3], blank=args[4];
        URI base=URI.create(args[1]);
        var opts=new NeighborhoodOptions(iri,false,List.of("urn:step"),
                NeighborhoodOptions.Direction.OUT,8,200,null);
        var reader=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_READ"));
        if(mode.equals("live")) {
            var path=reader.shortestPath("urn:start","urn:goal",opts);
            check(path.status()==ShortestPathResult.Status.FOUND && path.version().equals(version));
            check(path.edges().equals(List.of(
                    new ShortestPathResult.Edge("<"+iri+">","<urn:start>","<urn:step>",blank,blank,NeighborhoodOptions.Direction.OUT),
                    new ShortestPathResult.Edge("<"+iri+">",blank,"<urn:step>","<urn:goal>","<urn:goal>",NeighborhoodOptions.Direction.OUT))));
            var nearby=reader.neighborhood("urn:start",opts.withVersion(version));
            check(nearby.version().equals(version) && nearby.edges().size()==2);
            for(int i=0;i<2;i++){
                var a=path.edges().get(i);var b=nearby.edges().get(i);
                check(a.graph().equals(b.graph()) && a.subject().equals(b.subject()) && a.predicate().equals(b.predicate())
                        && a.object().equals(b.object()) && a.direction()==b.direction() && b.hop()==i+1);
            }
            check(reader.shortestPath(blank,"urn:goal",opts.withVersion(version)).edges().equals(path.edges().subList(1,2)));
            check(reader.shortestPath("urn:start","urn:hook",opts).status()==ShortestPathResult.Status.UNREACHABLE);
            var across=new NeighborhoodOptions(null,true,List.of("urn:step"),NeighborhoodOptions.Direction.BOTH,8,200,version);
            var crossing=reader.shortestPath("urn:start","urn:hook",across);
            check(crossing.edges().size()==2&&crossing.edges().get(1).graph().equals("<urn:other>") &&
                    crossing.edges().get(1).direction()==NeighborhoodOptions.Direction.IN);
            var limited=new NeighborhoodOptions(iri,false,List.of("urn:step"),NeighborhoodOptions.Direction.OUT,1,200,null);
            check(reader.shortestPath("urn:start","urn:goal",limited).status()==ShortestPathResult.Status.HOP_LIMIT);
            var missing=new NeighborhoodOptions("urn:missing",false,List.of(),NeighborhoodOptions.Direction.OUT,8,200,null);
            error(()->reader.shortestPath("urn:start","urn:goal",missing),404,"graph_not_found");
            var invalid=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_INVALID"));
            error(()->invalid.shortestPath("urn:start","urn:goal",opts),401,"unauthenticated");
        }else if(mode.equals("stale")){
            error(()->reader.shortestPath(blank,"urn:goal",opts.withVersion(version)),409,"stale_dataset");
            error(()->reader.neighborhood(blank,opts.withVersion(version)),409,"stale_dataset");
            check(!reader.shortestPath("urn:start","urn:goal",opts).version().equals(version));
        }else if(mode.equals("scoped")){
            var restricted=TripleBitClient.withToken(base,System.getenv("TB_SYNTHETIC_SCOPED"));
            error(()->restricted.shortestPath("urn:start","urn:goal",opts),403,"forbidden");
            error(()->restricted.neighborhood("urn:start",opts),403,"forbidden");
        }else throw new AssertionError("Unknown fixture mode");
        System.out.println("Packaged Java authenticated path "+mode+" verified");
    }
}
