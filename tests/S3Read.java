import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import org.apache.jena.query.QueryExecution;
import org.apache.jena.query.ReadWrite;
import org.apache.jena.tdb2.TDB2Factory;

public class S3Read {
    public static void main(String[] args) throws Exception {
        String query = Files.readString(Path.of(args[1]));
        var dataset = TDB2Factory.connectDataset(args[0]);
        try {
            int samples = Integer.parseInt(args[2]);
            for (int i = 0; i < samples; i++) {
                long start = System.nanoTime();
                var iris = new ArrayList<String>();
                dataset.begin(ReadWrite.READ);
                try (var execution = QueryExecution.create(query, dataset)) {
                    var rows = execution.execSelect();
                    while (rows.hasNext()) iris.add("<" + rows.next().getResource("o").getURI() + ">");
                } finally {
                    dataset.end();
                }
                long elapsed = System.nanoTime() - start;
                System.out.println(elapsed + (iris.isEmpty() ? "" : "\t" + String.join("\t", iris)));
            }
        } finally {
            dataset.close();
        }
    }
}
