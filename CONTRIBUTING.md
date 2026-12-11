# Contributing

Open an issue or pull request with the observed behavior, the expected
behavior and a minimal reproducer. For a query issue, include both the RDF
triples and the query. For a snapshot issue, include the snapshot version,
the file creation command and the failing command.

## Build and test

Use a C++20 compiler and GNU Make, or CMake 3.20 or later, on macOS or Linux.

```sh
make -j4 all test
```

```sh
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake --parallel
ctest --test-dir build-cmake --output-on-failure
```

Run AddressSanitizer and UndefinedBehaviorSanitizer in a separate build directory.

```sh
san_dir=$(mktemp -d)
make -j4 BUILD="$san_dir" CXX=clang++ \
  CXXFLAGS="-std=c++20 -Wall -Wextra -Wpedantic -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer" \
  test
```

The existing engine suite covers query semantics and differential results,
compressed predicate postings, fitted chunk bounds, high-degree joins,
legacy snapshots, corruption handling and atomic updates. For bug fixes,
include a focused regression example when the suite cannot already catch
the failure. Compare results as bags or sets where appropriate. Unordered
queries can legitimately emit rows in different orders.

For the Linux RDF4J interoperability check, use a JDK and Maven. From the
repository root, after building the CLI:

```sh
cpfile="$(mktemp)"
mvn -q -f tests/rdf4j-pom.xml \
  org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath \
  -Dmdep.outputFile="$cpfile"
PYTHONPATH=python python3 tests/rdf4j_client.py build/triplebit "$cpfile"
```

Use the full plugin coordinate rather than the `dependency:` prefix to
avoid the extra repository metadata lookup. Keep its version aligned
with `tests/rdf4j-pom.xml`.

## Where changes belong

The public C++ header is [include/triplebit.hpp](include/triplebit.hpp).
For manual builds of consumers, add `-Iinclude` and include
`<triplebit.hpp>`. CMake consumers linking `triplebit_core` inherit the
public include directory.

- Command-line input and output belong in [src/cli](src/cli).
- RDF value semantics belong in [src/rdf](src/rdf).
- Parsing and token syntax belong in [syntax.cpp](src/sparql/syntax.cpp).
- SPARQL Update execution belongs in [sparql_update.cpp](src/sparql/sparql_update.cpp).
- Pair encoding, dictionary logic and auxiliary indexes belong in
  [storage.cpp](src/storage/storage.cpp). Scan policy belongs in [scan.cpp](src/storage/scan.cpp).
- Join planning and result semantics belong in [execution.cpp](src/query/execution.cpp).
  Use the graph's read interface to access storage.
- Advanced operators and parallel execution belong in [algebra.cpp](src/query/algebra.cpp)
  and [src/query/parallel](src/query/parallel), respectively.
- File validation, format versions and publication belong in
  [snapshot.cpp](src/storage/snapshot.cpp). Update the format specification and exercise
  compatibility fixtures when changing the disk layout.

For a performance change, include the input size, workload, compiler flags and
before/after results from the same environment. Keep user-visible behavior and
format changes in the [changelog](CHANGELOG.md).

[Architecture](docs/architecture.md) · [Benchmarks](docs/benchmarks.md)

When adding public capabilities, update the bilingual roadmaps and command
matrix as appropriate, link a tested revision and record remaining gaps in
[capability evidence](docs/capability-evidence.md). File-format, transaction,
planner and deployment-boundary redesigns need a design note and a
compatibility/recovery test plan before implementation. For security issues
use [private reporting guidance](SECURITY.md).
