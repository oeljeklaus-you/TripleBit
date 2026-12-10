"use strict";

const $ = (id) => document.getElementById(id);
const form = $("explore"), source = $("source"), target = $("target");
const edges = $("edges"), steps = $("steps"), status = $("status");
let version = "", pending = null, sequence = 0;
const catalog = $("graph-catalog"), catalogList = $("catalog-select");
const catalogStatus = $("catalog-status"), catalogField = $("catalog-field");
const catalogPrev = $("catalog-prev"), catalogNext = $("catalog-next"), catalogRefresh = $("catalog-refresh");
const catalogPageSize = 25;
let catalogRequest = null, catalogVersion = "", catalogOffset = 0, catalogNextOffset = null;

function syncFields() {
  const operation = $("operation").value;
  const path = operation === "shortest-path";
  const usesHops = path || operation === "neighborhood";
  const named = $("scope").value === "named";
  $("target-field").hidden = !path;
  $("hops-field").hidden = !usesHops;
  $("graph-field").hidden = !named;
  target.required = path;
  $("max_hops").required = usesHops;
  $("max_hops").disabled = !usesHops;
  $("graph").required = named;
  if (!named) catalog.open = false;
}

function clearCatalog() {
  catalogVersion = "";
  catalogOffset = 0;
  catalogNextOffset = null;
  catalogList.replaceChildren();
  catalogField.hidden = catalogPrev.hidden = catalogNext.hidden = true;
}

async function loadCatalog(offset = 0, expected = "") {
  catalogRequest?.abort();
  const controller = new AbortController();
  catalogRequest = controller;
  const current = () => catalogRequest === controller && catalog.open && $("scope").value === "named";
  const params = new URLSearchParams({limit: catalogPageSize, offset});
  if (expected) params.set("version", expected);
  clearCatalog();
  catalogRefresh.disabled = true;
  catalogStatus.textContent = "Loading graph names…";
  try {
    // Only this picker is paginated. Its version never replaces the exploration snapshot.
    const response = await fetch(`/v1/graphs?${params}`, {signal: controller.signal, cache: "no-store"});
    const data = await response.json();
    if (!current()) return;
    if (data.code === "stale_dataset" || (response.ok && expected && data.version !== expected)) {
      catalogStatus.textContent = "The graph list changed. Refresh it to continue.";
      return;
    }
    if (!response.ok) {
      catalogStatus.textContent = "Graph list unavailable. Refresh it or enter a graph IRI above.";
      return;
    }
    if (typeof data.version !== "string" || !data.version || !Array.isArray(data.graphs)
        || data.graphs.length > catalogPageSize || (data.next_offset !== null
          && (!data.graphs.length || data.next_offset !== offset + data.graphs.length))) {
      throw new Error("Invalid graph catalog");
    }
    catalogVersion = data.version;
    catalogOffset = offset;
    catalogNextOffset = data.next_offset;
    const names = data.graphs.filter((iri) => typeof iri === "string" && iri);
    catalogList.append(new Option("Choose a graph", "", true, true));
    for (const iri of names) catalogList.append(new Option(iri, iri));
    catalogField.hidden = !names.length;
    catalogPrev.hidden = offset === 0;
    catalogNext.hidden = catalogNextOffset === null;
    catalogStatus.textContent = names.length
      ? `Page ${1 + Math.floor(offset / catalogPageSize)} · ${names.length} named ${names.length === 1 ? "graph" : "graphs"}`
      : "No named graphs on this page.";
  } catch (error) {
    if (current() && error.name !== "AbortError") {
      catalogStatus.textContent = "Graph list unavailable. Refresh it or enter a graph IRI above.";
    }
  } finally {
    if (catalogRequest === controller) {
      catalogRequest = null;
      catalogRefresh.disabled = false;
    }
  }
}

catalog.addEventListener("toggle", () => {
  if (catalog.open && $("scope").value === "named") loadCatalog();
  else catalogRequest?.abort();
});
catalogList.addEventListener("change", () => {
  if (catalogList.value) $("graph").value = catalogList.value;
});
catalogPrev.addEventListener("click", () => loadCatalog(Math.max(0, catalogOffset - catalogPageSize), catalogVersion));
catalogNext.addEventListener("click", () => loadCatalog(catalogNextOffset, catalogVersion));
catalogRefresh.addEventListener("click", () => loadCatalog());

function message(state, text) {
  status.dataset.state = state;
  status.textContent = text;
}

function empty() {
  edges.replaceChildren();
  steps.replaceChildren();
  $("edge-table").hidden = steps.hidden = true;
}

function clearVersion() {
  version = "";
  $("version").textContent = "No snapshot selected";
  for (const field of [source, target]) {
    if (field.value.trim().startsWith("_:")) field.value = "";
  }
}

function reset() {
  ++sequence;
  pending?.abort();
  pending = null;
  clearVersion();
  empty();
  $("results").setAttribute("aria-busy", "false");
  message("idle", "Snapshot reset. Enter a start IRI and run exploration.");
}

function render(data, operation) {
  for (const edge of data.edges) {
    const graph = edge.graph ?? "Default graph";
    const row = edges.insertRow();
    if (operation === "neighborhood") {
      const hop = row.insertCell();
      hop.className = "hop";
      hop.textContent = edge.hop;
    }
    for (const value of [graph, edge.subject, edge.predicate, edge.object, edge.direction]) {
      row.insertCell().textContent = value;
    }
    const cell = row.insertCell();
    if (edge.neighbor.startsWith("<") || edge.neighbor.startsWith("_:")) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = edge.neighbor;
      button.title = operation === "neighborhood"
        ? "Explore multiple hops from this resource on the same snapshot"
        : "Explore neighbors of this resource on the same snapshot";
      button.addEventListener("click", () => {
        source.value = edge.neighbor;
        $("operation").value = operation === "neighborhood" ? operation : "neighbors";
        syncFields();
        form.requestSubmit();
        source.focus();
      });
      cell.append(button);
    } else {
      cell.textContent = edge.neighbor;
    }
    if (operation === "shortest-path") {
      const li = document.createElement("li");
      const [from, to] = edge.direction === "in" ? [edge.object, edge.subject] : [edge.subject, edge.object];
      const arrow = edge.direction === "in" ? "←" : "→";
      li.textContent = [from, arrow, edge.predicate, arrow, to, "·", graph].join(" ");
      steps.append(li);
    }
  }
  $("edge-table").hidden = data.edges.length === 0;
  $("hop-column").hidden = operation !== "neighborhood";
  steps.hidden = operation !== "shortest-path" || data.edges.length === 0;
  if (operation === "neighbors") {
    const count = data.edges.length;
    message(data.truncated ? "limit" : "ready", data.truncated
      ? `${count} matching edges shown; edge budget reached.`
      : count ? `${count} matching ${count === 1 ? "edge" : "edges"}.` : "No matching neighbors.");
    return;
  }
  if (operation === "neighborhood") {
    const count = data.edges.length;
    const summary = count ? `${count} discovered ${count === 1 ? "term" : "terms"}.` : "No matching neighbors.";
    message(data.truncated ? "limit" : "ready",
      data.truncated ? `${summary} Edge budget reached; results may be incomplete.` : summary);
    return;
  }
  const text = {
    found: data.edges.length ? `Shortest path: ${data.edges.length} ${data.edges.length === 1 ? "hop" : "hops"}.` : "The existing endpoints are the same resource.",
    unreachable: "No eligible path in the selected graph scope.",
    hop_limit: "Hop limit reached. A path may still exist.",
    edge_limit: "Edge budget reached. A path may still exist.",
  };
  message(data.status.endsWith("limit") ? "limit" : "ready", text[data.status]);
}

async function run(event) {
  event.preventDefault();
  pending?.abort();
  const ticket = ++sequence;
  const controller = new AbortController();
  pending = controller;
  empty();
  $("results").setAttribute("aria-busy", "true");
  message("loading", "Reading the committed dataset…");
  const operation = $("operation").value;
  const from = source.value.trim(), to = target.value.trim(), scope = $("scope").value;
  const params = new URLSearchParams(operation === "shortest-path" ? {source: from, target: to} : {node: from});
  if (operation !== "neighbors") params.set("max_hops", $("max_hops").value);
  if (scope === "named") params.set("graph", $("graph").value.trim());
  else params.set("scope", scope);
  for (const key of ["predicate", "direction", "max_edges"]) {
    const value = $(key).value.trim();
    if (value) params.set(key, value);
  }
  if (version) params.set("version", version);
  try {
    const response = await fetch(`/v1/${operation}?${params}`, {signal: controller.signal, cache: "no-store"});
    const data = await response.json();
    if (ticket !== sequence) return;
    if (data.code === "stale_dataset" || (response.ok && version && data.version !== version)) {
      clearVersion();
      message("stale", "The dataset changed. Old results were cleared. Run again from a start IRI.");
      return;
    }
    if (!response.ok) {
      message("error", data.message ?? "Unable to read the dataset.");
      return;
    }
    version = data.version;
    $("version").textContent = `Snapshot ${version}`;
    render(data, operation);
  } catch (error) {
    if (ticket === sequence && error.name !== "AbortError") message("error", "Unable to read the local service.");
  } finally {
    if (ticket === sequence) {
      pending = null;
      $("results").setAttribute("aria-busy", "false");
    }
  }
}

$("refresh").addEventListener("click", reset);
$("operation").addEventListener("change", syncFields);
$("scope").addEventListener("change", syncFields);
form.addEventListener("submit", run);
syncFields();

const queryForm = $("query-form"), queryStatus = $("query-status"), queryResult = $("query-result");
let queryRequest = null;
queryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const operation = event.submitter?.value === "explain" ? "explain" : "sparql";
  queryRequest?.abort();
  const controller = new AbortController();
  queryRequest = controller;
  queryResult.hidden = true;
  queryResult.textContent = "";
  queryStatus.textContent = operation === "explain" ? "Planning without executing…" : "Running a read-only query…";
  try {
    const response = await fetch(`/v1/${operation}`, {
      method: "POST",
      headers: {"Content-Type": "application/sparql-query"},
      body: $("sparql").value,
      signal: controller.signal,
      cache: "no-store",
    });
    if (queryRequest !== controller) return;
    if (!response.ok) {
      const data = await response.json();
      if (queryRequest === controller) queryStatus.textContent = data.message ?? "Request failed.";
      return;
    }
    if (Number(response.headers.get("Content-Length")) > 1024 * 1024) {
      queryStatus.textContent = "Result exceeds the workbench display limit. Use LIMIT or a narrower query.";
      await response.body.cancel();
      return;
    }
    let output = await response.text();
    if (queryRequest !== controller) return;
    if (response.headers.get("Content-Type")?.includes("json")) output = JSON.stringify(JSON.parse(output), null, 2);
    queryResult.textContent = output;
    queryResult.hidden = false;
    queryStatus.textContent = operation === "explain" ? "Plan only. Query not executed." : "Query complete.";
  } catch (error) {
    if (queryRequest === controller && error.name !== "AbortError") queryStatus.textContent = "Unable to read the local service.";
  } finally {
    if (queryRequest === controller) queryRequest = null;
  }
});
