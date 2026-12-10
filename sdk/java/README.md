# TripleBit Java SDK

A synchronous Java 17+ client for TripleBit HTTP API v1. Version 0.4.0 connects to TripleBit HTTP API v1. The integration test runs against writable and read-only managed services.

## Install

Download `triplebit-client-0.4.0.jar`, `triplebit-client-0.4.0.pom` and
`SHA256SUMS` from the [v0.4.0 release](https://github.com/oeljeklaus-you/TripleBit/releases/tag/v0.4.0).
Compare the downloaded Java files against the two entries in `SHA256SUMS`
before installing them into your local Maven repository:

```sh
mvn org.apache.maven.plugins:maven-install-plugin:3.1.1:install-file \
  -Dfile=triplebit-client-0.4.0.jar -DpomFile=triplebit-client-0.4.0.pom
```

### Install from source

From the TripleBit repository root, run `mvn -f sdk/java/pom.xml install` with Maven 3.8+ and JDK 17+. This runs the parser tests, builds the JAR and installs it and its POM into your local Maven repository. Add this dependency to your application:

```xml
<dependency>
  <groupId>org.triplebit</groupId>
  <artifactId>triplebit-client</artifactId>
  <version>0.4.0</version>
</dependency>
```

## Run a query

Start a fresh writable managed dataset from a v0.3 checkout. The server binds to loopback. Use a new dataset directory for the example.

```sh
make -j4 all
build/triplebit dataset-create example-db
PYTHONPATH=python python3 -m triplebit_http.server example-db --dataset --allow-update --binary build/triplebit
```

In your application, reuse a single client across requests:

```java
import java.net.URI;
import org.triplebit.sdk.ServiceException;
import org.triplebit.sdk.TripleBitClient;

class Example {
    public static void main(String[] args) throws Exception {
        var db = new TripleBitClient(URI.create("http://127.0.0.1:7878"));
        try {
            db.update("INSERT DATA { GRAPH <urn:places> { <urn:beijing> <urn:name> \"北京\"@zh } }");
            var table = db.select("SELECT ?name { GRAPH <urn:places> { <urn:beijing> <urn:name> ?name } }");
            var name = table.rows().get(0).get("name");
            System.out.println(name.value() + "@" + name.language()); // 北京@zh
        } catch (ServiceException e) {
            System.err.println(e.status() + " " + e.code() + " " + e.getMessage());
            throw e;
        }
    }
}
```

| Method | Result |
| --- | --- |
| `select(sparql)` | Ordered columns and rows, with RDF term kind, lexical value, language and datatype. Unbound variables are absent from their row. |
| `ask(sparql)` | Java `boolean`. |
| `graph(sparql)` | N-Triples text from CONSTRUCT or DESCRIBE. |
| `update(sparql)` | Returns when the service acknowledges the update with HTTP 204. Requires a writable endpoint. |
| `explain(sparql)` | Estimated query plan as plain text. Requires a managed dataset. |

The default timeout is 35 seconds. Use `new TripleBitClient(uri, Duration.ofSeconds(60))` to change it. Structured service errors expose their HTTP status and code, such as `403/read_only`. I/O failures propagate as `IOException` and interruption as `InterruptedException`. After a lost update response, check the data before sending the write again. Each request checks the API version on success.

## Integration test

Run `python3 tests/java_sdk.py build/triplebit` in a v0.3 checkout with the CLI built and Maven on PATH. The test starts two ephemeral services over one disposable dataset, verifies writes through an independent reader, and checks read-only enforcement and syntax errors. The Java SDK workflow also packages the JAR and its Maven POM.

[HTTP protocol and Python SDK](../../docs/http.md)
