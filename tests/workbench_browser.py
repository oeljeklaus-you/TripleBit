"""Drive a real Chromium browser against the packaged local service.

Test-only dependency: Playwright for Python and its Chromium, or pass
--chromium /path/to/chrome to use an existing installation.
"""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from http_service import serving


def workbench(binary, database, chromium, screenshot):
    from playwright.sync_api import expect, sync_playwright

    def update(text):
        subprocess.run([binary, "dataset-update", database, "-"], text=True, input=text, check=True)

    subprocess.run([binary, "dataset-create", database], check=True)
    update("""INSERT DATA {
        <urn:start> <urn:label> "<strong>display me as text</strong>" .
        GRAPH <urn:one> { <urn:start> <urn:p> _:bridge }
        GRAPH <urn:two> { _:bridge <urn:p> <urn:goal> }
    }""")
    with serving(binary, database, False, dataset=True) as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium, headless=True)
        page = browser.new_page(viewport={"width": 1100, "height": 920})
        errors, requests = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda request: requests.append(request.url))
        page.goto(url + "/workbench", wait_until="networkidle")
        expect(page.get_by_role("heading", name="Graph Workbench")).to_be_visible()
        source, target, state = [page.locator("#" + name) for name in ("source", "target", "status")]
        run = page.get_by_role("button", name="Run exploration")
        version = page.locator("#version")
        source.fill("urn:start")
        run.click()
        expect(state).to_have_text("1 matching edge.")
        expect(page.locator("#edges")).to_contain_text("<strong>display me as text</strong>")
        expect(page.locator("#edges strong")).to_have_count(0)
        initial = version.inner_text()
        assert initial.startswith("Snapshot ")
        page.locator("#scope").select_option("named")
        assert not any("/v1/graphs?" in url for url in requests)
        browse = page.get_by_text("Browse named graphs", exact=True)
        catalog_status = page.locator("#catalog-status")
        graph_list = page.get_by_label("Registered graph", exact=True)
        graph_input = page.get_by_label("Graph IRI", exact=True)
        browse.click()
        expect(catalog_status).to_have_text("Page 1 · 2 named graphs")
        expect(graph_list.locator("option")).to_have_text(["Choose a graph", "urn:one", "urn:two"])
        count = sum("/v1/neighbors?" in url for url in requests)
        graph_list.select_option("urn:one")
        expect(graph_input).to_have_value("urn:one")
        expect(version).to_have_text(initial)
        assert sum("/v1/neighbors?" in url for url in requests) == count
        run.click()
        expect(page.locator("#edges button")).to_have_count(1)
        blank = page.locator("#edges button").inner_text()
        assert blank.startswith("_:")
        page.locator("#scope").select_option("all")
        page.locator("#predicate").fill("urn:p")
        page.locator("#edges button").click()
        expect(source).to_have_value(blank)
        expect(state).to_have_text("1 matching edge.")
        expect(page.locator("#edges")).to_contain_text("<urn:two>")
        expect(page.locator("#edges")).to_contain_text("<urn:goal>")
        expect(version).to_have_text(initial)
        source.fill("urn:start")
        page.locator("#operation").select_option("neighborhood")
        expect(target).to_be_hidden()
        expect(page.get_by_label("Hop limit")).to_be_visible()
        page.locator("#max_hops").fill("2")
        run.click()
        expect(state).to_have_text("2 discovered terms.")
        expect(page.get_by_role("columnheader", name="Hop", exact=True)).to_be_visible()
        expect(page.locator("#edges .hop")).to_have_text(["1", "2"])
        expect(page.locator("#edges")).to_contain_text("<urn:goal>")
        expect(version).to_have_text(initial)
        page.locator("#edges button").first.click()
        expect(source).to_have_value(blank)
        expect(page.locator("#operation")).to_have_value("neighborhood")
        expect(state).to_have_text("1 discovered term.")
        expect(page.locator("#edges .hop")).to_have_text(["1"])
        expect(version).to_have_text(initial)
        source.fill("urn:start")
        page.locator("#operation").select_option("shortest-path")
        target.fill("urn:goal")
        page.locator("#max_hops").fill("1")
        run.click()
        expect(state).to_have_text("Hop limit reached. A path may still exist.")
        page.locator("#max_hops").fill("4")
        run.click()
        expect(state).to_have_text("Shortest path: 2 hops.")
        expect(page.get_by_role("columnheader", name="Hop", exact=True)).to_have_count(0)
        expect(page.locator("#steps li")).to_have_count(2)
        expect(page.locator("#steps li").first).to_contain_text("<urn:one>")
        expect(page.locator("#steps li").last).to_contain_text("<urn:two>")
        query = page.locator("#sparql")
        query.fill("SELECT ?value WHERE { <urn:start> <urn:label> ?value }")
        page.get_by_role("button", name="Run SPARQL").click()
        expect(page.locator("#query-status")).to_have_text("Query complete.")
        expect(page.locator("#query-result")).to_contain_text("<strong>display me as text</strong>")
        expect(page.locator("#query-result strong")).to_have_count(0)
        page.get_by_role("button", name="Explain query").click()
        expect(page.locator("#query-status")).to_have_text("Plan only. Query not executed.")
        expect(page.locator("#query-result")).to_contain_text("query_executed=false")
        expect(page.locator("#query-result")).not_to_contain_text("display me as text")
        expect(version).to_have_text(initial)
        query.fill("INSERT DATA { <urn:forbidden> <urn:p> <urn:write> }")
        page.get_by_role("button", name="Explain query").click()
        expect(page.locator("#query-result")).to_be_hidden()
        expect(page.locator("#query-status")).to_contain_text("expected SELECT")
        query.fill("SELECT ?value WHERE { <urn:start> <urn:label> ?value }")
        if screenshot:
            page.screenshot(path=screenshot, full_page=True)
        if errors:
            raise AssertionError(errors)
        # Concurrent publication must reject the former blank-node label,
        # remove old edges and require a new start IRI.
        update("INSERT DATA { <urn:start> <urn:p> <urn:goal> }")
        source.fill(blank)
        run.click()
        expect(state).to_contain_text("The dataset changed.")
        expect(source).to_have_value("")
        expect(version).to_have_text("No snapshot selected")
        expect(page.locator("#edges tr")).to_have_count(0)
        source.fill("urn:start")
        run.click()
        expect(state).to_have_text("Shortest path: 1 hop.")
        assert version.inner_text() != initial
        page.get_by_role("button", name="Reset snapshot").click()
        expect(version).to_have_text("No snapshot selected")
        expect(page.locator("#edges tr")).to_have_count(0)

        # More than a full page of catalog entries, including a graph name
        # whose reserved characters must serialize unchanged into exploration.
        last_graph = "urn:z:%2F+&name#part"
        update("; ".join(f"CREATE GRAPH <urn:empty:{i:02}>" for i in range(26))
               + f"; INSERT DATA {{ GRAPH <{last_graph}> {{ <urn:start> <urn:p> <urn:chosen> }} }}")
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#scope").select_option("named")
        graph_input.fill("urn:one")  # A manual entry must survive paging and refresh.
        browse.click()
        expect(catalog_status).to_have_text("Page 1 · 24 named graphs")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        next_page = page.get_by_role("button", name="Next page")
        previous = page.get_by_role("button", name="Previous page")
        next_page.click()
        expect(catalog_status).to_have_text("Page 2 · 5 named graphs")
        expect(graph_list.locator("option").last).to_have_text(last_graph)
        previous.click()
        expect(catalog_status).to_have_text("Page 1 · 24 named graphs")
        update("DROP GRAPH <urn:empty:00>")
        next_page.click()
        expect(catalog_status).to_have_text("The graph list changed. Refresh it to continue.")
        expect(graph_list).to_be_hidden()
        expect(graph_input).to_have_value("urn:one")
        expect(version).to_have_text("No snapshot selected")
        page.get_by_role("button", name="Refresh list").click()
        expect(catalog_status).to_have_text("Page 1 · 24 named graphs")
        next_page.click()
        expect(catalog_status).to_have_text("Page 2 · 4 named graphs")
        graph_list.select_option(last_graph)
        expect(graph_input).to_have_value(last_graph)
        expect(version).to_have_text("No snapshot selected")
        page.locator("#operation").select_option("neighbors")
        run.click()
        expect(state).to_have_text("1 matching edge.")
        expect(page.locator("#edges")).to_contain_text("<urn:chosen>")
        expect(page.locator("#edges")).not_to_contain_text("<urn:goal>")
        page.locator("#operation").select_option("neighborhood")
        page.locator("#scope").select_option("all")
        page.locator("#max_hops").fill("2")
        page.locator("#max_edges").fill("1")
        run.click()
        expect(state).to_contain_text("Edge budget reached; results may be incomplete.")
        expect(page.locator("#edges .hop")).to_have_text(["1"])
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        update("CREATE GRAPH <urn:changed-again>")
        page.locator("#edges button").first.click()
        expect(state).to_contain_text("The dataset changed.")
        expect(page.locator("#edges tr")).to_have_count(0)
        expect(version).to_have_text("No snapshot selected")
        assert not errors, errors
        browser.close()
    print("Chromium workbench verified: RDF terms, same-version blank continuation, limits, stale reset, SPARQL and EXPLAIN")
    print("Chromium graph chooser verified: named scope, catalog pagination and refresh on desktop and mobile")
    print("Chromium multi-hop workbench verified: shortest-depth witnesses, same-snapshot clicks and mobile clipping")


if __name__ == "__main__":
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--chromium")
    parser.add_argument("--screenshot")
    parser.add_argument("--python-root", type=Path, help="Optional source tree instead of installed package")
    args = parser.parse_args()
    if args.python_root:
        sys.path.insert(0, str(args.python_root.resolve()))
    with TemporaryDirectory() as work:
        workbench(args.binary.resolve(), Path(work) / "dataset", args.chromium, args.screenshot)
