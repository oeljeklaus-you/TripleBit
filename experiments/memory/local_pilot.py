"""Exercise a fictional assembly on the local workbench and evidence API."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

# Reuse the actual loopback server fixture and main query client.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))
from http_service import expect_error, serving
from triplebit_http import Client, EvidenceSource
from installed_worker_test import path, warmed

GRAPH = "urn:pilot:assembly"
MANUALS = "urn:pilot:manuals"
PREDICATE = "urn:pilot:depends-on"
START, END = "urn:pilot:drive", "urn:pilot:bearing"
QUERY = "/v1/shortest-path?" + urlencode({
    "source": START, "target": END, "graph": GRAPH, "predicate": PREDICATE,
})


def cli(binary, *args, data=None):
    subprocess.run([binary, *args], text=True, input=data, check=True, timeout=20)


def indexes(binary, catalog, directory, rev):
    text, vector = directory / f"text-{rev}", directory / f"vector-{rev}"
    scope = ["--graph", f"<{MANUALS}>"]
    cli(binary, "dataset-text-index", catalog, text, *scope, "--predicate", "<urn:pilot:topic>")
    cli(binary, "dataset-vector-index", catalog, vector, "<urn:pilot:vector>", *scope)
    return [(MANUALS, text, vector)]


def lookup(base):
    return Client(base).retrieve(graph=MANUALS, text="bearing", expand="urn:pilot:about", limit=1)


def assert_source(result, rev, quote):
    hit, = result.hits
    assert hit.resource == "<urn:pilot:packing>"
    assert hit.source == EvidenceSource("complete", None, "<urn:pilot:manual>", rev,
                                        f"<urn:pilot:manual:{rev}>", 1, 10, quote)
    witness, = hit.paths
    assert witness.target == f"<{END}>" and len(witness.edges) == 1
    assert witness.edges[0].predicate == "<urn:pilot:about>"


def pilot(binary, worker, chromium, directory):
    from playwright.sync_api import expect, sync_playwright

    catalog = directory / "fictional-catalog"
    cli(binary, "dataset-create", catalog)
    cli(binary, "dataset-update", catalog, "-", data="""PREFIX p: <urn:pilot:>
      PREFIX e: <urn:triplebit:evidence:>
      INSERT DATA {
        p:drive p:depends-on p:bearing .
        GRAPH p:assembly { p:drive p:depends-on p:module . p:module p:depends-on p:bearing . }
        GRAPH p:manuals {
          p:packing p:topic "bearing packing" ;
                    p:vector "[1,0]"^^<http://www.w3.org/1999/02/22-rdf-syntax-ns#JSON> ;
                    p:about p:bearing ; e:representation p:manual:r1 ; e:start 1 ; e:end 10 .
          p:manual:r1 e:document p:manual ; e:revision "r1" ; e:content "😀Pack dry." .
        }
      }""")
    old_indexes = indexes(binary, catalog, directory, "r1")
    with serving(binary, catalog, False, dataset=True) as disk:
        route, initial = path(disk, QUERY)
        assert route == "disk" and len(initial["edges"]) == 2
    cfg = {"dataset": True, "memory_explorer": worker, "memory_graph": GRAPH,
           "memory_predicate": PREDICATE, "memory_index_mib": 2}
    with (serving(binary, catalog, False, **cfg, evidence_indexes=old_indexes) as base,
          sync_playwright() as pw):
        warmed(base, initial, QUERY)
        browser = pw.chromium.launch(executable_path=chromium, headless=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + "/workbench", wait_until="networkidle")
        page.locator("#operation").select_option("shortest-path")
        page.locator("#scope").select_option("named")
        for field, value in [("graph", GRAPH), ("source", START), ("target", END), ("predicate", PREDICATE)]:
            page.locator("#" + field).fill(value)

        def explore():
            with page.expect_response(lambda r: "/v1/shortest-path?" in r.url) as reply:
                page.get_by_role("button", name="Run exploration").click()
            return reply.value

        for _ in range(5):
            response = explore()
            assert response.ok and response.json()["edges"] == initial["edges"]
            if response.header_value("X-TripleBit-Exploration-Backend") == "memory":
                break
        else:
            raise AssertionError("The workbench did not reach the resident path")
        expect(page.locator("#status")).to_have_text("Shortest path: 2 hops.")
        expect(page.locator("#steps")).to_contain_text("<urn:pilot:module>")
        assert_source(lookup(base), "r1", "Pack dry.")
        expect_error(lambda: Client(base).retrieve(graph=GRAPH, text="bearing"), 404, "evidence_graph")

        cli(binary, "dataset-update", catalog, "-", data="""PREFIX p: <urn:pilot:>
          PREFIX e: <urn:triplebit:evidence:>
          DELETE DATA { GRAPH p:manuals { p:packing e:representation p:manual:r1 . } };
          INSERT DATA {
            GRAPH p:assembly { p:drive p:depends-on p:bearing . }
            GRAPH p:manuals {
              p:packing e:representation p:manual:r2 .
              p:manual:r2 e:document p:manual ; e:revision "r2" ; e:content "😀Seal dry." .
            }
          }""")
        assert explore().status == 409
        expect(page.locator("#status")).to_contain_text("The dataset changed.")
        expect(page.locator("#steps li")).to_have_count(0)
        expect_error(lambda: lookup(base), 409, "stale_evidence")
        assert explore().ok
        expect(page.locator("#status")).to_have_text("Shortest path: 1 hop.")
        _, changed = path(base, QUERY)
        assert changed["version"] != initial["version"] and len(changed["edges"]) == 1
        warmed(base, changed, QUERY)
        assert not errors, errors
        browser.close()

    # The sidecars were built under an older version. Rebuild both; no stale
    # quote or inferred provenance should survive a switch to the new files.
    new_indexes = indexes(binary, catalog, directory, "r2")
    with serving(binary, catalog, False, dataset=True, evidence_indexes=new_indexes) as disk:
        assert path(disk, QUERY) == ("disk", changed)
        assert_source(lookup(disk), "r2", "Seal dry.")
    cli(binary, "dataset-verify", catalog)
    print("PASS: fictional workbench uses memory, rejects stale paths and evidence, "
          "shows new WAL, and matches disk with freshly indexed source spans")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("worker", type=Path)
    parser.add_argument("--chromium", help="Path to Chromium; default uses Playwright Chromium")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="triplebit-local-pilot-") as work:
        pilot(args.binary.resolve(), args.worker.resolve(), args.chromium, Path(work))
