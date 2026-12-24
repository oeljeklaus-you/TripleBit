import java.net.URI;
import org.triplebit.sdk.TripleBitClient;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.SubclassMembership;
import java.util.List;

class InstalledSubclassMembership {
    interface Action { void run() throws Exception; }
    static void check(boolean ok) { if(!ok) throw new AssertionError("Subclass membership mismatch"); }
    static void failure(Action action,int status,String code) throws Exception {
        try {action.run();throw new AssertionError("Expected failure");}
        catch(ServiceException e){check(e.status()==status && code.equals(e.code()));}
    }
    public static void main(String[] args)throws Exception {
        var uri=URI.create(args[0]);String version=args[1], stale=args[2];
        var c=TripleBitClient.withToken(uri,System.getenv("TB_SYNTHETIC_OPERATOR"));
        var r=c.subclassMembership("urn:data","urn:schema",version,"java-membership");
        check(r.version().equals(version)&&r.pairs().equals(List.of(new SubclassMembership.Pair("<urn:x>","<urn:Leaf>"),
                new SubclassMembership.Pair("<urn:x>","<urn:Root>"))));
        var dr=c.domainRangeMembership("urn:data","urn:schema",version,"java-domain-range");
        check(dr.version().equals(version)&&dr.profile().equals("domain_range_subclass")&&dr.pairs().equals(List.of(
                new SubclassMembership.Pair("<urn:x>","<urn:Leaf>"),new SubclassMembership.Pair("<urn:x>","<urn:Root>"),
                new SubclassMembership.Pair("<urn:y>","<urn:Root>"))));
        var inherited=c.subpropertyMembership("urn:data","urn:schema",version,"java-subproperty");
        var expected=new java.util.ArrayList<>(dr.pairs());
        expected.add(new SubclassMembership.Pair("<urn:z>","<urn:Leaf>"));
        expected.add(new SubclassMembership.Pair("<urn:z>","<urn:Root>"));
        expected.add(new SubclassMembership.Pair("<urn:z2>","<urn:Root>"));
        check(inherited.version().equals(version)&&inherited.profile().equals("subproperty_domain_range_subclass")&&inherited.pairs().equals(expected));
        var equivalent=c.equivalentClassMembership("urn:data","urn:schema",version,"java-equivalent");
        check(equivalent.version().equals(version)&&equivalent.profile().equals("equivalent_class_subclass")&&
                equivalent.pairs().equals(List.of(new SubclassMembership.Pair("<urn:x>","<urn:Alias>"),
                    new SubclassMembership.Pair("<urn:x>","<urn:Leaf>"),new SubclassMembership.Pair("<urn:x>","<urn:Root>"),
                    new SubclassMembership.Pair("<urn:x>","<urn:Top>"))));
        failure(()->c.equivalentClassMembership("urn:data","urn:schema",stale),409,"stale_dataset");
        failure(()->c.equivalentClassMembership("urn:data","urn:absent",version),404,"graph_not_found");
        failure(()->c.subpropertyMembership("urn:data","urn:schema",stale),409,"stale_dataset");
        failure(()->c.subpropertyMembership("urn:data","urn:absent",version),404,"graph_not_found");
        failure(()->c.domainRangeMembership("urn:data","urn:schema",stale),409,"stale_dataset");
        failure(()->c.subclassMembership("urn:data","urn:schema",stale),409,"stale_dataset");
        failure(()->c.subclassMembership("urn:data","urn:absent",version),404,"graph_not_found");
        for(String role:new String[]{"READ","WRITE"}) {
            var other=TripleBitClient.withToken(uri,System.getenv("TB_SYNTHETIC_"+role));
            failure(()->other.subclassMembership("urn:data","urn:schema",version),403,"forbidden");
            failure(()->other.subpropertyMembership("urn:data","urn:schema",version),403,"forbidden");
            failure(()->other.equivalentClassMembership("urn:data","urn:schema",version),403,"forbidden");
            failure(()->other.domainRangeMembership("urn:data","urn:schema",version),403,"forbidden");
        }
        System.out.println("Installed Java subclass membership: real pinned data and authorization");
    }
}
