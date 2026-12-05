import org.apache.jena.graph.Graph;
import org.apache.jena.riot.Lang;
import org.apache.jena.riot.RDFDataMgr;
import org.apache.jena.shacl.ShaclValidator;
import org.apache.jena.shacl.ValidationReport;

class ShaclReference {
    public static void main(String[] args) {
        if (args.length != 2) {
            throw new IllegalArgumentException("expected <shapes.ttl> <data.ttl>");
        }
        Graph shapes = RDFDataMgr.loadGraph(args[0]);
        Graph data = RDFDataMgr.loadGraph(args[1]);
        ValidationReport report = ShaclValidator.get().validate(shapes, data);
        RDFDataMgr.write(System.out, report.getModel(), Lang.NTRIPLES);
    }
}
