# Experimental embedded graph-edit admission

This source-only C++ wrapper is the candidate in the
[matched experiment](../../docs/benchmarks/p2-managed-admission.md). It is
not installed, is not a CLI or HTTP setting, and does not change the default
transaction API, on-disk format, or conflict and durability rules.

An instance binds to one managed directory and an explicit allowlist of
up to 64 existing graphs. Use the exact graph spelling returned by
`DatasetStore::list_graphs` (an empty string denotes the default graph).
Each graph has one active writer and at most the configured number of
waiters. A bounded FIFO is entered **before** opening a snapshot. An active
call consumes two N-Triples streams, deletes then inserts, in one graph-edit
transaction. It cannot execute a query, resolve an alias, edit another
graph, or create an absent graph. The name is resolved against the admitted
snapshot, not against a version captured while waiting.

Only pre-admission waits can be cancelled; admitted calls return the native
commit outcome, even if the token is later stopped. An over-capacity or
cancelled call has not opened a transaction or read either stream. The API
distinguishes admission failures, graph-version conflicts, and other native
errors. It does not retry. In particular, a failure in durable publication
is not proof that the edit never became visible; the normal engine rules
still apply. An instance and the input streams must outlive their calls.
Separate instances, other processes and native callers do not share its
queue and are still coordinated only by the existing storage layer.

```cpp
#include <sstream>
#include "experiments/write_admission/graph_edit_admission.hpp"
// Link the same triplebit_core as the application.
using triplebit::experimental::GraphEditAdmission;
GraphEditAdmission gate("data", {"<urn:inventory>"}, 8);
std::istringstream deletions, additions("<urn:item> <urn:state> <urn:ready> .\n");
auto changed = gate.apply("<urn:inventory>", deletions, additions);
```

For opt-in measurement, pass a caller-owned `Timing` as the last argument.
On success it reports time to acquire the ticket and time inside native
`commit()`; neither is end-to-end latency or publication-lock wait.
Ordinary calls do not read the clock. A failed call does not change the
timing object.

Regression test scope: deterministic queue order, independent graphs,
bounded wait and cancellation, failed-call cleanup and an uncoordinated
native writer conflict. Pin-and-reopen checks verify unchanged old readers
and the exact committed RDF. This is not a production or multi-process
admission mechanism or an authentication boundary.
