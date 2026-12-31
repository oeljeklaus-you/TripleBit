#include <set>
#include <triplebit.hpp>
#include <triplebit_search.hpp>
#include "../rdf/rdf_value.hpp"
#include "../sparql/iri_reference.hpp"
#include "../storage/dataset_backup.hpp"
#include "../storage/memory_session.hpp"
#include "checkpoint_diagnostic_json.hpp"
#include "export_file.hpp"
#include "worker_deadline.hpp"
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
#include "volatile_query_ast.hpp"
#endif

#include <algorithm>
#include <array>
#include <iomanip>

#include <charconv>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <csignal>
#include <fstream>
#include <iostream>
#include <limits>
#include <mutex>
#include <new>
#include <random>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <thread>
#include <type_traits>
#include <fcntl.h>
#include <limits.h>
#include <sys/resource.h>
#ifdef __linux__
#include <pthread.h>
#endif
#include <sys/stat.h>
#include <unistd.h>

namespace {

void usage(std::ostream& out) {
    out << "Usage:\n"
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
        << "  triplebit memory-session --address-space-mib N --timeout-ms N [--reuse-small-query-ast]  (Linux, volatile preview, framed stdin/stdout)\n"
#else
        << "  triplebit memory-session --address-space-mib N --timeout-ms N  (Linux, volatile preview, framed stdin/stdout)\n"
#endif
        << "  triplebit build <triples.nt|-> <database.tb> [--memory-mib <N>]\n"
        << "  triplebit pack <input.tb> <output.tb>\n"
        << "  triplebit insert <database.tb> <triples.nt|-> [--memory-mib <N>]\n"
        << "  triplebit delete <database.tb> <triples.nt|-> [--memory-mib <N>]\n"
        << "  triplebit update <database.tb> <delete.nt|-> <insert.nt|-> [--memory-mib <N>]\n"
        << "  triplebit sparql-update <database.tb> <request.ru|-> [--memory-mib <N>] [--named-graph '<iri>' <snapshot.tb>]\n"
        << "  triplebit transaction <database.tb> <script|-> [--memory-mib <N>]\n"
        << "  triplebit checkpoint <database.tb> [--memory-mib <N>] [--timing] [--pin-inputs]\n"
        << "  triplebit dataset-create <new-dataset-dir>\n"
        << "  triplebit dataset-list <dataset-dir> [--json [--with-wal] [--with-wal-bytes] [--limit <1..100>] [--offset <N> --expect-version <token>]] [--timeout-ms N]\n"
        << "  triplebit dataset-health <dataset-dir> [--with-version | --expect-version <token> | --graph DEFAULT|'<iri>' [--expect-version <token>]] [--with-receipt-usage|--with-receipt-headroom (whole catalog only)] [--timeout-ms N]\n"
        << "  triplebit dataset-info <dataset-dir> [--with-version|--expect-version <token>] [--graph-memory-mib <N>] [--timeout-ms N]\n"
        << "  triplebit dataset-info <dataset-dir> --graph DEFAULT|<iri> [--expect-version <token>] [--graph-memory-mib <N>] [--timeout-ms N]\n"
        << "  triplebit dataset-neighbors <dataset-dir> '<iri>|_:blank' [--direction out|in|both]"
           " [--predicate '<iri>' ...] [--graph '<iri>'|--all-graphs] [--max-edges <1..10000>] [--max-hops <1..64>] [--with-version|--expect-version <token>]\n"
        << "  triplebit dataset-shortest-path <dataset-dir> '<source>' '<target>' [--direction out|in|both]"
           " [--predicate '<iri>' ...] [--graph '<iri>'|--all-graphs] [--max-hops <1..64>] [--max-edges <1..10000>] [--with-version|--expect-version <token>]\n"
        << "  triplebit dataset-personalized-rank <dataset-dir> '<seed-iri>' --predicate '<iri>' [--predicate '<iri>' ...]"
           " [--graph '<iri>'] [--max-hops <1..8>] [--max-nodes <1..4096>] [--max-edges <1..10000>]"
           " [--iterations <1..64>] [--top-k <1..100>] [--expect-version <token>] [--timeout-ms N]\n"
        << "  triplebit dataset-analyze <dataset-dir> [--graph DEFAULT|<iri> [--expect-version <token>] [--yield-to-writes [--memory-mib N]] [--timeout-ms N]]\n"
        << "  triplebit dataset-write-receipts <dataset-dir>\n"
        << "  triplebit dataset-write-receipt-list <dataset-dir> [--limit 1..100] [--after <request-id> --expect-version <token>] [--timeout-ms N]\n"
        << "  triplebit dataset-write-receipt-limit <dataset-dir> <1024|4096> [--expect-version <token>]\n"
        << "  triplebit dataset-backup-write-receipt <backup-dir> <request-id> --expect-archive-id <id>\n"
        << "  triplebit dataset-write-receipt-segment-stage <dataset-dir> <backup-dir> <candidate-dir> --expect-version <token> --expect-archive-id <id>\n"
        << "  triplebit dataset-write-receipt-segment-verify <dataset-dir> <backup-dir> <candidate-dir> --expect-version <token> --expect-archive-id <id> --expect-segment-id <sha256>\n"
        << "  triplebit dataset-write-receipt-rotate <dataset-dir> <backup-dir> <candidate-dir> --expect-version <token> --expect-archive-id <id> --expect-segment-id <sha256>\n"
        << "  triplebit dataset-write-receipt-segment-status <dataset-dir> [--expect-version TOKEN] [--timeout-ms N] [--address-space-mib N]\n"
        << "  triplebit dataset-write-receipt-segments-compact <dataset-dir> --expect-version <token>\n"
        << "  triplebit dataset-write-receipt-archive-preflight <dataset-dir> <backup-dir> --expect-version <token> --expect-archive-id <id>\n"
        << "  triplebit dataset-write-receipt-preflight <dataset-dir> --expect-version <token> [--timeout-ms N] [--address-space-mib N]\n"
        << "  triplebit dataset-write-receipt-policy <dataset-dir> [--require-fenced --expect-version <token>]\n"
        << "  triplebit dataset-write-receipt <dataset-dir> <request-id>\n"
        << "  triplebit dataset-verify <dataset-dir> [--with-version|--expect-version <token>] [--timeout-ms N] [--address-space-mib N (Linux)]\n"
        << "  triplebit dataset-verify <dataset-dir> --graph DEFAULT|'<iri>' [--expect-version <token> [--with-triple-count]] [--timeout-ms N] [--address-space-mib N (Linux)]\n"
        << "  triplebit dataset-validate <dataset-dir> DEFAULT|'<data-iri>' '<shapes-iri>'"
           " [--with-version | --expect-version <token>] [--graph-memory-mib <N>] [--timeout-ms N]\n"
        << "  triplebit dataset-export <dataset-dir> <turtle|nquads|trig> [--graph DEFAULT|<absolute-IRI> (turtle only)] [--expect-version <token>] [--graph-memory-mib <N>] [--output <file>] [--sequential-graphs [--timeout-ms <N>]]\n"
        << "  triplebit dataset-subproperty-membership <dataset-dir> '<data-iri>' '<schema-iri>' --graph-memory-mib <1..64> --timeout-ms <1..30000> [--expect-version <token>]\n"
        << "  triplebit dataset-equivalent-class-membership <dataset-dir> '<data-iri>' '<schema-iri>' --graph-memory-mib <1..64> --timeout-ms <1..30000> [--expect-version <token>]\n"
        << "  triplebit dataset-domain-range-membership <dataset-dir> '<data-iri>' '<schema-iri>' --graph-memory-mib <1..64> --timeout-ms <1..30000> [--expect-version <token>]\n"
        << "  triplebit dataset-subclass-membership <dataset-dir> '<data-iri>' '<schema-iri>' --graph-memory-mib <1..64> --timeout-ms <1..30000> [--expect-version <token>]\n"
        << "  triplebit dataset-query <dataset-dir> <query.rq|-> [--threads <1..64>] [--timeout-ms <N>] [--format csv|xml|json|tsv] [--graph-memory-mib <N>] [--expect-version <token>] [--graph DEFAULT|'<iri>'] [--output <file>]\n"
        << "  triplebit dataset-append-graph <dataset-dir> <absolute-graph-IRI> --graph-memory-mib <N> [--expect-version <token> [--dry-run|--with-receipt|--request-id <id> [--timeout-ms N] [--recorded-min-free-bytes N] [--address-space-mib N]]]  (ground N-Triples on stdin)\n"
        << "  triplebit dataset-explain <dataset-dir> <query.rq|-> [--threads <1..64>] [--graph-memory-mib <N>] [--expect-version <token>] [--graph DEFAULT|'<iri>']\n"
        << "  triplebit dataset-profile <dataset-dir> <query.rq|-> [--threads <1..64>] [--timeout-ms <N>] [--graph-memory-mib <N>] [--expect-version <token>] [--graph DEFAULT|'<iri>']\n"
        << "  triplebit dataset-update <dataset-dir> <request.ru|-> [--expect-version <token> [--dry-run]] [--load-source '<iri>' <triples.nt>] [--validate DEFAULT|'<data-iri>' '<shapes-iri>' [--request-id <id> [--recorded-min-free-bytes N]]] [--address-space-mib N (Linux, dry-run or guarded ID)]\n"
        << "  triplebit dataset-transaction <dataset-dir> <script|-> [--expect-version <token>] [--timeout-ms <N>] [--load-source '<iri>' <triples.nt>] [--validate DEFAULT|'<data-iri>' '<shapes-iri>']\n"
        << "  triplebit dataset-transaction <dataset-dir> <graph-edits-script|-> [--graph-memory-mib <N>] [--expect-version <token> [--with-receipt]]\n"
        << "    Graph-scoped scripts: BEGIN GRAPH EDITS; INSERT|DELETE DEFAULT|<iri> <local triples.nt>; COMMIT|ROLLBACK (one per line)\n"
        << "    For graph-scoped scripts only: --graph-memory-mib <N> (per edited graph)\n"
        << "  triplebit dataset-checkpoint <dataset-dir> [--graph DEFAULT|'<iri>'] [--min-wal-segments <N>] [--memory-mib <N>] [--progress] [--timing] [--no-locked-rebuild|--yield-to-writes] [--expect-version <token>] [--timeout-ms <N>]\n"
        << "  triplebit dataset-checkpoint <dataset-dir> --dry-run [--graph DEFAULT|'<iri>'] [--min-wal-segments <N>] [--expect-version <token>]\n"
        << "  triplebit dataset-checkpoint <dataset-dir> --wal-only [--graph DEFAULT|'<iri>'] [--min-wal-segments <N>] [--yield-to-writes] [--memory-mib <N>] [--expect-version <token>] [--with-receipt] [--timeout-ms <N>] [--publication-retry-ms <N>] [--max-graphs-per-pass <N>] [--allow-budget-skip] [--graph-window-offset <N>]\n"
        << "  triplebit dataset-checkpoint <dataset-dir> --wal-only --dry-run [--graph DEFAULT|'<iri>'] [--min-wal-segments <N>] [--expect-version <token>]\n"
        << "  triplebit dataset-vacuum <dataset-dir> [--progress] [--verify-before-exclusive] [--expect-version <token>] [--dry-run] [--reclaim-cold]\n"
        << "  triplebit dataset-backup <dataset-dir> <new-backup-dir>"
           " [--with-version | --with-archive-id | --expect-version <token> [--with-archive-id]] [--progress] [--timeout-ms <N>]\n"
        << "  triplebit dataset-backup-list <backup-dir> [--limit <1..100>] [--offset <N> --expect-archive-id <id>]\n"
        << "  triplebit dataset-backup-verify <backup-dir> [--with-archive-id | [--expect-archive-id <id>] [--with-graph-counts] [--with-receipt-usage] [--require-receipt-headroom <N>] [--restore-receipt-limit 1024|4096]] [--timeout-ms <N>] [--address-space-mib N (Linux)]\n"
        << "  triplebit dataset-backup-verify <backup-dir> --graph DEFAULT|'<iri>' [--expect-archive-id <id> [--with-triple-count]] [--timeout-ms <N>] [--address-space-mib N (Linux)]\n"
        << "  triplebit dataset-backup-export <backup-dir> --graph DEFAULT|'<iri>' [--expect-archive-id <id>] [--output <file>]\n"
        << "  triplebit dataset-backup-compare-counts <backup-dir> <dataset-dir> --expect-archive-id <id> --expect-version <token> [--graph DEFAULT|'<iri>'] [--graph-memory-mib <N>]\n"
        << "  triplebit dataset-backup-compare-graph <backup-dir> <dataset-dir> --expect-archive-id <id> --expect-version <token> --graph DEFAULT|'<iri>' [--graph-memory-mib <N>] [--sample-limit <1..20>]\n"
        << "  triplebit dataset-backup-query <backup-dir> <query.rq|-> --graph DEFAULT|'<iri>' [--expect-archive-id <id>] [--threads <1..64>] [--timeout-ms <N>] [--format csv|xml|json|tsv] [--output <file>]\n"
        << "  triplebit dataset-restore <backup-dir> <new-dataset-dir> [--expect-archive-id <id>] [--with-receipt [--with-receipt-usage]] [--require-receipt-headroom <N>] [--restore-receipt-limit 1024|4096] [--progress] [--timeout-ms <N>]\n"
        << "  triplebit analyze <database.tb>\n"
        << "  triplebit hybrid-search <database.tb> <embedding-iri> <json-array|-> <text> [--filter <query.rq>]\n"
        << "    [--text-predicate <iri>] [--lang <range>] [--limit N] [--candidates N] [--vector-budget N]\n"
        << "    [--expand <iri>] [--depth N] [--edges N]\n"
        << "  triplebit dataset-hybrid-search <dataset-dir> <text-index> <vector-index> <json-array|-> <text>\n"
        << "    [--filter <query.rq>] [--lang <range>] [--limit N] [--candidates N] [--vector-budget N]\n"
        << "    [--expand <iri>] [--depth N] [--edges N]\n"
        << "  triplebit text-search <database.tb> <text> [--predicate <iri>] [--lang <range>] [--limit <N>]\n"
        << "  triplebit dataset-retrieve <dataset-dir> <text-index> <vector-index> <graph-iri|-> <json-array|-> <text>\n"
        << "      [--limit <N>] [--candidates <N>] [--vector-budget <N>] [--expand '<iri>'] [--edges <N>] [--depth <N>] [--filter <query-file>]\n"
        << "  triplebit dataset-index-status <dataset-dir> <text|vector> <index-file>\n"
        << "  triplebit dataset-text-index <dataset-dir> <new-index-file> [--graph '<iri>'] [--predicate '<iri>']\n"
        << "  triplebit dataset-text-search <dataset-dir> <index-file> <text> [--lang <range>] [--limit <N>]\n"
        << "  triplebit dataset-text-refresh <dataset-dir> <previous-index> <new-index-file>\n"
        << "  triplebit vector-search <database.tb> <predicate-iri> <json-array> [--limit <N>] [--candidates <N>]\n"
        << "  triplebit dataset-vector-index <dataset-dir> <new-index-file> '<embedding-iri>' [--graph '<iri>']\n"
        << "  triplebit dataset-vector-refresh <dataset-dir> <previous-index> <new-index-file>\n"
        << "  triplebit dataset-vector-search <dataset-dir> <index-file> <json-array> [--limit <N>] [--candidates <N>]\n"
        << "  triplebit verify <database.tb>\n"
        << "  triplebit backup <database.tb> <backup.tb>\n"
        << "  triplebit restore <backup.tb> <new-database.tb>\n"
        << "  triplebit query <database.tb> <query.rq|-> [--threads <1..64>] [--memory-mib <N>] [--format csv|xml|json|tsv]\n"
        << "  triplebit explain <database.tb> <query.rq|-> [--threads <1..64>] [--memory-mib <N>]\n"
        << "  triplebit profile <database.tb> <query.rq|-> [--threads <1..64>] [--memory-mib <N>]\n"
        << "  Query, sparql-update and transaction accept --named-graph '<iri>' <snapshot.tb> (repeatable).\n"
        << "  sparql-update and transaction accept --write-graph '<iri>' for WITH updates.\n"
        << "  query and profile also accept --timeout-ms <N>.\n"
        << "  profile accepts --join indexed|merge|candidate for serial basic joins.\n"
        << "  triplebit info <database.tb> [--memory-mib <N>]\n";
}

std::string_view strategy_name(triplebit::QueryPlan::Strategy strategy) {
    using Strategy = triplebit::QueryPlan::Strategy;
    switch (strategy) {
        case Strategy::Empty: return "empty";
        case Strategy::Identity: return "identity";
        case Strategy::SerialScan: return "serial-scan";
        case Strategy::ParallelScan: return "parallel-scan";
        case Strategy::IndexedJoin: return "indexed-join";
        case Strategy::SemiJoin: return "indexed-join-with-reduction";
        case Strategy::MergeJoin: return "merge-join";
        case Strategy::ParallelJoin: return "parallel-join";
        case Strategy::Algebra: return "algebra";
    }
    throw std::logic_error("unknown query strategy");
}

void print_plan(std::ostream& out, const triplebit::Query& query, const triplebit::QueryPlan& plan) {
    out << "strategy=" << strategy_name(plan.strategy) << " planned_workers=" << plan.workers;
    if (plan.first_pattern) out << " initial_pattern=" << *plan.first_pattern + 1;
    out << '\n';
    if (plan.estimated_join) {
        const auto& pair = *plan.estimated_join;
        out << "join_patterns=" << pair.first + 1 << ',' << pair.second + 1
            << " estimated_join_rows=" << pair.rows << '\n';
    }
    if (query.has_dataset_clause()) {
        if (query.from_graphs.empty()) out << "dataset_default=empty\n";
        for (const auto& graph : query.from_graphs) out << "dataset_default=" << graph << '\n';
        for (const auto& graph : query.from_named) out << "dataset_named=" << graph << '\n';
    }
    for (const auto& operation : plan.operators) out << "operator=" << operation << '\n';
    for (std::size_t i = 0; i < plan.patterns.size(); ++i) {
        const auto& pattern = query.patterns[i];
        const auto& scan = plan.patterns[i];
        out << "pattern=" << i + 1 << " estimated_rows=" << scan.estimated_rows
            << " so_chunks=" << scan.so_chunks << " os_chunks=" << scan.os_chunks;
        if (scan.subjects && scan.objects) {
            out << " distinct_subjects=" << scan.subjects->distinct << " peak_subject_degree=" << scan.subjects->peak
                << " distinct_objects=" << scan.objects->distinct << " peak_object_degree=" << scan.objects->peak;
        }
        out << "  ";
        for (const auto* term : {&pattern.subject, &pattern.predicate, &pattern.object}) {
            if (term != &pattern.subject) out << ' ';
            if (term->variable) out << '?';
            out << term->text;
        }
        out << '\n';
    }
}

void print_profile(std::ostream& out, const triplebit::Query& query, const triplebit::QueryProfile& profile) {
    print_plan(out, query, profile.plan);
    out << "actual_workers=" << profile.workers << " actual_strategy=" << strategy_name(profile.actual_strategy)
        << " solutions=" << profile.solutions
        << " offset_rows=" << profile.offset_rows << " output_rows=" << profile.output_rows << '\n';
    constexpr std::array phases{
        "other", "planning", "scan", "join", "reduction", "filter", "optional", "path", "graph",
        "union", "minus", "values", "bind", "group", "aggregate", "having", "distinct", "sort",
        "project", "output"
    };
    static_assert(phases.size() == static_cast<std::size_t>(triplebit::QueryProfile::Phase::Count));
    out << "query_elapsed_ns=" << profile.timing.elapsed_ns << '\n';
    if (profile.dataset_merge_ns) out << "dataset_merge_ns=" << profile.dataset_merge_ns << '\n';
    for (std::size_t i = 0; i < phases.size(); ++i) {
        if (const auto elapsed = profile.timing.phase_ns[i]; elapsed != 0) {
            out << "timing_phase=" << phases[i] << " elapsed_ns=" << elapsed << '\n';
        }
    }
    if (profile.actual_strategy == triplebit::QueryPlan::Strategy::MergeJoin) {
        out << "merge_streamed_groups=" << profile.merge_streamed_groups
            << " merge_streamed_rows=" << profile.merge_streamed_rows
            << " merge_peak_buffer_rows=" << profile.merge_peak_buffer_rows << '\n';
    }
    if (profile.column_batches) {
        out << "column_batches=" << profile.column_batches << " column_input_rows=" << profile.column_input_rows
            << " column_selected_rows=" << profile.column_selected_rows << '\n';
    }
    if (profile.actual_strategy == triplebit::QueryPlan::Strategy::ParallelJoin) {
        out << "join_active_workers=" << profile.join_active_workers << " join_batches=" << profile.join_batches
            << " join_seed_rows=" << profile.join_seed_rows << " join_produced_rows="
            << profile.join_produced_rows << '\n';
    }
    if (profile.actual_strategy == triplebit::QueryPlan::Strategy::Algebra) {
        out << "bgp_subplans=" << profile.bgp_subplans << " bgp_rows=" << profile.bgp_rows << '\n';
        const auto& algebra = profile.algebra;
        out << "algebra_scan_opens=" << algebra.scans.opens << " algebra_scan_rows=" << algebra.scans.rows
            << " algebra_scan_chunks=" << algebra.scans.chunks << " algebra_disk_reads=" << algebra.scans.disk_reads
            << " algebra_disk_hits=" << algebra.scans.disk_hits << " decoded_bytes=" << algebra.scans.decoded_bytes << '\n'
            << "filter_index_bindings=" << algebra.filter_index_bindings << " filter_evaluations=" << algebra.filter_evaluations << " filter_passes=" << algebra.filter_passes
            << " exists_checks=" << algebra.exists_checks << " exists_matches=" << algebra.exists_matches
            << " optional_matches=" << algebra.optional_matches << " optional_fallbacks=" << algebra.optional_fallbacks
            << " path_rows=" << algebra.path_rows << " union_branches=" << algebra.union_branches
            << " union_rows=" << algebra.union_rows << " minus_excluded=" << algebra.minus_excluded
            << " values_rows=" << algebra.values_rows << " bind_rows=" << algebra.bind_rows
            << " bind_errors=" << algebra.bind_errors << '\n'
            << "aggregate_input_rows=" << algebra.aggregate_input_rows << " aggregate_groups=" << algebra.aggregate_groups
            << " count_batches=" << algebra.count_batches << " numeric_batches=" << algebra.numeric_batches << " term_batches=" << algebra.term_batches
            << " integer_expression_rows=" << algebra.integer_expression_rows
            << " group_peak_rows=" << algebra.group_peak_rows << " group_spill_runs=" << algebra.group_spill_runs
            << " group_spill_bytes=" << algebra.group_spill_bytes << " group_merge_passes=" << algebra.group_merge_passes
            << " aggregate_distinct_peak_rows=" << algebra.aggregate_distinct_peak_rows
            << " aggregate_distinct_spill_runs=" << algebra.aggregate_distinct_spill_runs
            << " aggregate_distinct_spill_bytes=" << algebra.aggregate_distinct_spill_bytes
            << " aggregate_distinct_merge_passes=" << algebra.aggregate_distinct_merge_passes
            << " aggregate_replay_peak_rows=" << algebra.aggregate_replay_peak_rows
            << " aggregate_replay_spill_runs=" << algebra.aggregate_replay_spill_runs
            << " aggregate_replay_spill_bytes=" << algebra.aggregate_replay_spill_bytes
            << " aggregate_replay_merge_passes=" << algebra.aggregate_replay_merge_passes
            << " having_passes=" << algebra.having_passes << " having_rejections=" << algebra.having_rejections
            << " distinct_input_rows=" << algebra.distinct_input_rows
            << " distinct_unique_rows=" << algebra.distinct_unique_rows
            << " construct_candidates=" << algebra.construct_candidates
            << " construct_peak_triples=" << algebra.construct_peak_triples
            << " construct_spill_runs=" << algebra.construct_spill_runs
            << " construct_spill_bytes=" << algebra.construct_spill_bytes
            << " construct_merge_passes=" << algebra.construct_merge_passes
            << " sort_input_rows=" << algebra.sort_input_rows << " sort_peak_rows=" << algebra.sort_peak_rows
            << " sort_spill_runs=" << algebra.sort_spill_runs << " sort_spill_bytes=" << algebra.sort_spill_bytes
            << " sort_merge_passes=" << algebra.sort_merge_passes
            << " peak_workspace_bytes=" << algebra.peak_workspace_bytes << '\n';
        for (std::size_t i = 0; i < profile.operators.size(); ++i) {
            const auto& node = profile.operators[i];
            out << "operator_node=" << i + 1 << " parent=" << node.parent
                << " access_path=" << node.access_path << " estimated_rows=";
            if (node.scan_candidate_upper_bound) out << *node.scan_candidate_upper_bound;
            else out << "unavailable";
            out << " input_rows=" << node.input_rows << " actual_rows=" << node.output_rows
                << " elapsed_ns=" << node.elapsed_ns;
            if (node.scan_candidate_upper_bound) out << " estimate_kind=scan-candidate-upper-bound";
            out << '\n';
        }
        if (query.form == triplebit::Query::Form::Describe) {
            const auto print_spill = [&](std::string_view prefix, const auto& spill) {
                out << ' ' << prefix << "_peak_rows=" << spill.peak_rows
                    << ' ' << prefix << "_spill_runs=" << spill.runs
                    << ' ' << prefix << "_spill_bytes=" << spill.bytes
                    << ' ' << prefix << "_merge_passes=" << spill.merge_passes;
            };
            out << "describe_resources=" << algebra.describe_resources
                << " describe_candidates=" << algebra.describe_candidates;
            print_spill("describe_resource", algebra.describe_resource_sort);
            print_spill("describe_graph", algebra.describe_graph_sort);
            out << '\n';
        }
    }
    for (std::size_t i = 0; i < profile.patterns.size(); ++i) {
        const auto& pattern = profile.patterns[i];
        if (profile.patterns.size() > 1) out << "pattern=" << i + 1 << " intermediate_rows=" << pattern.intermediate_rows << '\n';
        const auto scan = [&](std::string_view phase, const triplebit::QueryProfile::Scan& counters) {
            if (counters.opens == 0) return;
            out << "pattern=" << i + 1 << " phase=" << phase << " opens=" << counters.opens
                << " actual_rows=" << counters.rows << " chunks=" << counters.chunks
                << " decoded_bytes=" << counters.decoded_bytes;
            if (counters.disk_reads || counters.disk_hits) {
                out << " disk_reads=" << counters.disk_reads << " disk_hits=" << counters.disk_hits;
            }
            out << '\n';
        };
        scan("reduction", pattern.reduction);
        scan("merge", pattern.merge);
        scan("probe", pattern.probe);
        scan("group", {pattern.group_opens, pattern.group_rows, 0});
        if (pattern.parallel.opens != 0) {
            scan("parallel", pattern.parallel);
            out << "pattern=" << i + 1 << " parallel_decoded_rows=" << pattern.parallel_decoded_rows << '\n';
        }
    }
}

void write_rdf_triple(std::ostream& out, const triplebit::Store::Row& row) {
    out << row[0] << ' ' << row[1] << ' ' << row[2] << " .\n";
}

void print_triple(const triplebit::Store::Row& row) {
    write_rdf_triple(std::cout, row);
}

void write_row(std::ostream& out, const triplebit::Store::Row& row) {
    for (std::size_t i = 0; i < row.size(); ++i) {
        if (i != 0) out << '\t';
        out << row[i];
    }
    out << '\n';
}

void print_row(const triplebit::Store::Row& row) {
    write_row(std::cout, row);
}

std::size_t number_option(std::string_view value, std::size_t max, const char* message, bool allow_zero = false) {
    std::size_t number = 0;
    const auto end = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), end, number);
    if (parsed.ec != std::errc{} || parsed.ptr != end || (!allow_zero && number == 0) || number > max) {
        throw std::invalid_argument(message);
    }
    return number;
}

std::size_t receipt_limit_option(std::string_view value) {
    if (value == "1024") return 1024;
    if (value == "4096") return 4096;
    throw std::invalid_argument("write receipt limit must be 1024 or 4096");
}

enum class MaintenanceDetail { None, StandaloneCheckpoint, DatasetCheckpoint };
enum class CatalogReadScope { None, Managed, Backup };

struct QueryOptions {
    std::size_t threads = 1;
    std::size_t memory = 0, graph_workspace = 0;
    bool timing = false, progress = false, no_locked_rebuild = false, pin_inputs = false, yield_to_writes = false;
    std::chrono::milliseconds timeout{};
    std::string_view write_graph;
    std::optional<std::string_view> checkpoint_version, checkpoint_graph, read_version, read_graph, output;
    std::optional<std::size_t> minimum_checkpoint_segments;
    bool checkpoint_dry_run = false;
    enum class Format { Native, Csv, Xml, Json, Tsv } format = Format::Native;
    std::optional<triplebit::Store::JoinAlgorithm> join;
    std::vector<std::pair<std::string, std::string>> named_graphs;
};

QueryOptions query_options(int argc, char** argv, int first, bool allow_threads, bool allow_update_sources = false,
                           bool allow_format = false, MaintenanceDetail maintenance = MaintenanceDetail::None,
                           bool allow_managed_disk = false, CatalogReadScope read_scope = CatalogReadScope::None) {
    QueryOptions options;
    bool has_threads = false;
    for (int i = first; i < argc; ++i) {
        const std::string_view option = argv[i];
        if (maintenance != MaintenanceDetail::None && option == "--timing" && !options.timing) {
            options.timing = true;
            continue;
        }
        if (maintenance == MaintenanceDetail::StandaloneCheckpoint && option == "--pin-inputs" && !options.pin_inputs) {
            options.pin_inputs = true;
            continue;
        }
        if (maintenance == MaintenanceDetail::DatasetCheckpoint && option == "--dry-run" &&
            !options.checkpoint_dry_run) {
            options.checkpoint_dry_run = true;
            continue;
        }
        if (maintenance == MaintenanceDetail::DatasetCheckpoint && option == "--progress" && !options.progress) {
            options.progress = true;
            continue;
        }
        if (maintenance == MaintenanceDetail::DatasetCheckpoint &&
            option == "--no-locked-rebuild" && !options.no_locked_rebuild) {
            options.no_locked_rebuild = true;
            continue;
        }
        if (maintenance == MaintenanceDetail::DatasetCheckpoint &&
            option == "--yield-to-writes" && !options.yield_to_writes) {
            options.yield_to_writes = true;
            continue;
        }
        if (i + 1 == argc) throw std::invalid_argument("missing query option value");
        if (maintenance == MaintenanceDetail::DatasetCheckpoint && option == "--expect-version" &&
            !options.checkpoint_version) {
            const std::string_view value(argv[i + 1]);
            if (value.empty() || value.starts_with("--"))
                throw std::invalid_argument("expected a nonempty checkpoint catalog version");
            options.checkpoint_version = value;
        } else if (((read_scope == CatalogReadScope::Managed && option == "--expect-version") ||
                    (read_scope == CatalogReadScope::Backup && option == "--expect-archive-id")) &&
                   !options.read_version) {
            const std::string_view value(argv[i + 1]);
            if (value.empty() || value.starts_with("--"))
                throw std::invalid_argument(read_scope == CatalogReadScope::Backup
                    ? "expected a nonempty backup archive ID" : "expected a nonempty managed read catalog version");
            options.read_version = value;
        } else if (allow_format && read_scope != CatalogReadScope::None &&
                   option == "--output" && !options.output) {
            const std::string_view value(argv[i + 1]);
            if (value.empty() || value.starts_with("--"))
                throw std::invalid_argument("expected a query output file path");
            options.output = value;
        } else if (read_scope != CatalogReadScope::None && option == "--graph" && !options.read_graph) {
            const std::string_view value(argv[i + 1]);
            if (value == "DEFAULT") options.read_graph = std::string_view{};
            else if (triplebit::detail::rdf_value(value).kind == triplebit::detail::RdfKind::Iri)
                options.read_graph = value;
            else throw std::invalid_argument("expected DEFAULT or a named read graph IRI");
        } else if (maintenance == MaintenanceDetail::DatasetCheckpoint && option == "--min-wal-segments" &&
                   !options.minimum_checkpoint_segments) {
            options.minimum_checkpoint_segments = number_option(argv[i + 1],
                std::numeric_limits<std::size_t>::max(), "expected a positive --min-wal-segments value");
        } else if (maintenance == MaintenanceDetail::DatasetCheckpoint && option == "--graph" &&
                   !options.checkpoint_graph) {
            const std::string_view value(argv[i + 1]);
            if (value == "DEFAULT") options.checkpoint_graph = std::string_view{};
            else if (triplebit::detail::rdf_value(value).kind == triplebit::detail::RdfKind::Iri)
                options.checkpoint_graph = value;
            else throw std::invalid_argument("expected DEFAULT or a named checkpoint graph IRI");
        } else if ((allow_threads || allow_update_sources) && option == "--named-graph") {
            if (i + 2 == argc) throw std::invalid_argument("expected --named-graph '<iri>' <snapshot.tb>");
            options.named_graphs.emplace_back(argv[i + 1], argv[i + 2]);
            ++i;
        } else if (allow_update_sources && option == "--write-graph" && options.write_graph.empty()) {
            options.write_graph = argv[i + 1];
            if (options.write_graph.empty()) throw std::invalid_argument("expected a writable graph IRI");
        } else if (option == "--memory-mib" && options.memory == 0) {
            constexpr std::size_t mib = 1024 * 1024;
            options.memory = mib * number_option(argv[i + 1], std::numeric_limits<std::size_t>::max() / mib,
                                                  "expected a positive --memory-mib value");
        } else if (allow_managed_disk && option == "--graph-memory-mib" && options.graph_workspace == 0) {
            constexpr std::size_t mib = 1024 * 1024;
            options.graph_workspace = mib * number_option(argv[i + 1],
                std::numeric_limits<std::size_t>::max() / mib, "expected a positive --graph-memory-mib value");
        } else if (allow_format && option == "--format" && options.format == QueryOptions::Format::Native) {
            const std::string_view value = argv[i + 1];
            if (value == "csv") options.format = QueryOptions::Format::Csv;
            else if (value == "xml") options.format = QueryOptions::Format::Xml;
            else if (value == "json") options.format = QueryOptions::Format::Json;
            else if (value == "tsv") options.format = QueryOptions::Format::Tsv;
            else throw std::invalid_argument("expected --format csv, xml, json or tsv");
        } else if (allow_threads && option == "--join" && !options.join) {
            using Algorithm = triplebit::Store::JoinAlgorithm;
            const std::string_view value = argv[i + 1];
            if (value == "indexed") options.join = Algorithm::Indexed;
            else if (value == "merge") options.join = Algorithm::Merge;
            else if (value == "candidate") options.join = Algorithm::Candidate;
            else throw std::invalid_argument("expected --join indexed, merge or candidate");
        } else if (allow_threads && option == "--threads" && !has_threads) {
            options.threads = number_option(argv[i + 1], triplebit::Store::max_query_workers,
                                            "expected --threads <1..64>");
            has_threads = true;
        } else if ((allow_threads || maintenance == MaintenanceDetail::DatasetCheckpoint) &&
                   option == "--timeout-ms" && options.timeout.count() == 0) {
            using namespace std::chrono;
            constexpr auto maximum = duration_cast<milliseconds>(steady_clock::duration::max() / 2).count();
            options.timeout = milliseconds(number_option(argv[i + 1], maximum, "expected a positive --timeout-ms value"));
        } else {
            throw std::invalid_argument("unexpected or duplicate query option " + std::string(option));
        }
        ++i;
    }
    return options;
}

template<class Action>
void with_deadline(std::chrono::milliseconds timeout, Action action, const char* timeout_error = "query timed out") {
    if (timeout.count() == 0) {
        action(std::stop_token{});
        return;
    }
    std::stop_source cancellation;
    std::jthread timer([&](std::stop_token stop) {
        std::mutex mutex;
        std::condition_variable_any wake;
        std::unique_lock lock(mutex);
        wake.wait_for(lock, stop, timeout, [] { return false; });
        if (!stop.stop_requested()) cancellation.request_stop();
    });
    try {
        action(cancellation.get_token());
    } catch (const std::runtime_error& error) {
        if (cancellation.stop_requested() && std::string_view(error.what()) == "query cancelled") {
            throw std::runtime_error(timeout_error);
        }
        throw;
    }
}

triplebit::Store open_for_query(const char* path, const QueryOptions& options) {
    return options.memory == 0 ? triplebit::Store::open(path) :
                                 triplebit::Store::open_disk(path, options.memory);
}

template<class Action>
void with_input(std::string_view path, Action action) {
    if (path == "-") {
        action(std::cin);
        return;
    }
    std::ifstream file{std::string(path), std::ios::binary};
    if (!file) throw std::runtime_error("cannot open input " + std::string(path));
    action(file);
}

triplebit::Dataset update_sources(const QueryOptions& options) {
    triplebit::Dataset sources(triplebit::Store{});
    for (const auto& [name, path] : options.named_graphs) {
        sources.add_graph(name, open_for_query(path.c_str(), options));
    }
    return sources;
}

void apply_sparql(triplebit::Store::Transaction& tx, std::istream& request,
                   const triplebit::Dataset& sources, std::string_view write_graph) {
    if (write_graph.empty()) tx.apply_sparql(request, sources);
    else tx.apply_sparql_to_graph(request, write_graph, sources);
}

void transaction(const char* path, std::istream& script, const QueryOptions& options) {
    using triplebit::Store;
    const auto memory = options.memory;
    const auto sources = update_sources(options);
    std::optional<Store::Transaction> active;
    std::optional<bool> commit;
    std::string line;
    while (std::getline(script, line)) {
        std::string_view text(line);
        constexpr std::string_view whitespace = " \t\r";
        const auto first = text.find_first_not_of(whitespace);
        if (first == std::string_view::npos || text[first] == '#') continue;
        text = text.substr(first, text.find_last_not_of(whitespace) - first + 1);
        if (commit) throw std::invalid_argument("unexpected statement after COMMIT or ROLLBACK");
        if (!active) {
            if (text != "BEGIN") throw std::invalid_argument("transaction script must start with BEGIN");
            active.emplace(memory ? Store::begin_disk(path, memory) : Store::begin(path));
            continue;
        }
        if (text == "COMMIT" || text == "ROLLBACK") {
            commit = text == "COMMIT";
            continue;
        }
        const auto separator = text.find_first_of(whitespace);
        const auto command = text.substr(0, separator);
        if (separator == std::string_view::npos ||
            (command != "INSERT" && command != "DELETE" && command != "SPARQL")) {
            throw std::invalid_argument("expected INSERT <file>, DELETE <file>, SPARQL <file>, COMMIT or ROLLBACK");
        }
        const auto file = text.substr(text.find_first_not_of(whitespace, separator));
        if (file == "-") throw std::invalid_argument("transaction statements require a triple file path");
        with_input(file, [&](std::istream& input) {
            if (command == "SPARQL") apply_sparql(*active, input, sources, options.write_graph);
            else active->apply(input, command == "INSERT" ? Store::Edit::Insert : Store::Edit::Delete);
        });
    }
    if (!script.eof() || script.bad()) throw std::runtime_error("read transaction script failed");
    if (!commit) throw std::invalid_argument("transaction script must end with COMMIT or ROLLBACK");
    if (*commit) {
        const auto result = active->commit();
        std::cerr << "committed: deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
    } else {
        active->rollback();
        std::cerr << "rolled back\n";
    }
}

using LocalSources = std::map<std::string, std::string, std::less<>>;

std::pair<std::string, std::string> shacl_scope(std::string_view data, std::string_view shapes) {
    using triplebit::detail::RdfKind;
    if ((data != "DEFAULT" && triplebit::detail::rdf_value(data).kind != RdfKind::Iri) ||
        triplebit::detail::rdf_value(shapes).kind != RdfKind::Iri || data == shapes) {
        throw std::invalid_argument("expected DEFAULT or a data IRI and a separate named shapes IRI");
    }
    return {data == "DEFAULT" ? std::string{} : std::string(data), std::string(shapes)};
}

struct ManagedWriteOptions {
    LocalSources documents;
    std::chrono::milliseconds timeout{};
    std::size_t graph_workspace = 0;
    std::size_t address_space_mib = 0;
    std::uint64_t recorded_min_free_bytes = 0;
    std::optional<std::pair<std::string, std::string>> validation;
    std::optional<std::string_view> expected_version;
    std::optional<std::string_view> request_id;
    bool with_receipt = false;
    bool dry_run = false;
};

ManagedWriteOptions managed_write_options(int argc, char** argv, bool transaction) {
    ManagedWriteOptions options;
    for (int i = 4; i < argc;) {
        const std::string_view option = argv[i];
        if (option == "--load-source" && i + 2 < argc) {
            if (!options.documents.emplace(argv[i + 1], argv[i + 2]).second)
                throw std::invalid_argument("duplicate LOAD source");
            i += 3;
        } else if (option == "--validate" && i + 2 < argc && !options.validation) {
            options.validation = shacl_scope(argv[i + 1], argv[i + 2]);
            i += 3;
        } else if (transaction && option == "--timeout-ms" && i + 1 < argc && options.timeout.count() == 0) {
            using namespace std::chrono;
            constexpr auto maximum = duration_cast<milliseconds>(steady_clock::duration::max() / 2).count();
            options.timeout = milliseconds(number_option(argv[i + 1], maximum, "expected a positive --timeout-ms value"));
            i += 2;
        } else if (transaction && option == "--with-receipt") {
            if (options.with_receipt) throw std::invalid_argument("duplicate --with-receipt");
            options.with_receipt = true;
            ++i;
        } else if (!transaction && option == "--request-id" && !options.request_id && i + 1 < argc) {
            const std::string_view id(argv[i + 1]);
            if (id.size() != 32 || id.find_first_not_of("0123456789abcdef") != id.npos)
                throw std::invalid_argument("--request-id requires 32 lowercase hexadecimal digits");
            options.request_id = id;
            i += 2;
        } else if (!transaction && option == "--recorded-min-free-bytes" && !options.recorded_min_free_bytes && i + 1 < argc) {
            options.recorded_min_free_bytes = number_option(argv[i + 1], std::numeric_limits<std::int64_t>::max(),
                "expected --recorded-min-free-bytes in 1..9223372036854775807");
            i += 2;
        } else if (!transaction && option == "--dry-run" && !options.dry_run) {
            options.dry_run = true;
            ++i;
        } else if (!transaction && option == "--address-space-mib" && i + 1 < argc && !options.address_space_mib) {
            options.address_space_mib = number_option(argv[i + 1],
                std::numeric_limits<std::size_t>::max() / (1024 * 1024),
                "expected a positive --address-space-mib value");
            i += 2;
        } else if (option == "--expect-version") {
            if (options.expected_version || i + 1 >= argc || std::string_view(argv[i + 1]).empty() ||
                std::string_view(argv[i + 1]).starts_with("--"))
                throw std::invalid_argument("--expect-version requires one nonempty dataset version");
            options.expected_version = argv[i + 1];
            i += 2;
        } else if (transaction && option == "--graph-memory-mib" && i + 1 < argc && options.graph_workspace == 0) {
            constexpr auto mib_bytes = std::size_t{1024 * 1024};
            options.graph_workspace = mib_bytes * number_option(argv[i + 1],
                std::numeric_limits<std::size_t>::max() / mib_bytes, "expected a positive --graph-memory-mib value");
            i += 2;
        } else {
            throw std::invalid_argument(transaction ?
                "expected --load-source, --timeout-ms, --graph-memory-mib, --expect-version, --with-receipt or --validate DEFAULT|<data-iri> <shapes-iri>"
                : "expected --expect-version, --dry-run, --address-space-mib, --load-source or --validate DEFAULT|<data-iri> <shapes-iri> [--request-id <id>]");
        }
    }
    if (options.with_receipt && !options.expected_version)
        throw std::invalid_argument("--with-receipt requires --expect-version and BEGIN GRAPH EDITS");
    if (options.dry_run && !options.expected_version)
        throw std::invalid_argument("--dry-run requires --expect-version");
    if (options.address_space_mib && !options.dry_run && !options.request_id)
        throw std::invalid_argument("--address-space-mib requires --dry-run or a guarded --request-id write");
    if (options.recorded_min_free_bytes && !options.request_id)
        throw std::invalid_argument("--recorded-min-free-bytes requires a guarded --request-id write");
    if (options.request_id && (!options.expected_version || !options.validation || options.dry_run || !options.documents.empty()))
        throw std::invalid_argument("--request-id requires --expect-version and --validate; no --dry-run or --load-source");

    return options;
}

triplebit::Store::UpdateResult commit_managed(triplebit::DatasetStore::Transaction& tx,
                                                const ManagedWriteOptions& options) {
    if (!options.validation) return tx.commit();
    const auto& [data, shapes] = *options.validation;
    return tx.commit_validated(data, shapes);
}

triplebit::Store::UpdateResult apply_managed_update(triplebit::DatasetStore::Transaction& tx,
                                                  std::istream& request, const LocalSources& documents) {
    return tx.apply_sparql(request, [&](std::string_view iri) {
        const auto it = documents.find(iri);
        if (it == documents.end()) throw std::runtime_error("unmapped LOAD source: " + std::string(iri));
        std::ifstream input(it->second, std::ios::binary);
        if (!input) throw std::runtime_error("cannot open LOAD source: " + it->second);
        return triplebit::Store::build(input);
    });
}

void csv_field(std::ostream& out, std::string_view value, bool single_field) {
    const bool quote = (single_field && value.empty()) || value.find_first_of(",\"\r\n") != value.npos;
    if (quote) out.put('"');
    for (const char c : value) {
        if (quote && c == '"') out.put('"');
        out.put(c);
    }
    if (quote) out.put('"');
}

void print_csv(const triplebit::Dataset& store, const triplebit::Query& query,
               std::size_t threads, std::stop_token stop, std::ostream& out) {
    using namespace triplebit::detail;
    if (query.form != triplebit::Query::Form::Select)
        throw std::invalid_argument("--format csv requires SELECT");
    const bool single_field = query.projection.size() == 1;
    for (std::size_t i = 0; i < query.projection.size(); ++i) {
        if (i) out.put(',');
        csv_field(out, query.projection[i], single_field);
    }
    out << "\r\n";
    store.select(query, [&](const triplebit::Store::Row& row) {
        if (row.size() != query.projection.size()) throw std::logic_error("wrong CSV binding count");
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (i) out.put(',');
            const auto term = row[i];
            if (term.empty() || term.starts_with("_:")) {
                csv_field(out, term, single_field);
            } else {
                const auto value = rdf_value(term);
                if (value.kind == RdfKind::Invalid) throw std::logic_error("invalid RDF binding");
                csv_field(out, unescape(value.lexical, std::pmr::get_default_resource()), single_field);
            }
        }
        out << "\r\n";
        if (!out) throw std::runtime_error("output write failed");
    }, threads, stop);
}

std::string xml_value(std::string_view value, bool attribute = false) {
    std::string result;
    result.reserve(value.size());
    while (!value.empty()) {
        const auto original = value;
        unsigned cp = 0;
        if (!triplebit::detail::next_scalar(value, cp) ||
            (cp < 0x20 && cp != 0x9 && cp != 0xa && cp != 0xd) || cp == 0xfffe || cp == 0xffff)
            throw std::runtime_error("RDF result contains a character not representable in XML 1.0");
        if (cp == '&') result += "&amp;";
        else if (cp == '<') result += "&lt;";
        else if (cp == '>') result += "&gt;";
        else if (cp == 0xd) result += "&#13;";
        else if (attribute && cp == '"') result += "&quot;";
        else if (attribute && cp == 0xa) result += "&#10;";
        else if (attribute && cp == 0x9) result += "&#9;";
        else result += original.substr(0, original.size() - value.size());
    }
    return result;
}

void print_xml(const triplebit::Dataset& store, const triplebit::Query& query,
               std::size_t threads, std::stop_token stop, std::ostream& out) {
    using Form = triplebit::Query::Form;
    using namespace triplebit::detail;
    if (query.form != Form::Select && query.form != Form::Ask)
        throw std::invalid_argument("--format xml requires SELECT or ASK");
    constexpr std::string_view root = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>"
        "<sparql xmlns=\"http://www.w3.org/2005/sparql-results#\">";
    if (query.form == Form::Ask) {
        const bool found = store.ask(query, threads, stop);
        out << root << "<head/><boolean>" << (found ? "true" : "false") << "</boolean></sparql>";
        return;
    }
    std::vector<std::string> names;
    names.reserve(query.projection.size());
    for (const auto& name : query.projection) names.push_back(xml_value(name, true));
    out << root << "<head>";
    for (const auto& name : names) out << "<variable name=\"" << name << "\"/>";
    out << "</head><results>";
    const auto decode = [](std::string_view value) { return unescape(value, std::pmr::get_default_resource()); };
    store.select(query, [&](const triplebit::Store::Row& row) {
        if (row.size() != names.size()) throw std::logic_error("wrong XML binding count");
        out << "<result>";
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (row[i].empty()) continue;
            const auto rdf = rdf_value(row[i]);
            if (rdf.kind == RdfKind::Invalid) throw std::logic_error("invalid RDF binding");
            const auto tag = rdf.kind == RdfKind::Iri ? "uri" : rdf.kind == RdfKind::Blank ? "bnode" : "literal";
            const auto text = rdf.kind == RdfKind::Blank ? xml_value(rdf.lexical) : xml_value(decode(rdf.lexical));
            out << "<binding name=\"" << names[i] << "\"><" << tag;
            if (!rdf.language.empty()) out << " xml:lang=\"" << xml_value(rdf.language, true) << '"';
            else if (!rdf.datatype.empty()) out << " datatype=\"" << xml_value(decode(rdf.datatype), true) << '"';
            out << '>' << text << "</" << tag << "></binding>";
        }
        out << "</result>";
        if (!out) throw std::runtime_error("output write failed");
    }, threads, stop);
    out << "</results></sparql>";
}

void print_tsv(const triplebit::Dataset& store, const triplebit::Query& query,
               std::size_t threads, std::stop_token stop, std::ostream& out) {
    if (query.form != triplebit::Query::Form::Select)
        throw std::invalid_argument("--format tsv requires SELECT");
    for (std::size_t i = 0; i < query.projection.size(); ++i)
        out << (i ? "\t?" : "?") << query.projection[i];
    out << '\n';
    store.select(query, [&](const triplebit::Store::Row& row) {
        write_row(out, row);
        if (!out) throw std::runtime_error("output write failed");
    }, threads, stop);
}

void json_string(std::ostream& out, std::string_view value) {
    constexpr std::string_view hex = "0123456789abcdef";
    out.put('"');
    for (const unsigned char byte : value) {
        switch (byte) {
            case '"': out << "\\\""; break;
            case '\\': out << "\\\\"; break;
            case '\b': out << "\\b"; break;
            case '\f': out << "\\f"; break;
            case '\n': out << "\\n"; break;
            case '\r': out << "\\r"; break;
            case '\t': out << "\\t"; break;
            default:
                if (byte < 0x20) out << "\\u00" << hex[byte >> 4] << hex[byte & 0x0f];
                else out.put(static_cast<char>(byte));
        }
    }
    out.put('"');
}

void json_write_receipt_usage(std::ostream& out, const triplebit::DatasetStore::WriteReceiptUsage& usage) {
    out << "{\"version\":";
    json_string(out, usage.version);
    out << ",\"used\":" << usage.used << ",\"limit\":" << usage.limit
        << ",\"remaining\":" << (usage.used < usage.limit ? usage.limit - usage.used : 0) << '}';
}

void json_write_receipt(std::ostream& out, std::string_view request_id,
                        const std::optional<triplebit::DatasetStore::RecordedWrite>& receipt) {
    out << "{\"status\":";
    json_string(out, receipt ? "committed" : "not_observed");
    out << ",\"request_id\":";
    json_string(out, request_id);
    if (receipt) {
        out << ",\"previous_version\":";
        json_string(out, receipt->previous_version);
        out << ",\"committed_version\":";
        json_string(out, receipt->committed_version);
        out << ",\"inserted\":" << receipt->changes.inserted
            << ",\"deleted\":" << receipt->changes.deleted;
    }
    out << '}';
}

void json_graph_name(std::ostream& out, std::string_view name) {
    if (name.empty()) {
        out << "null";
        return;
    }
    // Return the raw RDF IRI, not a SPARQL token or a URL-encoded value.
    const auto value = triplebit::detail::rdf_value(name);
    if (value.kind != triplebit::detail::RdfKind::Iri)
        throw std::runtime_error("invalid named graph in catalog");
    json_string(out, triplebit::detail::unescape(value.lexical, std::pmr::get_default_resource()));
}

void print_checkpoint_plan(const triplebit::DatasetStore::CheckpointPlan& plan, bool wal_only) {
    std::cout << (wal_only ? "{\"scope\":\"wal_compaction_plan\",\"version\":"
                           : "{\"scope\":\"checkpoint_plan\",\"version\":");
    json_string(std::cout, plan.version);
    std::cout << ",\"min_wal_segments\":" << plan.min_wal_segments << ",\"eligible_graphs\":[";
    bool comma = false;
    for (const auto& [graph, segments] : plan.eligible) {
        if (comma) std::cout.put(',');
        comma = true;
        std::cout << "{\"graph\":";
        json_graph_name(std::cout, graph);
        std::cout << ",\"wal_segments\":" << segments << '}';
    }
    std::cout << "],\"skipped_graphs\":" << plan.skipped_graphs;
    if (wal_only) {
        constexpr auto limit = triplebit::DatasetStore::max_wal_compaction_graphs;
        std::cout << ",\"eligible_graph_limit\":" << limit << ",\"graph_limit_exceeded\":"
                  << (plan.eligible.size() > limit ? "true" : "false");
    }
    std::cout << "}\n";
}


// Whole-catalog receipts are opt-in and either use the current pin or compare
// an expectation. Keeping these mutually exclusive also catches wrong scopes.
std::optional<std::string_view> catalog_receipt_options(int argc, char* argv[], int first) {
    if (argc == first + 1 && std::string_view(argv[first]) == "--with-version") return {};
    if (argc == first + 2 && std::string_view(argv[first]) == "--expect-version" && *argv[first + 1])
        return argv[first + 1];
    throw std::invalid_argument("expected --with-version or --expect-version and a nonempty catalog version");
}

// Local graph maintenance accepts the same scope and each catalog's optional pin.
std::pair<std::string_view, std::optional<std::string_view>> graph_maintenance_scope(
    int argc, char* argv[], bool archive = false) {
    const std::string_view pin = archive ? "--expect-archive-id" : "--expect-version";
    if ((argc != 5 && argc != 7) || std::string_view(argv[3]) != "--graph")
        throw std::invalid_argument("expected --graph DEFAULT or a named IRI, optionally with " + std::string(pin));
    std::string_view name(argv[4]);
    if (name == "DEFAULT") name = {};
    else if (triplebit::detail::rdf_value(name).kind != triplebit::detail::RdfKind::Iri)
        throw std::invalid_argument("expected DEFAULT or a named graph IRI");
    std::optional<std::string_view> expected;
    if (argc == 7) {
        if (std::string_view(argv[5]) != pin || !*argv[6] ||
            (archive && std::string_view(argv[6]).starts_with("--")))
            throw std::invalid_argument("expected " + std::string(pin) +
                (archive ? " and a nonempty archive ID" : " and a nonempty catalog version"));
        expected = argv[6];
    }
    return {name, expected};
}

void print_graph_page(int argc, char* argv[], bool archive = false, std::chrono::milliseconds timeout = {}) {
    std::size_t offset = 0, limit = 50;
    bool offset_set = false, limit_set = false, with_wal = false, with_wal_bytes = false;
    std::optional<std::string_view> expected_version;
    for (int i = archive ? 3 : 4; i < argc; ++i) {
        const std::string_view key(argv[i]);
        if (!archive && key == "--with-wal") {
            if (with_wal) throw std::invalid_argument("repeated --with-wal");
            with_wal = true;
            continue;
        }
        if (!archive && key == "--with-wal-bytes") {
            if (with_wal_bytes) throw std::invalid_argument("repeated --with-wal-bytes");
            with_wal_bytes = true;
            continue;
        }
        if (++i == argc) throw std::invalid_argument("missing graph page option value");
        const std::string_view value(argv[i]);
        if (key == "--offset" && !offset_set) {
            const auto end = value.data() + value.size();
            const auto parsed = std::from_chars(value.data(), end, offset);
            if (parsed.ec != std::errc{} || parsed.ptr != end)
                throw std::invalid_argument("graph offset must be a nonnegative integer");
            offset_set = true;
        } else if (key == "--limit" && !limit_set) {
            limit = number_option(value, triplebit::DatasetStore::max_graph_page, "graph page limit must be 1..100");
            limit_set = true;
        } else if (key == (archive ? "--expect-archive-id" : "--expect-version") &&
                   !expected_version && !value.empty() && !value.starts_with("--")) {
            expected_version = value;
        } else {
            throw std::invalid_argument("unknown, repeated, or empty graph page option");
        }
    }
    triplebit::DatasetStore::GraphWalPage result;
    std::vector<std::uint64_t> wal_bytes;
    if (archive) {
        auto listed = triplebit::DatasetStore::list_backup_graph_page(argv[2], offset, limit, expected_version);
        result.page = {std::move(listed.archive_id), std::move(listed.names), listed.next_offset};
    } else {
        with_deadline(timeout, [&](std::stop_token stop) {
            if (with_wal_bytes) {
                auto sized = triplebit::DatasetStore::list_graph_wal_size_page(argv[2], offset, limit, expected_version, stop);
                result = std::move(sized.catalog);
                wal_bytes = std::move(sized.wal_logical_bytes);
            } else if (with_wal) {
                result = triplebit::DatasetStore::list_graph_wal_page(argv[2], offset, limit, expected_version, stop);
            } else {
                result.page = triplebit::DatasetStore::list_graph_page(argv[2], offset, limit, expected_version, stop);
            }
        }, "dataset list timed out");
    }
    const auto& page = result.page;
    std::cout << (archive ? "{\"check\":\"catalog_only\",\"archive_id\":" : "{\"version\":");
    json_string(std::cout, page.version);
    std::cout << ",\"graphs\":[";
    for (std::size_t i = 0; i < page.names.size(); ++i) {
        if (i) std::cout.put(',');
        json_graph_name(std::cout, page.names[i]);
    }
    if (with_wal || with_wal_bytes) {
        std::cout << "],\"wal_segments\":[";
        for (std::size_t i = 0; i < result.wal_segments.size(); ++i) {
            if (i) std::cout.put(',');
            std::cout << result.wal_segments[i];
        }
    }
    if (with_wal_bytes) {
        std::cout << "],\"wal_logical_bytes\":[";
        for (std::size_t i = 0; i < wal_bytes.size(); ++i) {
            if (i) std::cout.put(',');
            std::cout << wal_bytes[i];
        }
    }
    std::cout << "],\"next_offset\":";
    if (page.next_offset) std::cout << *page.next_offset;
    else std::cout << "null";
    std::cout << "}\n";
}

struct ShaclReportScope {
    std::string_view version, data_graph, shapes_graph;
};

void print_shacl_report(std::ostream& out, const std::vector<triplebit::ShaclResult>& results,
                        const std::optional<ShaclReportScope>& scope = {}) {
    out << "{\"conforms\":" << (results.empty() ? "true" : "false");
    if (scope) {
        out << ",\"version\":";
        json_string(out, scope->version);
        out << ",\"data_graph\":";
        json_graph_name(out, scope->data_graph);
        out << ",\"shapes_graph\":";
        json_graph_name(out, scope->shapes_graph);
    }
    out << ",\"results\":[";
    bool first = true;
    for (const auto& result : results) {
        if (!first) out.put(',');
        first = false;
        out << "{\"shape\":";
        json_string(out, result.source_shape);
        out << ",\"focus\":";
        json_string(out, result.focus_node);
        out << ",\"path\":";
        if (result.path.empty()) out << "null";
        else json_string(out, result.path);
        if (!result.inverse_predicate.empty()) {
            out << ",\"inverse_predicate\":";
            json_string(out, result.inverse_predicate);
        }
        if (!result.severity.empty()) {
            out << ",\"severity\":";
            json_string(out, result.severity);
        }
        if (!result.messages.empty()) {
            out << ",\"messages\":[";
            bool first_message = true;
            for (const auto& message : result.messages) {
                if (!first_message) out.put(',');
                first_message = false;
                json_string(out, message);
            }
            out.put(']');
        }
        using Kind = triplebit::ShaclResult::Kind;
        if (result.kind == Kind::MinCount || result.kind == Kind::MaxCount) {
            out << ",\"constraint\":\"" << (result.kind == Kind::MinCount ? "minCount" : "maxCount")
                << "\",\"count\":" << result.count << ",\"bound\":" << result.bound;
        } else if (result.kind == Kind::QualifiedMinCount || result.kind == Kind::QualifiedMaxCount) {
            out << ",\"constraint\":\"" << (result.kind == Kind::QualifiedMinCount ? "qualifiedMinCount" : "qualifiedMaxCount")
                << "\",\"count\":" << result.count << ",\"bound\":" << result.bound << ",\"expected\":";
            json_string(out, result.expected);
        } else if (result.kind == Kind::MinLength || result.kind == Kind::MaxLength) {
            out << ",\"constraint\":\"" << (result.kind == Kind::MinLength ? "minLength" : "maxLength")
                << "\",\"value\":";
            json_string(out, result.value);
            out << ",\"length\":";
            if (result.length) out << *result.length;
            else out << "null";
            out << ",\"bound\":" << result.bound;
        } else if (result.kind == Kind::UniqueLang) {
            out << ",\"constraint\":\"uniqueLang\",\"language\":";
            json_string(out, result.expected);
            out << ",\"count\":" << result.count;
        } else if (result.kind == Kind::HasValue) {
            out << ",\"constraint\":\"hasValue\",\"expected\":";
            json_string(out, result.expected);
        } else if (result.kind == Kind::Closed) {
            out << ",\"constraint\":\"closed\",\"value\":";
            json_string(out, result.value);
        } else {
            const char* constraint = result.kind == Kind::Pattern ? "pattern" :
                result.kind == Kind::MinInclusive ? "minInclusive" :
                result.kind == Kind::MaxInclusive ? "maxInclusive" :
                result.kind == Kind::MinExclusive ? "minExclusive" :
                result.kind == Kind::MaxExclusive ? "maxExclusive" :
                result.kind == Kind::Equals ? "equals" :
                result.kind == Kind::Disjoint ? "disjoint" :
                result.kind == Kind::LessThan ? "lessThan" :
                result.kind == Kind::LessThanOrEquals ? "lessThanOrEquals" :
                result.kind == Kind::LanguageIn ? "languageIn" :
                result.kind == Kind::In ? "in" : result.kind == Kind::NodeKind ? "nodeKind" :
                result.kind == Kind::Or ? "or" : result.kind == Kind::And ? "and" :
                result.kind == Kind::Xone ? "xone" : result.kind == Kind::Not ? "not" :
                result.kind == Kind::Node ? "node" :
                result.kind == Kind::Datatype ? "datatype" : "class";
            out << ",\"constraint\":\"" << constraint << "\",\"value\":";
            json_string(out, result.value);
            out << ",\"expected\":";
            json_string(out, result.expected);
            if (!result.comparison_value.empty()) {
                out << ",\"comparison_value\":";
                json_string(out, result.comparison_value);
            }
        }
        out.put('}');
    }
    out << "]}\n";
}

std::chrono::milliseconds copy_timeout(const char* value);

int validate_managed_shacl(int argc, char** argv) {
    const auto [data_graph, shapes_graph] = shacl_scope(argv[3], argv[4]);
    std::size_t workspace = 0;
    std::chrono::milliseconds timeout{};
    bool with_version = false;
    std::optional<std::string_view> expected;
    for (int i = 5; i < argc; ++i) {
        const std::string_view option(argv[i]);
        if (option == "--with-version" && !with_version && !expected) {
            with_version = true;
            continue;
        }
        if (i + 1 >= argc) throw std::invalid_argument("missing SHACL option value");
        const std::string_view value(argv[++i]);
        if (option == "--expect-version" && !with_version && !expected &&
            !value.empty() && !value.starts_with("--")) {
            expected = value;
        } else if (option == "--graph-memory-mib" && workspace == 0) {
            constexpr std::size_t mib = 1024 * 1024;
            workspace = mib * number_option(value, std::numeric_limits<std::size_t>::max() / mib,
                                            "expected a positive --graph-memory-mib value");
        } else if (option == "--timeout-ms" && !timeout.count()) {
            timeout = copy_timeout(argv[i]);
        } else {
            throw std::invalid_argument("expected --with-version, --expect-version <token>, --graph-memory-mib <N> or --timeout-ms <N>; "
                                        "unexpected, repeated, or invalid SHACL option " + std::string(option));
        }
    }
    triplebit::DatasetStore::GraphValidation report;
    with_deadline(timeout, [&](std::stop_token stop) {
        report = triplebit::DatasetStore::validate_graph(argv[2], data_graph, shapes_graph, workspace, expected, stop);
    }, "SHACL validation timed out");
    std::optional<ShaclReportScope> scope;
    if (with_version || expected) scope.emplace(ShaclReportScope{report.version, data_graph, shapes_graph});
    print_shacl_report(std::cout, report.violations, scope);
    std::cout.flush();
    if (!std::cout) throw std::runtime_error("output write failed");
    return report.violations.empty() ? 0 : 3;
}

struct ExplorationVersion {
    bool enabled = false;
    std::optional<std::string_view> expected;
};

triplebit::NeighborOptions neighbor_options(int argc, char** argv, int first,
                                           ExplorationVersion& version, std::size_t* hops = nullptr) {
    triplebit::NeighborOptions result;
    bool direction = false, range = false, limit = false, hop_limit = false;
    for (int i = first; i < argc; ++i) {
        const std::string_view option = argv[i];
        if (option == "--all-graphs" && !range) {
            result.graph.reset();
            range = true;
            continue;
        }
        if (option == "--with-version" && !version.enabled) {
            version.enabled = true;
            continue;
        }
        if (i + 1 == argc) throw std::invalid_argument("missing neighbor option value");
        const std::string_view value = argv[++i];
        if (option == "--expect-version" && !version.enabled && !value.empty() && value.size() <= 128) {
            version.enabled = true;
            version.expected = value;
        } else if (option == "--graph" && !range && !value.empty()) {
            result.graph = value;
            range = true;
        } else if (option == "--predicate" && !value.empty()) {
            if (result.predicates.size() == triplebit::NeighborOptions::max_allowed_predicates)
                throw std::invalid_argument("expected at most eight distinct predicate IRIs");
            result.predicates.emplace_back(value);
        } else if (option == "--direction" && !direction) {
            if (value == "out") result.direction = triplebit::EdgeDirection::Out;
            else if (value == "in") result.direction = triplebit::EdgeDirection::In;
            else if (value == "both") result.direction = triplebit::EdgeDirection::Both;
            else throw std::invalid_argument("expected --direction out, in or both");
            direction = true;
        } else if (option == "--max-edges" && !limit) {
            result.max_edges = number_option(value, triplebit::NeighborOptions::max_allowed_edges,
                                             "expected --max-edges <1..10000>");
            limit = true;
        } else if (option == "--max-hops" && hops && !hop_limit) {
            *hops = number_option(value, triplebit::ShortestPathOptions::max_allowed_hops,
                                  "expected --max-hops <1..64>");
            hop_limit = true;
        } else {
            throw std::invalid_argument("unexpected or duplicate neighbor option " + std::string(option));
        }
    }
    return result;
}

std::pair<triplebit::Dataset, std::string> open_versioned_exploration(
    const std::filesystem::path& directory, const triplebit::NeighborOptions& options,
    std::optional<std::string_view> expected) {
    constexpr std::size_t workspace = 1U << 20;
    if (!options.graph) return triplebit::DatasetStore::open_versioned_disk(directory, workspace, expected);
    auto [view, token] = triplebit::DatasetStore::open_versioned_disk_graph(directory, *options.graph, workspace, expected);
    if (options.graph->empty()) return {triplebit::Dataset(std::move(view)), std::move(token)};
    // Keep the original named graph in returned edges; do not alias it to the default.
    triplebit::Dataset scoped(triplebit::Store{});
    scoped.add_graph(*options.graph, std::move(view));
    return {std::move(scoped), std::move(token)};
}

void maintenance_progress_line(const std::string& line) {
    // These observers can run while maintenance holds publication locks.
    // Pipe observers are advisory: emit one indivisible JSON line or drop
    // it rather than wait for a slow logger. Keep diagnostics on cerr and
    // restore fd flags immediately, including when the sink is full.
    struct stat sink {};
    if (::fstat(STDERR_FILENO, &sink) != 0) return;
    if (!S_ISFIFO(sink.st_mode)) {
        std::cerr << line;
        return;
    }
    const auto atomic_bytes = ::fpathconf(STDERR_FILENO, _PC_PIPE_BUF);
    if (line.size() > static_cast<std::size_t>(atomic_bytes > 0 ? atomic_bytes : _POSIX_PIPE_BUF)) return;
    const int old_flags = ::fcntl(STDERR_FILENO, F_GETFL);
    if (old_flags == -1) return;
    const bool change = !(old_flags & O_NONBLOCK);
    if (change && ::fcntl(STDERR_FILENO, F_SETFL, old_flags | O_NONBLOCK) == -1) return;
    (void)::write(STDERR_FILENO, line.data(), line.size());
    if (change) (void)::fcntl(STDERR_FILENO, F_SETFL, old_flags);
}

std::chrono::milliseconds copy_timeout(const char* value) {
    using namespace std::chrono;
    constexpr auto maximum = duration_cast<milliseconds>(steady_clock::duration::max() / 2).count();
    return milliseconds(number_option(value, maximum, "expected a positive --timeout-ms value"));
}

// Full verification is eager for each graph. Protect an explicitly bounded
// Linux CLI process rather than pretending that query workspace bounds apply
// to its dictionary, indexes, replay or receipt pages. Never raise an inherited
// soft or hard limit, and do not offer an unenforced limit on other platforms.
void limit_verification_address_space(std::size_t mib) {
#if defined(__linux__) && defined(RLIMIT_AS)
    constexpr std::size_t bytes_per_mib = 1024 * 1024;
    if (mib > std::numeric_limits<rlim_t>::max() / bytes_per_mib)
        throw std::invalid_argument("verification address-space limit is too large");
    const auto requested = static_cast<rlim_t>(mib) * bytes_per_mib;
    struct rlimit limits {};
    if (::getrlimit(RLIMIT_AS, &limits) != 0)
        throw std::system_error(errno, std::generic_category(), "read verification address-space limit");
    if (limits.rlim_cur == RLIM_INFINITY || requested < limits.rlim_cur) {
        limits.rlim_cur = requested;
        if (::setrlimit(RLIMIT_AS, &limits) != 0)
            throw std::system_error(errno, std::generic_category(), "set verification address-space limit");
    }
    // RLIMIT_AS does not shrink mappings already loaded by the dynamic
    // linker. Reject an impossible bound before reading catalog or RDF.
    const long page_size = ::sysconf(_SC_PAGESIZE);
    std::uint64_t mapped_pages = 0;
    std::ifstream statm("/proc/self/statm");
    if (page_size <= 0 || !(statm >> mapped_pages))
        throw std::runtime_error("cannot check current verification address space");
    if (mapped_pages > limits.rlim_cur / static_cast<rlim_t>(page_size))
        throw std::runtime_error("verification address-space limit is below current process mappings");
#else
    (void)mib;
    throw std::invalid_argument("--address-space-mib is supported only on Linux");
#endif
}

// A read-only verification subprocess may have only 32 MiB of address
// space. The default pthread stack (set by the inherited RLIMIT_STACK at
// process startup) can alone exceed that budget on an otherwise healthy
// graph. Use a dedicated small stack for its deadline watcher, without
// changing process-wide thread defaults or weakening the RLIMIT_AS check.
#ifdef __linux__
class BoundedVerificationTimer {
public:
    explicit BoundedVerificationTimer(std::chrono::milliseconds timeout)
        : until_(std::chrono::steady_clock::now() + timeout) {
        pthread_attr_t attr;
        int error = ::pthread_attr_init(&attr);
        if (error != 0) throw std::system_error(error, std::generic_category(), "initialize verification timer");
        const auto stack = std::max<std::size_t>(256 * 1024, PTHREAD_STACK_MIN);
        error = ::pthread_attr_setstacksize(&attr, stack);
        if (error == 0) error = ::pthread_create(&thread_, &attr, watch, this);
        ::pthread_attr_destroy(&attr);
        if (error != 0) throw std::system_error(error, std::generic_category(), "start bounded verification timer");
        running_ = true;
    }
    BoundedVerificationTimer(const BoundedVerificationTimer&) = delete;
    BoundedVerificationTimer& operator=(const BoundedVerificationTimer&) = delete;
    ~BoundedVerificationTimer() { finish(); }
    std::stop_token token() const noexcept { return source_.get_token(); }
    void finish() {
        if (!running_) return;
        {
            std::lock_guard lock(mutex_);
            done_ = true;
        }
        wake_.notify_one();
        ::pthread_join(thread_, nullptr);
        running_ = false;
    }
    // Only read the timer's failure after joining it.
    void rethrow_failure() const {
        if (failure_) std::rethrow_exception(failure_);
    }

private:
    static void* watch(void* self) noexcept {
        auto& timer = *static_cast<BoundedVerificationTimer*>(self);
        try {
            std::unique_lock lock(timer.mutex_);
            if (!timer.wake_.wait_until(lock, timer.until_, [&] { return timer.done_; })) {
                lock.unlock();
                timer.source_.request_stop();
            }
        } catch (...) {
            timer.failure_ = std::current_exception();
            timer.source_.request_stop();
        }
        return nullptr;
    }

    std::chrono::steady_clock::time_point until_;
    std::stop_source source_;
    std::mutex mutex_;
    std::condition_variable wake_;
    bool done_ = false, running_ = false;
    std::exception_ptr failure_;
    pthread_t thread_{};
};

template<class Action>
void with_bounded_verification_deadline(std::chrono::milliseconds timeout, Action action,
                                        const char* timeout_error) {
    if (timeout.count() == 0) {
        action(std::stop_token{});
        return;
    }
    BoundedVerificationTimer timer(timeout);
    try {
        action(timer.token());
    } catch (const std::runtime_error& error) {
        timer.finish();
        if (timer.token().stop_requested() && std::string_view(error.what()) == "query cancelled") {
            timer.rethrow_failure();
            throw std::runtime_error(timeout_error);
        }
        throw;
    }
    timer.finish();
    timer.rethrow_failure();
}
#endif

// Do not allocate a second string while reporting an exhausted address
// space. The diagnostics are static and used by the HTTP error contract.
class VerificationMemoryError final : public std::exception {
public:
    explicit VerificationMemoryError(const char* message) noexcept : message_(message) {}
    const char* what() const noexcept override { return message_; }
private:
    const char* message_;
};

// Resource flags follow the existing scope and receipt grammar, in either
// order. Keep the untouched prefix for exact duplicate/unknown option checks.
struct VerificationLimits {
    int argument_count;
    std::chrono::milliseconds timeout{};
    std::size_t address_mib = 0;

    VerificationLimits(int argc, char* argv[]) : argument_count(argc) {
        while (argument_count >= 5) {
            const std::string_view flag(argv[argument_count - 2]);
            if (flag == "--timeout-ms" && !timeout.count()) {
                timeout = copy_timeout(argv[argument_count - 1]);
            } else if (flag == "--address-space-mib" && !address_mib) {
                address_mib = number_option(argv[argument_count - 1],
                    std::numeric_limits<std::size_t>::max() / (1024 * 1024),
                    "expected a positive --address-space-mib value");
            } else break;
            argument_count -= 2;
        }
    }

    template<class Action>
    void verify(Action action, const char* timeout_error, const char* allocation_error) const {
        try {
            if (address_mib) {
                limit_verification_address_space(address_mib);
#ifdef __linux__
                with_bounded_verification_deadline(timeout, action, timeout_error);
                return;
#endif
            }
            with_deadline(timeout, action, timeout_error);
        } catch (const std::bad_alloc&) {
            if (!address_mib) throw;
            throw VerificationMemoryError(allocation_error);
        } catch (const std::system_error& error) {
            // C library file/mapping allocation can report ENOMEM rather
            // than throwing bad_alloc. Match the typed resource error only;
            // I/O, checksum, malformed RDF and other failures stay errors.
            if (!address_mib || error.code() != std::errc::not_enough_memory) throw;
            throw VerificationMemoryError(allocation_error);
        }
    }
};

triplebit::DatasetStore::DatasetCopyObserver copy_progress(bool enabled, const char* operation) {
    if (!enabled) return {};
    std::signal(SIGPIPE, SIG_IGN);
    return [operation](const triplebit::DatasetStore::DatasetCopyProgress& event) {
        using Phase = triplebit::DatasetStore::DatasetCopyProgress::Phase;
        auto phase = "started";
        switch (event.phase) {
            case Phase::Started: break;
            case Phase::GraphCopied: phase = "graph_copied"; break;
            case Phase::Publishing: phase = "publishing"; break;
            case Phase::Complete: phase = "complete"; break;
        }
        std::ostringstream line;
        line << "{\"operation\":\"" << operation << "\",\"phase\":\"" << phase
             << "\",\"copied_graphs\":" << event.copied_graphs
             << ",\"total_graphs\":" << event.total_graphs << "}\n";
        maintenance_progress_line(line.str());
    };
}

void checkpoint_progress(const triplebit::DatasetStore::CheckpointProgress& event) {
    if (!std::cerr) return;
    using Phase = triplebit::DatasetStore::CheckpointProgress::Phase;
    const char* phase = "waiting_for_lock";
    if (event.phase == Phase::Started) phase = "started";
    else if (event.phase == Phase::GraphStaged) phase = "graph_staged";
    else if (event.phase == Phase::Publishing) phase = "publishing";
    else if (event.phase == Phase::Complete) phase = "complete";
    else if (event.phase == Phase::Retrying) phase = "retrying";
    else if (event.phase == Phase::Restaging) phase = "restaging";
    else if (event.phase == Phase::WaitingToPublish) phase = "waiting_to_publish";
    else if (event.phase == Phase::Deferred) phase = "deferred";
    std::ostringstream line;
    line << "{\"phase\":\"" << phase << "\",\"staged_graphs\":" << event.staged_graphs
         << ",\"total_graphs\":" << event.total_graphs;
    if (event.phase == Phase::GraphStaged) {
        line << ",\"graph\":";
        if (event.graph.empty()) line << "null";
        else json_string(line, event.graph);
    }
    line << "}\n";
    maintenance_progress_line(line.str());
}

void checkpoint_timeout_diagnostic(triplebit::detail::CheckpointDiagnostic& trace) noexcept {
    // Advisory only: keep the typed timeout error/exit status even if the
    // observer is closed, full or fails to allocate the small JSON line.
    trace.finish();
    try {
        std::size_t limit = std::numeric_limits<std::size_t>::max();
        struct stat sink {};
        if (::fstat(STDERR_FILENO, &sink) != 0) return;
        if (S_ISFIFO(sink.st_mode)) {
            const auto atomic_bytes = ::fpathconf(STDERR_FILENO, _PC_PIPE_BUF);
            limit = static_cast<std::size_t>(atomic_bytes > 0 ? atomic_bytes : _POSIX_PIPE_BUF);
        }
        const auto line = triplebit::detail::checkpoint_diagnostic_json(trace, limit);
        if (line.empty()) return;
        // The checkpoint has already unwound; do not let an advisory write
        // to a closed pipe replace the ordinary typed timeout with SIGPIPE.
        std::signal(SIGPIPE, SIG_IGN);
        maintenance_progress_line(line);
    } catch (...) {
        // Reporting must never alter the authoritative failure.
    }
}

void print_checkpoint_timing(const triplebit::DatasetStore::CheckpointTiming& t, std::optional<bool> deferred) {
    std::cout << "{\"compacted_graphs\":" << t.compacted_graphs << ",\"total_ns\":" << t.total_ns
              << (deferred ? (*deferred ? ",\"deferred\":true" : ",\"deferred\":false") : "")
              << ",\"attempts\":[";
    for (std::size_t i = 0; i < t.attempt_count; ++i) {
        const auto& a = t.attempts[i];
        if (i) std::cout << ',';
        std::cout << "{\"locked_rebuild\":" << (a.locked_rebuild ? "true" : "false")
                  << ",\"staged_graphs\":" << a.staged_graphs
                  << ",\"writer_wait_ns\":" << a.writer_wait_ns
                  << ",\"writer_hold_ns\":" << a.writer_hold_ns
                  << ",\"catalog_pin_ns\":" << a.catalog_pin_ns
                  << ",\"graph_open_replay_ns\":" << a.graph_open_replay_ns
                  << ",\"encode_ns\":" << a.encode_ns
                  << ",\"snapshot_sync_ns\":" << a.snapshot_sync_ns
                  << ",\"revalidate_ns\":" << a.revalidate_ns
                  << ",\"install_ns\":" << a.install_ns
                  << ",\"catalog_publish_ns\":" << a.catalog_publish_ns << '}';
    }
    std::cout << "]}\n";
}

void vacuum_progress(const triplebit::DatasetStore::VacuumProgress& event) {
    if (!std::cerr) return;
    using Phase = triplebit::DatasetStore::VacuumProgress::Phase;
    const char* phase = "waiting_for_writer";
    if (event.phase == Phase::CheckingReaders) phase = "checking_readers";
    else if (event.phase == Phase::Verifying) phase = "verifying";
    else if (event.phase == Phase::GraphVerified) phase = "graph_verified";
    else if (event.phase == Phase::Reclaiming) phase = "reclaiming";
    else if (event.phase == Phase::FilesUnlinked) phase = "files_unlinked";
    else if (event.phase == Phase::Complete) phase = "complete";
    else if (event.phase == Phase::Prepared) phase = "prepared";
    else if (event.phase == Phase::Deferred) phase = "deferred";
    else if (event.phase == Phase::Previewing) phase = "previewing";
    else if (event.phase == Phase::PreviewComplete) phase = "preview_complete";
    std::ostringstream line;
    line << "{\"phase\":\"" << phase << "\",\"verified_graphs\":" << event.verified_graphs
         << ",\"total_graphs\":" << event.total_graphs << ",\"removed_files\":" << event.removed_files;
    if (event.phase == Phase::GraphVerified) {
        line << ",\"graph\":";
        if (event.graph.empty()) line << "null";
        else json_string(line, event.graph);
    }
    line << "}\n";
    maintenance_progress_line(line.str());
}

void print_traversal_edge(const triplebit::NeighborEdge& edge, std::size_t hop = 0) {
    std::cout << "{\"graph\":";
    if (edge.graph.empty()) std::cout << "null";
    else json_string(std::cout, edge.graph);
    std::cout << ",\"subject\":";
    json_string(std::cout, edge.subject);
    std::cout << ",\"predicate\":";
    json_string(std::cout, edge.predicate);
    std::cout << ",\"object\":";
    json_string(std::cout, edge.object);
    std::cout << ",\"neighbor\":";
    json_string(std::cout, edge.neighbor);
    std::cout << ",\"direction\":\"" << (edge.direction == triplebit::EdgeDirection::Out ? "out" : "in") << '\"';
    if (hop) std::cout << ",\"hop\":" << hop;
    std::cout.put('}');
}

void print_traversal_edges(const std::vector<triplebit::NeighborEdge>& edges) {
    bool first = true;
    std::cout.put('[');
    for (const auto& edge : edges) {
        if (!first) std::cout << ',';
        first = false;
        print_traversal_edge(edge);
    }
    std::cout.put(']');
}

void print_exploration_version(std::string_view version) {
    if (version.empty()) return;
    std::cout << ",\"version\":";
    json_string(std::cout, version);
}

void print_neighbors(const triplebit::NeighborResult& result, std::string_view version = {}) {
    std::cout << "{\"truncated\":" << (result.truncated ? "true" : "false") << ",\"edges\":";
    print_traversal_edges(result.edges);
    print_exploration_version(version);
    std::cout << "}\n";
}

void print_neighborhood(const triplebit::NeighborhoodResult& result, std::string_view version) {
    std::cout << "{\"root\":";
    json_string(std::cout, result.root);
    std::cout << ",\"truncated\":" << (result.truncated ? "true" : "false")
              << ",\"examined_edges\":" << result.examined_edges << ",\"edges\":[";
    bool first = true;
    for (const auto& discovery : result.discoveries) {
        if (!first) std::cout.put(',');
        first = false;
        print_traversal_edge(discovery.edge, discovery.hop);
    }
    std::cout.put(']');
    print_exploration_version(version);
    std::cout << "}\n";
}

void print_shortest_path(const triplebit::ShortestPathResult& result, std::string_view version = {}) {
    using Status = triplebit::ShortestPathResult::Status;
    const char* status = "unreachable";
    if (result.status == Status::Found) status = "found";
    else if (result.status == Status::EdgeLimit) status = "edge_limit";
    else if (result.status == Status::HopLimit) status = "hop_limit";
    std::cout << "{\"status\":\"" << status << "\",\"examined_edges\":" << result.examined_edges
              << ",\"edges\":";
    print_traversal_edges(result.edges);
    print_exploration_version(version);
    std::cout << "}\n";
}

void personalized_rank_command(int argc, char** argv) {
    using Options = triplebit::PersonalizedRankOptions;
    using Status = triplebit::PersonalizedRankResult::Status;
    Options options;
    std::optional<std::string_view> expected;
    std::set<std::string_view> used;
    std::chrono::milliseconds timeout{30000};
    for (int i = 4; i < argc; ++i) {
        const std::string_view name = argv[i];
        if (i + 1 == argc) throw std::invalid_argument("missing personalized rank option value");
        const std::string_view value = argv[++i];
        if (name == "--predicate") {
            if (value.empty() || value.size() > Options::max_term_bytes ||
                options.predicates.size() == triplebit::NeighborOptions::max_allowed_predicates)
                throw std::invalid_argument("expected one to eight bounded rank predicates");
            options.predicates.emplace_back(value);
            continue;
        }
        if (!used.insert(name).second) throw std::invalid_argument("duplicate personalized rank option");
        if (name == "--graph" && !value.empty() && value.size() <= Options::max_term_bytes)
            options.graph = value;
        else if (name == "--expect-version" && !value.empty() && value.size() <= 128)
            expected = value;
        else if (name == "--max-hops")
            options.max_hops = number_option(value, Options::max_allowed_hops, "expected --max-hops <1..8>");
        else if (name == "--max-nodes")
            options.max_nodes = number_option(value, Options::max_allowed_nodes, "expected --max-nodes <1..4096>");
        else if (name == "--max-edges")
            options.max_edges = number_option(value, Options::max_allowed_edges, "expected --max-edges <1..10000>");
        else if (name == "--iterations")
            options.iterations = number_option(value, Options::max_allowed_iterations, "expected --iterations <1..64>");
        else if (name == "--top-k")
            options.top_k = number_option(value, Options::max_allowed_top, "expected --top-k <1..100>");
        else if (name == "--timeout-ms")
            timeout = copy_timeout(argv[i]);
        else throw std::invalid_argument("unexpected or invalid personalized rank option " + std::string(name));
    }
    if (options.predicates.empty()) throw std::invalid_argument("personalized rank requires an explicit predicate");
    const std::string_view seed = argv[3];
    if (seed.size() > Options::max_term_bytes || !seed.starts_with('<') || !seed.ends_with('>'))
        throw std::invalid_argument("expected bounded rank seed IRI");
    triplebit::PersonalizedRankResult result;
    std::string version;
    with_deadline(timeout, [&](std::stop_token stop) {
        auto [view, token] = triplebit::DatasetStore::open_versioned_disk_graph(argv[2], options.graph, 1U << 20,
                                                                                expected, stop);
        triplebit::Dataset dataset(options.graph.empty() ? std::move(view) : triplebit::Store{});
        if (!options.graph.empty()) dataset.add_graph(options.graph, std::move(view));
        result = dataset.personalized_rank(argv[3], options, stop);
        version = std::move(token);
    }, "personalized rank timed out");
    const char* status = "complete";
    switch (result.status) {
        case Status::Complete: break;
        case Status::UnknownSeed: status = "unknown_seed"; break;
        case Status::NodeLimit: status = "node_limit"; break;
        case Status::EdgeLimit: status = "edge_limit"; break;
        case Status::TermLimit: status = "term_limit"; break;
        case Status::LabelLimit: status = "label_limit"; break;
        case Status::WorkspaceLimit: status = "workspace_limit"; break;
    }
    std::cout << std::setprecision(std::numeric_limits<double>::max_digits10)
              << "{\"status\":\"" << status << "\",\"seed\":";
    json_string(std::cout, result.seed);
    std::cout << ",\"graph\":";
    if (result.graph.empty()) std::cout << "null";
    else json_string(std::cout, result.graph);
    std::cout << ",\"predicates\":[";
    for (std::size_t i = 0; i < result.predicates.size(); ++i) {
        if (i) std::cout.put(',');
        json_string(std::cout, result.predicates[i]);
    }
    std::cout << "],\"max_hops\":" << result.max_hops
              << ",\"max_nodes\":" << options.max_nodes
              << ",\"max_edges\":" << options.max_edges
              << ",\"top_k\":" << options.top_k
              << ",\"requested_iterations\":" << options.iterations
              << ",\"damping\":" << Options::damping
              << ",\"examined_edges\":" << result.examined_edges
              << ",\"transition_edges\":" << result.transition_edges
              << ",\"discovered_nodes\":" << result.discovered_nodes
              << ",\"expanded_nodes\":" << result.expanded_nodes
              << ",\"iterations\":" << result.iterations
              << ",\"total_mass\":" << result.total_mass << ",\"ranks\":[";
    bool first = true;
    for (const auto& item : result.ranks) {
        if (!first) std::cout.put(',');
        first = false;
        std::cout << "{\"iri\":";
        json_string(std::cout, item.iri);
        std::cout << ",\"hop\":" << item.hop << ",\"score\":" << item.score << '}';
    }
    std::cout.put(']');
    print_exploration_version(version);
    std::cout << "}\n";
}

void print_json(const triplebit::Dataset& store, const triplebit::Query& query,
                std::size_t threads, std::stop_token stop, std::ostream& out) {
    using Form = triplebit::Query::Form;
    using namespace triplebit::detail;
    if (query.form == Form::Ask) {
        out << (store.ask(query, threads, stop) ? "{\"head\":{},\"boolean\":true}\n"
                                                     : "{\"head\":{},\"boolean\":false}\n");
        return;
    }
    if (query.form != Form::Select)
        throw std::invalid_argument("--format json requires SELECT or ASK");
    out << "{\"head\":{\"vars\":[";
    for (std::size_t i = 0; i < query.projection.size(); ++i) {
        if (i) out.put(',');
        json_string(out, query.projection[i]);
    }
    out << "]},\"results\":{\"bindings\":[";
    const auto decode = [](std::string_view value) { return unescape(value, std::pmr::get_default_resource()); };
    bool first_row = true;
    store.select(query, [&](const triplebit::Store::Row& row) {
        if (row.size() != query.projection.size()) throw std::logic_error("wrong JSON binding count");
        if (!first_row) out.put(',');
        first_row = false;
        out.put('{');
        bool first_binding = true;
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (row[i].empty()) continue;
            const auto rdf = rdf_value(row[i]);
            if (rdf.kind == RdfKind::Invalid) throw std::logic_error("invalid RDF binding");
            const auto type = rdf.kind == RdfKind::Iri ? "uri" : rdf.kind == RdfKind::Blank ? "bnode" : "literal";
            if (!first_binding) out.put(',');
            first_binding = false;
            json_string(out, query.projection[i]);
            out << ":{\"type\":\"" << type << "\",\"value\":";
            if (rdf.kind == RdfKind::Blank) json_string(out, rdf.lexical);
            else json_string(out, decode(rdf.lexical));
            if (!rdf.language.empty()) {
                out << ",\"xml:lang\":";
                json_string(out, rdf.language);
            } else if (!rdf.datatype.empty()) {
                out << ",\"datatype\":";
                json_string(out, decode(rdf.datatype));
            }
            out.put('}');
        }
        out.put('}');
        if (!out) throw std::runtime_error("output write failed");
    }, threads, stop);
    out << "]}}";
}

void print_query(const triplebit::Dataset& store, const triplebit::Query& query,
                 std::size_t threads, std::stop_token stop, std::ostream& out) {
    using Form = triplebit::Query::Form;
    switch (query.form) {
        case Form::Ask: out << (store.ask(query, threads, stop) ? "true" : "false") << '\n'; break;
        case Form::Construct: store.construct(query, [&](const auto& row) { write_rdf_triple(out, row); }, threads, stop); break;
        case Form::Describe: store.describe(query, [&](const auto& row) { write_rdf_triple(out, row); }, threads, stop); break;
        case Form::Select: store.select(query, [&](const auto& row) { write_row(out, row); }, threads, stop); break;
    }
}

void dataset_transaction(const char* path, std::istream& script, const ManagedWriteOptions& options) {
    bool graph_edits = false;
    std::optional<triplebit::DatasetStore::Transaction> active;
    std::optional<bool> commit;
    std::string line;
    std::size_t line_number = 0;
    while (std::getline(script, line)) {
        ++line_number;
        try {
            std::string_view text(line);
            constexpr std::string_view whitespace = " \t\r";
            const auto first = text.find_first_not_of(whitespace);
            if (first == text.npos || text[first] == '#') continue;
            text = text.substr(first, text.find_last_not_of(whitespace) - first + 1);
            if (commit) throw std::invalid_argument("unexpected statement after COMMIT or ROLLBACK");
            if (!active) {
                graph_edits = text == "BEGIN GRAPH EDITS";
                if (text != "BEGIN" && !graph_edits)
                    throw std::invalid_argument("transaction script must start with BEGIN or BEGIN GRAPH EDITS");
                if (graph_edits && options.validation)
                    throw std::invalid_argument("--validate requires BEGIN, not BEGIN GRAPH EDITS");
                if (options.graph_workspace && !graph_edits)
                    throw std::invalid_argument("--graph-memory-mib requires BEGIN GRAPH EDITS");
                if (options.with_receipt && !graph_edits)
                    throw std::invalid_argument("--with-receipt requires BEGIN GRAPH EDITS");
                if (options.expected_version) {
                    active.emplace(graph_edits ? triplebit::DatasetStore::begin_graph_edits_at(
                        path, *options.expected_version, options.graph_workspace) :
                        triplebit::DatasetStore::begin_at(path, *options.expected_version));
                } else {
                    active.emplace(graph_edits ? triplebit::DatasetStore::begin_graph_edits(path, options.graph_workspace) :
                                                 triplebit::DatasetStore::begin(path));
                }
                continue;
            }
            if (text == "COMMIT" || text == "ROLLBACK") {
                commit = text == "COMMIT";
                continue;
            }
            const auto separator = text.find_first_of(whitespace);
            const auto command = text.substr(0, separator);
            if (graph_edits) {
                const auto expected = "expected INSERT or DELETE with DEFAULT or <iri> and a local triples file";
                if (separator == text.npos || (command != "INSERT" && command != "DELETE"))
                    throw std::invalid_argument(expected);
                const auto scope = text.substr(text.find_first_not_of(whitespace, separator));
                const auto end = scope.find_first_of(whitespace);
                if (end == scope.npos) throw std::invalid_argument(expected);
                const auto graph = scope.substr(0, end);
                const auto file = scope.substr(scope.find_first_not_of(whitespace, end));
                if ((graph != "DEFAULT" && (!graph.starts_with('<') || !graph.ends_with('>'))) || file == "-")
                    throw std::invalid_argument(expected);
                with_input(file, [&](std::istream& input) {
                    active->apply(graph == "DEFAULT" ? std::string_view{} : graph, input,
                        command == "INSERT" ? triplebit::Store::Edit::Insert : triplebit::Store::Edit::Delete);
                });
                continue;
            }
            if (separator == text.npos || (command != "SPARQL" && command != "QUERY"))
                throw std::invalid_argument("expected SPARQL <file>, QUERY <file>, COMMIT or ROLLBACK");
            const auto file = text.substr(text.find_first_not_of(whitespace, separator));
            if (file == "-") throw std::invalid_argument("transaction statements require a local file path");
            with_input(file, [&](std::istream& input) {
                if (command == "SPARQL") {
                    apply_managed_update(*active, input, options.documents);
                } else {
                    const auto query = triplebit::parse_query(input);
                    const auto view = active->view();
                    with_deadline(options.timeout, [&](std::stop_token stop) { print_query(view, query, 1, stop, std::cout); });
                    std::cout.flush();
                    if (!std::cout) throw std::runtime_error("output write failed");
                }
            });
        } catch (const triplebit::StaleDatasetVersion&) {
            throw; // Keep the explicit precondition failure's exit status.
        } catch (const std::exception& error) {
            throw std::runtime_error("transaction script line " + std::to_string(line_number) + ": " + error.what());
        }
    }
    // Do not publish on COMMIT until all input has been validated.
    if (!script.eof() || script.bad()) throw std::runtime_error("read transaction script failed");
    if (!commit) throw std::invalid_argument("transaction script must end with COMMIT or ROLLBACK");
    if (*commit) {
        if (options.with_receipt) {
            const auto receipt = active->commit_with_receipt();
            std::cout << "{\"status\":\"committed\",\"previous_version\":";
            json_string(std::cout, receipt.previous_version);
            std::cout << ",\"committed_version\":";
            json_string(std::cout, receipt.committed_version);
            std::cout << ",\"inserted\":" << receipt.changes.inserted
                      << ",\"deleted\":" << receipt.changes.deleted << "}\n";
        } else {
            const auto result = commit_managed(*active, options);
            std::cerr << "committed: deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
        }
    } else {
        active->rollback();
        std::cerr << "rolled back\n";
    }
}

struct ProtocolResult {
    const char* media;
    std::size_t workspace;
    std::uint64_t spill;
};

template<class View, class Write>
ProtocolResult protocol_query(const View& store, const triplebit::Query& query,
                              std::size_t threads, std::stop_token stop, Write write) {
    using Form = triplebit::Query::Form;
    const bool ask = query.form == Form::Ask;
    if (query.form == Form::Select) {
        for (std::size_t i = 0; i < query.projection.size(); ++i) {
            write(i ? "\t?" : "?");
            write(query.projection[i]);
        }
        write("\n");
    }
    const auto profile = store.profile_runtime(query, [&](const triplebit::Store::Row& row) {
        if (ask) return;
        for (std::size_t i = 0; i < row.size(); ++i) {
            if (i) write(query.returns_graph() ? " " : "\t");
            write(row[i]);
        }
        write(query.returns_graph() ? " .\n" : "\n");
    }, threads, stop);
    if (ask) write(profile.output_rows ? "{\"head\":{},\"boolean\":true}\n" : "{\"head\":{},\"boolean\":false}\n");
    const auto& a = profile.algebra;
    const auto spill = a.sort_spill_bytes + a.group_spill_bytes + a.aggregate_distinct_spill_bytes +
        a.aggregate_replay_spill_bytes + a.construct_spill_bytes + a.describe_resource_sort.bytes + a.describe_graph_sort.bytes;
    return {ask ? "application/sparql-results+json" : query.returns_graph() ? "application/n-triples" :
                "text/tab-separated-values", a.peak_workspace_bytes, spill};
}

// Volatile preview deliberately excludes named graphs, even under EXISTS,
// BIND and subqueries. A dataset clause must never resolve a source.
bool memory_query_group(const triplebit::Query::Group& group);
bool memory_query_expression(const triplebit::Query::Expression& expression) {
    if (expression.pattern && !memory_query_group(*expression.pattern)) return false;
    return std::all_of(expression.args.begin(), expression.args.end(), memory_query_expression);
}
bool memory_query_group(const triplebit::Query::Group& group) {
    if (!std::all_of(group.filters.begin(), group.filters.end(), memory_query_expression)) return false;
    for (const auto& step : group.steps) {
        if (step.kind == triplebit::Query::Step::Kind::Graph ||
            step.kind == triplebit::Query::Step::Kind::Subquery || step.subquery) return false;
        if (step.group && !memory_query_group(*step.group)) return false;
        for (const auto& branch : step.branches)
            if (branch && !memory_query_group(*branch)) return false;
        if (!memory_query_expression(step.assignment)) return false;
    }
    return true;
}
bool memory_query_allowed(const triplebit::Query& query) {
    using Form = triplebit::Query::Form;
    if ((query.form != Form::Select && query.form != Form::Ask) || query.has_dataset_clause() ||
        (query.group && !memory_query_group(*query.group))) return false;
    if (!std::all_of(query.having.begin(), query.having.end(), memory_query_expression)) return false;
    const auto allowed = [](const auto& item) { return memory_query_expression(item.expression); };
    return std::all_of(query.aggregates.begin(), query.aggregates.end(), allowed) &&
           std::all_of(query.select_expressions.begin(), query.select_expressions.end(), allowed) &&
           std::all_of(query.group_expressions.begin(), query.group_expressions.end(), allowed) &&
           std::all_of(query.order.begin(), query.order.end(), allowed);
}

void memory_session(int argc, char** argv) {
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
    const bool reuse_small_ast = argc == 7 && std::string_view(argv[6]) == "--reuse-small-query-ast";
    if ((argc != 6 && !reuse_small_ast) || std::string_view(argv[2]) != "--address-space-mib" ||
        std::string_view(argv[4]) != "--timeout-ms")
#else
    if (argc != 6 || std::string_view(argv[2]) != "--address-space-mib" ||
        std::string_view(argv[4]) != "--timeout-ms")
#endif
        throw std::invalid_argument("memory-session requires --address-space-mib N --timeout-ms N");
    constexpr std::size_t mib = 1024 * 1024;
    const auto cap = number_option(argv[3], std::numeric_limits<std::size_t>::max() / mib,
                                   "invalid memory-session address-space limit");
    if (cap < 64) throw std::invalid_argument("memory-session address-space limit must be at least 64 MiB");
    const auto timeout = std::chrono::milliseconds(number_option(argv[5], 30000,
                                    "memory-session timeout must be 1..30000 ms"));
    limit_verification_address_space(cap);  // Linux only; never raises an inherited limit.
#if defined(__linux__) && defined(RLIMIT_AS)
    struct rlimit limits{};
    if (::getrlimit(RLIMIT_AS, &limits) != 0)
        throw std::runtime_error("cannot read memory-session address-space limit");
    triplebit::Store current;
    triplebit::detail::WorkerDeadline deadline;
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
    std::optional<triplebit::detail::VolatileQueryAstMemo> ast_memo;
    if (reuse_small_ast) ast_memo.emplace();
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
    // Test-only once per private worker, never compiled in production.
    bool ast_test_timeout_fired = false, ast_test_bad_alloc_fired = false;
#endif
#endif
    std::random_device random;
    std::ostringstream epoch;
    epoch << std::hex << std::setfill('0');
    for (int i = 0; i < 4; ++i) epoch << std::setw(8) << static_cast<std::uint32_t>(random());
    if (!epoch) throw std::runtime_error("memory-session epoch allocation failed");
    std::cout << "READY volatile-v1 " << epoch.str() << " " << limits.rlim_cur << '\n' << std::flush;
    if (!std::cout) throw std::runtime_error("memory-session startup response failed");
    std::uint64_t version = 0;
    for (;;) {
        // Do not allocate an unbounded std::getline header.
        std::array<char, 64> header{};
        std::size_t length = 0;
        for (;;) {
            const auto ch = std::cin.get();
            if (ch == std::char_traits<char>::eof()) {
#if defined(TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST) && defined(TRIPLEBIT_TEST_VOLATILE_QUERY_AST)
                if (length == 0 && std::cin.eof() && !std::cin.bad() && ast_memo) {
                    const auto m = ast_memo->counters();
                    std::cerr << "VOLATILE_AST_EXACT " << m.lookups << ' ' << m.hits << ' '
                              << m.parse_attempts << ' ' << m.admitted << ' ' << m.evicted << '\n';
                    return;
                }
#endif
                if (length == 0 && std::cin.eof() && !std::cin.bad()) return;
                throw std::runtime_error("truncated memory-session header");
            }
            if (ch == '\n') break;
            if (length == header.size()) throw std::runtime_error("memory-session header too long");
            header[length++] = static_cast<char>(ch);
        }
        if (length < 3 || header[1] != ' ' || (header[0] != 'Q' && header[0] != 'U'))
            throw std::runtime_error("invalid memory-session frame");
        const auto size = number_option(std::string_view(header.data() + 2, length - 2), mib,
                                        "invalid memory-session request size");
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
        // Do not retain a prior AST through a write or oversized frame allocation.
        if (ast_memo && (header[0] != 'Q' || size > ast_memo->max_key_bytes)) ast_memo->clear();
#endif
        // A body allocation failure is fatal: framing cannot safely continue.
        std::string body(size, '\0');
        if (!std::cin.read(body.data(), static_cast<std::streamsize>(body.size())))
            throw std::runtime_error("truncated memory-session body");
        std::string output;
        const char* media = "application/json";
        try {
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
            if (ast_memo && header[0] == 'Q') {
                // Cache work is inside the request deadline (including miss
                // stream creation). No extra time or result allowance.
                std::optional<triplebit::Query> parsed;
                std::stop_token prepared_stop;
                const auto until = std::chrono::steady_clock::now() + timeout;
                deadline.run(timeout, [&](std::stop_token stop) {
                    prepared_stop = stop;
                    const auto* query = ast_memo->lookup(body);
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
                    // Fixed synthetic diagnostic-only comments. A first successful
                    // execution admits the AST; the second exact lookup hits.
                    // Cancellation comes from the existing WorkerDeadline timer.
                    if (query && !ast_test_timeout_fired &&
                        body == "SELECT ?s WHERE { ?s <urn:p> <urn:o> } #ast-test-timeout\n") {
                        ast_test_timeout_fired = true;
                        std::mutex mutex;
                        std::condition_variable_any gate;
                        std::unique_lock lock(mutex);
                        gate.wait_until(lock, stop, until + std::chrono::seconds(2), [] { return false; });
                        if (!stop.stop_requested())
                            throw std::runtime_error("AST test deadline stop not observed");
                        throw std::runtime_error("query cancelled");
                    }
                    // Exception-path injection, not actual address-space exhaustion.
                    if (query && !ast_test_bad_alloc_fired &&
                        body == "SELECT ?s WHERE { ?s <urn:p> <urn:o> } #ast-test-bad-alloc\n") {
                        ast_test_bad_alloc_fired = true;
                        throw std::bad_alloc{};
                    }
#endif
                    if (!query) {
                        ast_memo->prepare(body);
                        std::istringstream request(std::move(body));
#ifdef TRIPLEBIT_TEST_VOLATILE_QUERY_AST
                        ast_memo->parsing();
#endif
                        parsed.emplace(triplebit::parse_query(request));
                        query = &*parsed;
                    }
                    // Exactly the same current Store, scope validation,
                    // execution, response bound and callback as legacy Q.
                    if (!memory_query_allowed(*query))
                        throw std::invalid_argument("memory-session supports default-graph SELECT and ASK");
                    const auto result = protocol_query(current, *query, 1, stop, [&](std::string_view part) {
                        if (part.size() > 16 * mib - output.size())
                            throw std::length_error("memory-session result exceeds 16 MiB");
                        output.append(part);
                    });
                    if (result.spill) throw std::logic_error("unexpected volatile query spill");
                    media = result.media;
                });
                if (prepared_stop.stop_requested() || std::chrono::steady_clock::now() >= until)
                    throw std::runtime_error("query timed out");
                // Transfer only a successful, bounded, admitted AST.
                if (parsed) ast_memo->accept(std::move(*parsed));
                if (prepared_stop.stop_requested() || std::chrono::steady_clock::now() >= until)
                    throw std::runtime_error("query timed out");
            } else {
#endif
            std::istringstream request(std::move(body));
            std::stop_token prepared_stop;
            const auto until = std::chrono::steady_clock::now() + timeout;
            if (header[0] == 'Q') {
                deadline.run(timeout, [&](std::stop_token stop) {
                    prepared_stop = stop;
                    const auto query = triplebit::parse_query(request);
                    if (!memory_query_allowed(query))
                        throw std::invalid_argument("memory-session supports default-graph SELECT and ASK");
                    const auto result = protocol_query(current, query, 1, stop, [&](std::string_view part) {
                        if (part.size() > 16 * mib - output.size())
                            throw std::length_error("memory-session result exceeds 16 MiB");
                        output.append(part);
                    });
                    if (result.spill) throw std::logic_error("unexpected volatile query spill");
                    media = result.media;
                });
                if (prepared_stop.stop_requested() || std::chrono::steady_clock::now() >= until)
                    throw std::runtime_error("query timed out");
            } else {
                // Prepare the complete response before publishing. Wait for
                // timer disarm and any in-flight cancellation before committing.
                std::optional<triplebit::experimental::MemorySession::Staged> staged;
                bool changed = false;
                deadline.run(timeout, [&](std::stop_token stop) {
                    prepared_stop = stop;
                    staged.emplace(triplebit::experimental::MemorySession::stage(current, request, stop));
                    const auto counts = staged->changes;
                    changed = counts.inserted || counts.deleted;
                    if (changed && version == std::numeric_limits<std::uint64_t>::max())
                        throw std::length_error("memory-session version exhausted");
                    output = "{\"deleted\":" + std::to_string(counts.deleted) +
                             ",\"inserted\":" + std::to_string(counts.inserted) + "}\n";
                }, "memory update timed out");
                if (prepared_stop.stop_requested() || std::chrono::steady_clock::now() >= until)
                    throw std::runtime_error("memory update timed out");
                // No further allocation or timeout check before publication.
                // A lost response is never safe to replay.
                if (changed) {
                    static_assert(std::is_nothrow_move_assignable_v<triplebit::Store>);
                    current = std::move(staged->store);
                    ++version;
                }
            }
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
            }
#endif
        } catch (const std::bad_alloc&) {
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
            if (ast_memo) ast_memo->clear();
#endif
            std::cout << "ERR " << version << " MEMORY_LIMIT 0\n" << std::flush;
            if (!std::cout) throw std::runtime_error("memory-session response failed");
            continue;
        } catch (const std::exception& error) {
#ifdef TRIPLEBIT_EXPERIMENTAL_VOLATILE_QUERY_AST
            if (ast_memo) ast_memo->clear();
#endif
            const auto message = std::string_view(error.what()).substr(0, 8192);
            std::cout << "ERR " << version << " REQUEST " << message.size() << '\n' << message << std::flush;
            if (!std::cout) throw std::runtime_error("memory-session response failed");
            continue;
        }
        std::cout << "OK " << version << ' ' << media << ' ' << output.size() << '\n' << output << std::flush;
        if (!std::cout) throw std::runtime_error("memory-session response failed");
    }
#endif
}

// Explicit, read-only RDFS membership profiles. The fixed query
// cannot consult other graphs or fetch external ontologies.
int subclass_membership(int argc, char** argv, bool domain_range = false, bool subproperty = false,
                        bool equivalent_class = false) {
    constexpr std::size_t mib = 1024 * 1024, row_limit = 10000, output_limit = mib;
    const std::string_view data = argv[3], schema = argv[4];
    const auto valid_name = [](std::string_view term) {
        if (term.size() < 3 || term.size() > 2048 || term.front() != '<' || term.back() != '>') return false;
        const auto iri = term.substr(1, term.size() - 2);
        return !triplebit::detail::iri_scheme(iri).empty() &&
               iri.find_first_of("<>\"{}|^`\\") == iri.npos &&
               std::none_of(iri.begin(), iri.end(), [](unsigned char c) { return c <= 32 || c == 127; });
    };
    if (!valid_name(data) || !valid_name(schema) || data == schema)
        throw std::invalid_argument("expected two distinct absolute named graph IRIs");
    std::size_t workspace = 0;
    std::chrono::milliseconds timeout{};
    std::optional<std::string_view> expected;
    for (int i = 5; i < argc; ++i) {
        const std::string_view flag = argv[i];
        if (++i == argc) throw std::invalid_argument("missing subclass membership option value");
        const std::string_view value = argv[i];
        if (flag == "--graph-memory-mib" && !workspace)
            workspace = mib * number_option(value, 64, "expected graph memory 1..64 MiB");
        else if (flag == "--timeout-ms" && !timeout.count())
            timeout = std::chrono::milliseconds(number_option(value, 30000, "expected timeout 1..30000 ms"));
        else if (flag == "--expect-version" && !expected && !value.empty() && value.size() <= 128 && !value.starts_with("--"))
            expected = value;
        else throw std::invalid_argument("invalid or duplicate subclass membership option");
    }
    if (!workspace || !timeout.count()) throw std::invalid_argument("subclass membership requires explicit workspace and deadline");

    const std::string dg(data), sg(schema);
    const std::string rdf = "<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>";
    const std::string sub = "<http://www.w3.org/2000/01/rdf-schema#subClassOf>";
    // Reject non-IRI subclass edges rather than following a path through a
    // blank-node expression or ignoring a malformed schema edge silently.
    const std::string domain = "<http://www.w3.org/2000/01/rdf-schema#domain>";
    const std::string range = "<http://www.w3.org/2000/01/rdf-schema#range>";
    const std::string subprop = "<http://www.w3.org/2000/01/rdf-schema#subPropertyOf>";
    const std::string equivalent = "<http://www.w3.org/2002/07/owl#equivalentClass>";
    const auto validate = equivalent_class
        ? "ASK { GRAPH " + sg + " { VALUES ?rule { " + sub + " " + equivalent +
            " } ?a ?rule ?b } FILTER(!isIRI(?a) || !isIRI(?b)) }"
        : domain_range
        ? "ASK { GRAPH " + sg + " { VALUES ?rule { " + sub + " " + domain + " " + range +
            (subproperty ? " " + subprop : "") + " } ?a ?rule ?b } FILTER(!isIRI(?a) || !isIRI(?b)) }"
        : "ASK { GRAPH " + sg + " { ?a " + sub + " ?b } FILTER(!isIRI(?a) || !isIRI(?b)) }";
    // Domain/range rules apply to explicit property statements only. They
    // supply additional direct classes, then the same subclass closure runs.
    // The separate subproperty profile also follows positive property paths
    // to inherited domain/range declarations. No schema entailment, OWL,
    // inferred property triples, or stored inference.
    const auto direct_types = [&](const std::string& cls) {
        const auto explicit_types = "GRAPH " + dg + " { ?entity " + rdf + " " + cls + " }";
        if (!domain_range) return explicit_types;
        const auto declarations = [&](const std::string& rule) {
            const auto direct = "GRAPH " + sg + " { ?property " + rule + " " + cls + " }";
            if (!subproperty) return direct;
            return "{ { " + direct + " } UNION { GRAPH " + sg + " { ?property " + subprop +
                "+ ?ancestor . ?ancestor " + rule + " " + cls + " } } }";
        };
        return "{ { " + explicit_types + " } UNION { GRAPH " + dg +
            " { ?entity ?property ?object } " + declarations(domain) +
            " } UNION { GRAPH " + dg + " { ?subject ?property ?entity } " + declarations(range) + " } }";
    };
    // The independent OWL named-class slice uses an explicit symmetric
    // equivalence edge and the directed subclass edge in one positive
    // closure. Anonymous OWL expressions and other rules are out of scope.
    const std::string class_path = equivalent_class
        ? "(" + sub + "|" + equivalent + "|^" + equivalent + ")+" : sub + "+";
    const auto query = "SELECT DISTINCT ?entity ?class WHERE { { " + direct_types("?class") +
        " FILTER(isIRI(?entity) && isIRI(?class)) } UNION { " + direct_types("?direct") +
        " GRAPH " + sg + " { ?direct " + class_path +
        " ?class } FILTER(isIRI(?entity) && isIRI(?direct) && isIRI(?class)) } } ORDER BY ?entity ?class";
    std::ostringstream output;
    with_deadline(timeout, [&](std::stop_token stop) {
        auto [dataset, version] = triplebit::DatasetStore::open_versioned_disk_query_scope(
            argv[2], {data, schema}, false, workspace, expected, stop);
        bool has_data = false, has_schema = false;
        dataset.visit_graphs([&](std::string_view name, const triplebit::Store&) {
            has_data = has_data || name == data;
            has_schema = has_schema || name == schema;
        });
        if (!has_data || !has_schema) throw std::invalid_argument("both selected graphs must be registered");
        std::istringstream validation(validate);
        if (dataset.ask(triplebit::parse_query(validation), 1, stop))
            throw std::invalid_argument(equivalent_class ? "equivalent-class/subclass schema contains a non-IRI edge" :
                                        subproperty ? "domain/range/subclass/subproperty schema contains a non-IRI edge" :
                                        domain_range ? "domain/range/subclass schema contains a non-IRI edge" :
                                        "subclass schema contains a non-IRI edge");
        std::istringstream request(query);
        output << "{\"version\":";
        json_string(output, version);
        output << ",\"data_graph\":";
        json_string(output, data);
        output << ",\"schema_graph\":";
        json_string(output, schema);
        if (equivalent_class) output << ",\"profile\":\"equivalent_class_subclass\"";
        else if (subproperty) output << ",\"profile\":\"subproperty_domain_range_subclass\"";
        else if (domain_range) output << ",\"profile\":\"domain_range_subclass\"";
        output << ",\"pairs\":[";
        std::size_t rows = 0;
        dataset.select(triplebit::parse_query(request), [&](const triplebit::Store::Row& row) {
            if (rows == row_limit) throw std::length_error("subclass membership exceeds 10000 pairs");
            if (row.size() != 2 || triplebit::detail::rdf_value(row[0]).kind != triplebit::detail::RdfKind::Iri ||
                triplebit::detail::rdf_value(row[1]).kind != triplebit::detail::RdfKind::Iri)
                throw std::runtime_error("invalid subclass membership pair");
            if (rows++) output << ',';
            output << "{\"entity\":";
            json_string(output, row[0]);
            output << ",\"class\":";
            json_string(output, row[1]);
            output << '}';
            if (output.tellp() > static_cast<std::streamoff>(output_limit - 3))
                throw std::length_error("subclass membership exceeds 1 MiB output");
        }, 1, stop);
        output << "]}\n";
    }, "subclass membership timed out");
    // No result is exposed on validation, cancellation or budget failure.
    std::cout << output.str() << std::flush;
    if (!std::cout) throw std::runtime_error("output write failed");
    return 0;
}

// Bulk export is not the interactive query protocol: the HTTP parent
// verifies and freezes the complete bounded stdout spool before a response.
// Inspect parsed scopes, including EXISTS expression patterns, not text.
bool bulk_tsv_select_scope(const triplebit::Query&, std::size_t);
bool bulk_tsv_group_scope(const triplebit::Query::Group&, std::size_t);

bool bulk_tsv_expression_scope(const triplebit::Query::Expression& expression, std::size_t depth) {
    if (depth >= 128) return false;
    if (expression.pattern && !bulk_tsv_group_scope(*expression.pattern, depth + 1)) return false;
    return std::all_of(expression.args.begin(), expression.args.end(), [&](const auto& child) {
        return bulk_tsv_expression_scope(child, depth + 1);
    });
}

bool bulk_tsv_group_scope(const triplebit::Query::Group& group, std::size_t depth) {
    if (depth >= 128) return false;
    using Kind = triplebit::Query::Step::Kind;
    for (const auto& step : group.steps) {
        switch (step.kind) {
        case Kind::Triple: case Kind::Group: case Kind::Optional: case Kind::Union:
        case Kind::Minus: case Kind::Values: case Kind::Bind: case Kind::Subquery: break;
        case Kind::Graph: default: return false;
        }
        if (step.group && !bulk_tsv_group_scope(*step.group, depth + 1)) return false;
        if (step.subquery && !bulk_tsv_select_scope(*step.subquery, depth + 1)) return false;
        if (!bulk_tsv_expression_scope(step.assignment, depth + 1)) return false;
        for (const auto& branch : step.branches)
            if (!branch || !bulk_tsv_group_scope(*branch, depth + 1)) return false;
    }
    return std::all_of(group.filters.begin(), group.filters.end(), [&](const auto& expression) {
        return bulk_tsv_expression_scope(expression, depth + 1);
    });
}

bool bulk_tsv_select_scope(const triplebit::Query& query, std::size_t depth) {
    if (depth >= 128 || query.form != triplebit::Query::Form::Select ||
        query.has_dataset_clause() || !query.construct_template.empty() || !query.describe_iris.empty() ||
        (query.group && !bulk_tsv_group_scope(*query.group, depth + 1))) return false;
    const auto expression = [&](const auto& item) {
        return bulk_tsv_expression_scope(item.expression, depth + 1);
    };
    return std::all_of(query.order.begin(), query.order.end(), expression) &&
        std::all_of(query.aggregates.begin(), query.aggregates.end(), expression) &&
        std::all_of(query.select_expressions.begin(), query.select_expressions.end(), expression) &&
        std::all_of(query.group_expressions.begin(), query.group_expressions.end(), expression) &&
        std::all_of(query.having.begin(), query.having.end(), [&](const auto& item) {
            return bulk_tsv_expression_scope(item, depth + 1);
        });
}

int bulk_tsv_query(const char* directory, const QueryOptions& options) {
    constexpr std::size_t request_limit = 64 * 1024;
    if (!options.read_graph || !options.read_version || !options.graph_workspace ||
        !options.timeout.count() || options.memory || options.output) return 2;
    const auto graph = *options.read_graph;
    if (!graph.empty() && (graph.size() < 3 || graph.front() != '<' || graph.back() != '>' ||
        triplebit::detail::iri_scheme(graph.substr(1, graph.size() - 2)).empty())) return 2;
    std::string input(request_limit + 1, '\0');
    std::cin.read(input.data(), static_cast<std::streamsize>(input.size()));
    if (std::cin.bad() || static_cast<std::size_t>(std::cin.gcount()) > request_limit) return 2;
    input.resize(static_cast<std::size_t>(std::cin.gcount()));
    triplebit::Query query;
    try {
        std::istringstream request(std::move(input));
        query = triplebit::parse_query(request);
    } catch (const std::exception&) { return 2; }
    if (!bulk_tsv_select_scope(query, 0)) return 2;
    try {
        with_deadline(options.timeout, [&](std::stop_token stop) {
            // Check requested catalog and open one selected physical graph
            // under the same reader pin. No named graph resolver exists.
            auto [selected, version] = triplebit::DatasetStore::open_versioned_disk_graph(
                directory, graph, options.graph_workspace, options.read_version, stop);
            if (version != *options.read_version)
                throw triplebit::StaleDatasetVersion("fixed catalog version is stale");
            print_tsv(triplebit::Dataset(std::move(selected)), query, 1, stop, std::cout);
            std::cout.flush();
            if (!std::cout) throw std::runtime_error("output write failed");
        });
    } catch (const triplebit::StaleDatasetVersion&) { return 4; }
    catch (const std::exception& error) {
        const std::string_view message(error.what());
        if (message == "query timed out" || message == "query cancelled") return 6;
        if (message == "unknown scoped graph") return 7;
        if (message == "committed WAL exceeds disk query budget; increase the budget or checkpoint" ||
            message == "disk query memory budget exceeded" ||
            message == "disk query memory budget exceeded by join state" ||
            message == "disk query memory budget exceeded by projection" ||
            message == "query algebra memory budget exceeded" ||
            message == "query algebra memory budget exceeded by cursors") return 8;
        // A late failure can have written partial stdout. The parent must
        // discard the entire spool even if the bytes happen to look valid.
        return 1;
    }
    return 0;
}

int bound_graph_query(const char* directory, std::string_view name, const QueryOptions& options) {
    constexpr std::size_t request_limit = 64 * 1024, result_limit = 1024 * 1024;
    if (!options.graph_workspace || !options.timeout.count() ||
        triplebit::detail::iri_scheme(name).empty() ||
        name.find_first_of("<>\"{}|^`\\") != name.npos ||
        std::any_of(name.begin(), name.end(), [](unsigned char ch) { return ch <= 32 || ch == 127; }))
        throw std::invalid_argument("expected a named graph, read workspace and deadline");

    std::string input(request_limit + 1, '\0');
    std::cin.read(input.data(), static_cast<std::streamsize>(input.size()));
    if (std::cin.bad() || static_cast<std::size_t>(std::cin.gcount()) > request_limit) return 2;
    input.resize(static_cast<std::size_t>(std::cin.gcount()));
    std::istringstream request(std::move(input));
    triplebit::Query query;
    try {
        query = triplebit::parse_query(request);
    } catch (const std::exception&) {
        return 2;
    }
    using Form = triplebit::Query::Form;
    if ((query.form != Form::Select && query.form != Form::Ask) || query.has_dataset_clause()) return 2;

    std::string output;
    const char* media = nullptr;
    bool oversized = false;
    try {
        const auto graph = "<" + std::string(name) + ">";
        with_deadline(options.timeout, [&](std::stop_token stop) {
            // A single physical Store is the entire query dataset. It has
            // no named sources or directory through which to open another graph.
            auto selected = triplebit::DatasetStore::open_versioned_disk_graph(
                directory, graph, options.graph_workspace, std::nullopt, stop).first;
            media = protocol_query(selected, query, 1, stop, [&](std::string_view part) {
                if (part.size() > result_limit - output.size()) {
                    oversized = true;
                    throw std::length_error("bound graph query result exceeds 1 MiB");
                }
                output.append(part);
            }).media;
        });
    } catch (const std::exception& error) {
        if (oversized) return 5;
        if (std::string_view(error.what()) == "query timed out") return 6;
        throw;
    }
    std::cout << media << '\n' << output;
    std::cout.flush();
    if (!std::cout) throw std::runtime_error("output write failed");
    return 0;
}

triplebit::Query export_triples() {
    triplebit::Query triples;
    triples.projection = {"s", "p", "o"};
    triples.patterns.push_back({{true, "s"}, {true, "p"}, {true, "o"}});
    return triples;
}

int append_ground_graph(const char* directory, std::string_view name, std::size_t workspace,
                        std::optional<std::string_view> expected, bool preview, bool with_receipt) {
    constexpr std::size_t request_limit = 64 * 1024, canonical_limit = 256 * 1024;
    constexpr int invalid_batch = 2;
    if (!workspace || name.size() > 2048 || triplebit::detail::iri_scheme(name).empty() ||
        name.find_first_of("<>\"{}|^`\\") != name.npos ||
        std::any_of(name.begin(), name.end(), [](unsigned char ch) { return ch <= 32 || ch == 127; }))
        throw std::invalid_argument("expected an absolute named graph IRI and a bounded write workspace");

    std::string input(request_limit + 1, '\0');
    std::cin.read(input.data(), static_cast<std::streamsize>(input.size()));
    if (std::cin.bad() || static_cast<std::size_t>(std::cin.gcount()) > request_limit) return invalid_batch;
    input.resize(static_cast<std::size_t>(std::cin.gcount()));

    // Parse the complete data-only batch before opening a write transaction.
    // A retry of ground RDF edits is a set insertion, without new blank identities.
    std::string canonical;
    std::uint64_t unique = 0;
    try {
        std::istringstream pending(std::move(input));
        const auto batch = triplebit::Store::build(pending);
        batch.select(export_triples(), [&](const auto& row) {
            if (row[0].starts_with("_:") || row[2].starts_with("_:"))
                throw std::invalid_argument("blank nodes are not allowed in ground append");
            const auto length = row[0].size() + row[1].size() + row[2].size() + 5;
            if (length > canonical_limit - canonical.size())
                throw std::length_error("normalized ground batch exceeds its workspace");
            canonical.append(row[0]).append(" ").append(row[1]).append(" ").append(row[2]).append(" .\n");
            ++unique;
        });
    } catch (const std::exception&) {
        return invalid_batch;
    }
    std::istringstream triples(std::move(canonical));
    auto transaction = expected
        ? triplebit::DatasetStore::begin_graph_edits_at(directory, *expected, workspace)
        : triplebit::DatasetStore::begin_graph_edits(directory, workspace);
    // apply checks that the graph is registered in this transaction's pinned
    // HEAD; the commit compares the graph identity and WAL chain before publishing.
    const auto inserted = transaction.apply("<" + std::string(name) + ">", triples, triplebit::Store::Edit::Insert);
    if (preview) {
        transaction.rollback();
        if (inserted > unique) throw std::logic_error("inconsistent append preview count");
        std::cout << "{\"status\":\"preview\",\"version\":";
        json_string(std::cout, *expected);
        std::cout << ",\"graph\":";
        json_string(std::cout, name);
        std::cout << ",\"would_insert\":" << inserted << ",\"already_present\":" << unique - inserted
                  << ",\"unique_input\":" << unique << "}\n";
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("could not write append preview");
        return 0;
    }
    if (with_receipt) {
        const auto receipt = transaction.commit_with_receipt();
        std::cout << "{\"status\":\"committed\",\"graph\":";
        json_string(std::cout, name);
        std::cout << ",\"previous_version\":";
        json_string(std::cout, receipt.previous_version);
        std::cout << ",\"committed_version\":";
        json_string(std::cout, receipt.committed_version);
        std::cout << ",\"inserted\":" << receipt.changes.inserted << "}\n";
    } else {
        const auto result = transaction.commit();
        std::cout << result.inserted << '\n';
    }
    std::cout.flush();
    if (!std::cout) throw std::runtime_error("write result unavailable after commit");
    return 0;
}

// The recorded path is intentionally separate from the older transient
// --with-receipt response. Read at most one byte past the raw API cap.
int append_recorded_ground_graph(const char* directory, std::string_view name, std::size_t workspace,
                                 std::string_view expected, std::string_view request_id,
                                 std::chrono::milliseconds timeout, std::uint64_t reserve,
                                 std::size_t address_space_mib) {
    if (name.empty() || name.size() > 2048 || triplebit::detail::iri_scheme(name).empty() ||
        name.find_first_of("<>\"{}|^`\\") != name.npos ||
        std::any_of(name.begin(), name.end(), [](unsigned char ch) { return ch <= 32 || ch == 127; }))
        throw std::invalid_argument("expected an absolute named graph IRI");
    if (address_space_mib) limit_verification_address_space(address_space_mib);
    constexpr std::size_t limit = 64 * 1024;
    std::string input(limit + 1, '\0');
    std::cin.read(input.data(), static_cast<std::streamsize>(input.size()));
    if (std::cin.bad() || (!std::cin.eof() && std::cin.fail()) ||
        static_cast<std::size_t>(std::cin.gcount()) > limit || std::cin.gcount() == 0) {
        std::cerr << "recorded ground append refused: invalid batch\n";
        return 2;
    }
    input.resize(static_cast<std::size_t>(std::cin.gcount()));
    try {
        const auto saved = triplebit::DatasetStore::append_ground_recorded_at(
            directory, input, "<" + std::string(name) + ">", request_id, expected,
            workspace, timeout, reserve);
        json_write_receipt(std::cout, request_id, saved);
        std::cout << '\n';
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("recorded append output unavailable; check the write receipt");
        return 0;
    } catch (const triplebit::RecordedGroundAppendInvalid&) {
        std::cerr << "recorded ground append refused: invalid batch\n";
        return 2;
    } catch (const triplebit::RecordedStorageReserve&) {
        std::cerr << "recorded ground append refused: storage reserve reached\n";
        return 5;
    } catch (const triplebit::RecordedStorageProbeUnavailable&) {
        std::cerr << "recorded ground append refused: storage probe unavailable\n";
        return 6;
    } catch (const triplebit::RecordedWriteIdConflict&) {
        std::cerr << "recorded ground append refused: request ID conflict\n";
        return 7;
    } catch (const triplebit::RecordedAppendGraphUnavailable&) {
        std::cerr << "recorded ground append refused: graph unavailable\n";
        return 8;
    } catch (const triplebit::RecordedReceiptCapacity&) {
        std::cerr << "recorded ground append refused: receipt capacity reached\n";
        return 9;
    }
}

void export_dataset_graph(std::string_view name, const triplebit::Store& graph,
                          std::string_view format, std::ostream& out, std::stop_token stop = {}) {
    if (format == "turtle" && !name.empty()) return;
    const bool block = format == "trig" && !name.empty();
    if (block) out << name << " {\n";
    graph.select_parallel(export_triples(), [&](const auto& row) {
        if (format == "nquads" && !name.empty())
            out << row[0] << ' ' << row[1] << ' ' << row[2] << ' ' << name << " .\n";
        else write_rdf_triple(out, row);
        if (!out) throw std::runtime_error("output write failed");
    }, 1, stop);
    if (block) out << "}\n";
}

void export_dataset(const triplebit::Dataset& dataset, std::string_view format, std::ostream& out) {
    // Capture graph names and data in the same committed generation.
    dataset.visit_graphs([&](std::string_view name, const triplebit::Store& graph) {
        export_dataset_graph(name, graph, format, out);
    });
}

using triplebit::detail::write_export;

void backup_export(int argc, char** argv) {
    std::optional<std::string_view> output;
    if (argc >= 6 && std::string_view(argv[argc - 2]) == "--output") {
        output = argv[argc - 1];
        if (output->empty() || output->starts_with("--"))
            throw std::invalid_argument("expected an export file path after --output");
        argc -= 2;
    }
    const auto [name, expected] = graph_maintenance_scope(argc, argv, true);
    write_export(argv[2], output, [&](std::ostream& out) {
        const auto graph = triplebit::DatasetStore::open_backup_graph(argv[2], name, expected);
        graph.select(export_triples(), [&](const auto& row) { write_rdf_triple(out, row); });
    });
}

struct BackupComparisonOptions {
    std::optional<std::string_view> archive_id, version, graph;
    std::size_t workspace = 0, sample_limit = 0;
};

BackupComparisonOptions backup_comparison_options(int argc, char** argv, bool require_graph) {
    BackupComparisonOptions options;
    auto& [archive_id, version, graph, workspace, sample_limit] = options;
    const std::string_view command = argv[1];
    for (int i = 4; i + 1 < argc; i += 2) {
        const std::string_view option = argv[i], value = argv[i + 1];
        if (option == "--expect-archive-id" && !archive_id && !value.empty() && !value.starts_with("--"))
            archive_id = value;
        else if (option == "--expect-version" && !version && !value.empty() && !value.starts_with("--"))
            version = value;
        else if (option == "--graph" && !graph) {
            if (value == "DEFAULT") graph = std::string_view{};
            else if (triplebit::detail::rdf_value(value).kind == triplebit::detail::RdfKind::Iri) graph = value;
            else throw std::invalid_argument("expected DEFAULT or a named comparison graph IRI");
        } else if (require_graph && option == "--sample-limit" && !sample_limit) {
            sample_limit = number_option(value, 20, "expected --sample-limit between 1 and 20");
        } else if (option == "--graph-memory-mib" && !workspace) {
            constexpr auto mib = std::size_t{1024 * 1024};
            workspace = mib * number_option(value, std::numeric_limits<std::size_t>::max() / mib,
                                           "expected a positive --graph-memory-mib value");
        } else throw std::invalid_argument("invalid or duplicate " + std::string(command) + " option");
    }
    if (argc < 8 || (argc - 4) % 2 != 0 || !archive_id || !version)
        throw std::invalid_argument(std::string(command) + " requires --expect-archive-id and --expect-version");

    if (require_graph && !graph)
        throw std::invalid_argument(std::string(command) + " requires --graph DEFAULT or a named graph IRI");
    return options;
}

int compare_backup_counts(int argc, char** argv) {
    const auto options = backup_comparison_options(argc, argv, false);
    const auto& [archive_id, version, graph, workspace, unused_sample_limit] = options;
    using triplebit::DatasetStore;
    std::vector<DatasetStore::GraphInfo> archived, live;
    if (graph) {
        // Each native call checks its own requested pin before opening the
        // selected graph. Both operands must contain it, including empty graphs.
        const auto view = DatasetStore::open_backup_graph(argv[2], *graph, archive_id);
        auto compared = DatasetStore::info_graph(argv[3], *graph, version, workspace);
        archived.push_back({compared.graph.name, view.size(), 0});
        live.push_back(std::move(compared.graph));
    } else {
        archived = DatasetStore::verify_backup_inventory(argv[2], archive_id).graphs;
        live = DatasetStore::info_versioned(argv[3], version, workspace).graphs;
    }
    struct Counts {
        std::optional<std::uint64_t> archive, dataset;
    };
    std::map<std::string_view, Counts> by_name;
    for (const auto& g : archived) by_name[g.name].archive = g.triples;
    for (const auto& g : live) by_name[g.name].dataset = g.triples;
    const bool matches = std::ranges::none_of(by_name, [](const auto& row) {
        return row.second.archive != row.second.dataset;
    });
    std::cout << "{\"status\":\"" << (matches ? "match" : "mismatch")
              << "\",\"check\":\"graph_triple_counts\",\"archive_id\":";
    json_string(std::cout, *archive_id);
    std::cout << ",\"dataset_version\":";
    json_string(std::cout, *version);
    if (graph) {
        std::cout << ",\"scope\":\"single_graph\",\"graph\":";
        json_graph_name(std::cout, live.front().name);
    }
    std::cout << ",\"differences\":[";
    const auto print_count = [](std::optional<std::uint64_t> value) {
        if (value) std::cout << *value;
        else std::cout << "null";
    };
    bool first = true;
    for (const auto& [name, counts] : by_name) {
        if (counts.archive == counts.dataset) continue;
        if (!first) std::cout << ',';
        first = false;
        std::cout << "{\"graph\":";
        json_graph_name(std::cout, name);
        std::cout << ",\"archive_triples\":";
        print_count(counts.archive);
        std::cout << ",\"dataset_triples\":";
        print_count(counts.dataset);
        std::cout << '}';
    }
    std::cout << "]}\n" << std::flush;
    if (!std::cout) throw std::runtime_error("output write failed");
    return matches ? 0 : 1;
}

int compare_backup_graph(int argc, char** argv) {
    const auto [archive_id, version, graph, workspace, sample_limit] = backup_comparison_options(argc, argv, true);
    using triplebit::DatasetStore;
    using Triple = std::array<std::string, 3>;
    constexpr std::size_t max_triples = 100'000, max_bytes = 16 * 1024 * 1024;
    const auto read = [&](const triplebit::Store& view) {
        if (view.size() > max_triples) throw std::length_error("graph comparison exceeds 100000 triples per input");
        std::vector<Triple> triples;
        triples.reserve(static_cast<std::size_t>(view.size()));
        std::size_t bytes = 0;
        view.select(export_triples(), [&](const auto& row) {
            if (triples.size() == max_triples)
                throw std::length_error("graph comparison exceeds 100000 triples per input");
            Triple triple;
            for (std::size_t i = 0; i < triple.size(); ++i) {
                if (row[i].starts_with("_:"))
                    throw std::invalid_argument("exact graph comparison does not support blank nodes");
                if (row[i].size() > max_bytes - bytes)
                    throw std::length_error("graph comparison exceeds 16 MiB of term text per input");
                auto canonical = triplebit::detail::canonical_term(row[i]);
                const std::string_view term = canonical ? std::string_view(*canonical) : row[i];
                if (term.size() > max_bytes - bytes)
                    throw std::length_error("graph comparison exceeds 16 MiB of term text per input");
                bytes += term.size();
                triple[i].assign(term);
            }
            triples.push_back(std::move(triple));
        });
        std::ranges::sort(triples);
        triples.erase(std::unique(triples.begin(), triples.end()), triples.end());
        return triples;
    };
    const auto archived = read(DatasetStore::open_backup_graph(argv[2], *graph, archive_id));
    const auto live = read(DatasetStore::open_graph(argv[3], *graph, workspace, version));
    struct Difference {
        std::size_t count = 0, bytes = 0;
        std::vector<const Triple*> examples;
        void record(const Triple& triple, std::size_t limit) {
            ++count;
            // Sample a sorted prefix, not an arbitrary subset. Stop retaining
            // once either cap is hit, while still counting every difference.
            if (examples.size() == limit || count != examples.size() + 1) return;
            constexpr std::size_t cap = 16 * 1024;
            const auto size = triple[0].size() + triple[1].size() + triple[2].size();
            if (size > cap - bytes) return;
            examples.push_back(&triple);
            bytes += size;
        }
    } archive_only, dataset_only;
    std::size_t a = 0, b = 0;
    while (a < archived.size() && b < live.size()) {
        if (archived[a] < live[b]) archive_only.record(archived[a++], sample_limit);
        else if (live[b] < archived[a]) dataset_only.record(live[b++], sample_limit);
        else { ++a; ++b; }
    }
    while (a < archived.size()) archive_only.record(archived[a++], sample_limit);
    while (b < live.size()) dataset_only.record(live[b++], sample_limit);
    const bool matches = archive_only.count == 0 && dataset_only.count == 0;
    std::cout << "{\"status\":\"" << (matches ? "match" : "mismatch")
              << "\",\"check\":\"ground_rdf_triples\",\"archive_id\":";
    json_string(std::cout, *archive_id);
    std::cout << ",\"dataset_version\":";
    json_string(std::cout, *version);
    std::cout << ",\"scope\":\"single_graph\",\"graph\":";
    json_graph_name(std::cout, *graph);
    std::cout << ",\"archive_only\":" << archive_only.count << ",\"dataset_only\":" << dataset_only.count;
    if (sample_limit) {
        const auto write_samples = [&](const Difference& diff) {
            std::cout << "{\"truncated\":" << (diff.count > diff.examples.size() ? "true" : "false")
                      << ",\"triples\":[";
            for (std::size_t i = 0; i < diff.examples.size(); ++i) {
                if (i) std::cout << ',';
                std::cout << '[';
                const auto& triple = *diff.examples[i];
                for (std::size_t k = 0; k < triple.size(); ++k) {
                    if (k) std::cout << ',';
                    json_string(std::cout, triple[k]);
                }
                std::cout << ']';
            }
            std::cout << "]}";
        };
        std::cout << ",\"samples\":{\"archive_only\":";
        write_samples(archive_only);
        std::cout << ",\"dataset_only\":";
        write_samples(dataset_only);
        std::cout << '}';
    }
    std::cout << "}\n" << std::flush;
    if (!std::cout) throw std::runtime_error("output write failed");
    return matches ? 0 : 1;
}

void dataset_export(int argc, char** argv) {
    const std::string_view format = argv[3];
    if (format != "turtle" && format != "nquads" && format != "trig")
        throw std::invalid_argument("expected turtle, nquads or trig");
    std::optional<std::string> graph, output;
    std::optional<std::string_view> expected;
    std::size_t workspace = 0;
    bool sequential = false;
    std::chrono::milliseconds timeout{};
    for (int i = 4; i < argc; ++i) {
        const std::string_view option = argv[i];
        if (option == "--sequential-graphs") {
            if (sequential) throw std::invalid_argument("duplicate --sequential-graphs");
            sequential = true;
            continue;
        }
        if (i + 1 == argc) throw std::invalid_argument("missing dataset export option value");
        const std::string_view value = argv[++i];
        if (option == "--timeout-ms" && timeout.count() == 0) {
            using namespace std::chrono;
            constexpr auto maximum = duration_cast<milliseconds>(steady_clock::duration::max() / 2).count();
            timeout = milliseconds(number_option(value, maximum, "expected a positive --timeout-ms value"));
        } else if (option == "--graph" && !graph && format == "turtle") {
            if (value == "DEFAULT") {
                graph.emplace();
                continue;
            }
            if (triplebit::detail::iri_scheme(value).empty() ||
                value.find_first_of("<>\"{}|^`\\") != value.npos ||
                std::any_of(value.begin(), value.end(), [](unsigned char ch) { return ch <= 32 || ch == 127; }))
                throw std::invalid_argument("expected --graph DEFAULT or an absolute-IRI without angle brackets");
            graph = "<" + std::string(value) + ">";
        } else if (option == "--expect-version" && !expected && !value.empty()) {
            expected = value;
        } else if (option == "--output" && !output && !value.empty() && !value.starts_with("--")) {
            output = value;
        } else if (option == "--graph-memory-mib" && workspace == 0) {
            constexpr std::size_t mib = 1024 * 1024;
            workspace = mib * number_option(value, std::numeric_limits<std::size_t>::max() / mib,
                "expected a positive --graph-memory-mib value");
        } else {
            throw std::invalid_argument("unexpected or duplicate dataset export option " + std::string(option));
        }
    }
    if (expected && format == "turtle" && !graph)
        throw std::invalid_argument("--expect-version requires an explicit --graph on a Turtle export");
    if (sequential && (format == "turtle" || graph || !expected || !workspace || !output))
        throw std::invalid_argument("--sequential-graphs requires N-Quads or TriG, --expect-version, "
                                    "--graph-memory-mib and --output");
    if (timeout.count() && !sequential)
        throw std::invalid_argument("export --timeout-ms requires --sequential-graphs");
    if (sequential) {
        with_deadline(timeout, [&](std::stop_token stop) {
            write_export(argv[2], output, [&](std::ostream& out) {
                triplebit::DatasetStore::visit_versioned_disk_graphs(argv[2], workspace, *expected,
                    [&](std::string_view name, const triplebit::Store& view) {
                        export_dataset_graph(name, view, format, out, stop);
                        if (!out) throw std::runtime_error("output write failed");
                    }, stop);
            }, stop);
        });
        return;
    }
    write_export(argv[2], output, [&](std::ostream& out) {
        if (graph) {
            // Compare and acquire under one reader pin, before emitting RDF.
            triplebit::DatasetStore::open_graph(argv[2], *graph, workspace, expected)
                .select(export_triples(), [&](const auto& row) { write_rdf_triple(out, row); });
        } else {
            // Acquire every graph from a single, possibly explicitly reviewed catalog.
            const auto view = workspace ? triplebit::DatasetStore::open_versioned_disk(argv[2], workspace, expected).first
                : expected ? triplebit::DatasetStore::open_at(argv[2], *expected)
                           : triplebit::DatasetStore::open(argv[2]);
            export_dataset(view, format, out);
        }
    });
}

struct ProtocolDataset {
    std::vector<std::string> defaults, named;

    explicit ProtocolDataset(std::istream& input) {
        constexpr std::size_t max_graphs = 16, max_iri_bytes = 2048;
        const auto malformed = [] { return std::invalid_argument("invalid protocol dataset frame"); };
        std::string line;
        if (!std::getline(input, line) || line.size() > 8) throw malformed();
        std::istringstream counts(line);
        std::size_t n_default, n_named;
        char extra;
        if (!(counts >> n_default >> n_named) || counts >> extra ||
            n_default > max_graphs || n_named > max_graphs ||
            n_default + n_named == 0 || n_default + n_named > max_graphs)
            throw malformed();
        const auto read_names = [&](std::size_t n, std::vector<std::string>& names) {
            for (std::size_t i = 0; i < n; ++i) {
                if (!std::getline(input, line) || line.size() > max_iri_bytes ||
                    triplebit::detail::iri_scheme(line).empty() ||
                    line.find_first_of("<>\"{}|^\x60\\") != std::string::npos ||
                    std::any_of(line.begin(), line.end(), [](unsigned char c) { return c <= 32 || c == 127; }))
                    throw malformed();
                const auto name = "<" + line + ">";
                if (std::find(names.begin(), names.end(), name) == names.end()) names.push_back(name);
            }
        };
        read_names(n_default, defaults);
        read_names(n_named, named);
    }

    void apply(triplebit::Query& query) && {
        // The caller has already opened these exact registered sources under one
        // catalog pin. SPARQL 1.1 Protocol 2.1.4: replace both textual clauses.
        query.from_graphs = std::move(defaults);
        query.from_named = std::move(named);
    }
};

struct NamedReadScope {
    bool include_default = false;
    std::vector<std::string_view> named;
};

// One flat UNION can be evaluated by the ordinary algebra on a pinned
// collection of required graphs. Do not infer a graph from variable
// bindings, filters, nested algebra, or a branch's apparent emptiness.
std::optional<NamedReadScope> scoped_flat_union(const triplebit::Query::Group& outer) {
    using Query = triplebit::Query;
    using Kind = Query::Step::Kind;
    NamedReadScope result;
    bool saw_union = false;
    const auto clean = [](const Query::Group& group) {
        return !group.has_anonymous && group.filters.empty() && !group.steps.empty();
    };
    const auto plain = [](const Query::Step& step) {
        return step.kind == Kind::Triple && !step.has_path();
    };
    const auto flat = [&](const Query::Group& group) {
        return clean(group) && std::all_of(group.steps.begin(), group.steps.end(), plain);
    };
    const auto admit_union = [&](const Query::Step& step) {
        if (saw_union || step.kind != Kind::Union || step.branches.size() < 2 ||
            step.branches.size() > 16) return false;
        saw_union = true;
        return true;
    };
    const auto graph = [&](const Query::Step& step, bool allow_union) {
        if (step.kind != Kind::Graph || step.graph.variable || !step.group || !clean(*step.group))
            return false;
        const std::string_view name = step.graph.text;
        if (name.size() < 3 || name.front() != '<' || name.back() != '>' ||
            triplebit::detail::iri_scheme(name.substr(1, name.size() - 2)).empty()) return false;
        for (const auto& child : step.group->steps) {
            if (plain(child)) continue;
            if (!allow_union || !admit_union(child)) return false;
            for (const auto& branch : child.branches)
                if (!branch || !flat(*branch)) return false;
        }
        if (std::find(result.named.begin(), result.named.end(), name) == result.named.end()) {
            if (result.named.size() == 16) return false;
            result.named.push_back(name);
        }
        return true;
    };
    const auto branch = [&](const Query::Group& group) {
        if (!clean(group)) return false;
        for (const auto& child : group.steps) {
            if (plain(child)) result.include_default = true;
            else if (!graph(child, false)) return false;
        }
        return true;
    };
    if (!clean(outer)) return {};
    for (const auto& step : outer.steps) {
        if (plain(step)) result.include_default = true;
        else if (step.kind == Kind::Graph) {
            if (!graph(step, true)) return {};
        } else if (admit_union(step)) {
            for (const auto& group : step.branches)
                if (!group || !branch(*group)) return {};
        } else return {};
    }
    if (!saw_union) return {};
    return result;
}

// Admit flat OPTIONAL branches or ordinary property-path conjunctions.
// The evaluator still owns left joins and path semantics. Collect all
// required constant graph names before opening a pinned catalog.
std::optional<NamedReadScope> scoped_extended_read(const triplebit::Query& query) {
    using Query = triplebit::Query;
    using Kind = Query::Step::Kind;
    // CONSTRUCT uses the same solution evaluator for these bounded groups.
    // Keep the template untouched, including fresh blank-node allocation and
    // dropping triples containing unbound optional variables.
    if ((query.form != Query::Form::Select && query.form != Query::Form::Ask &&
         query.form != Query::Form::Construct) ||
        query.has_dataset_clause() || !query.group || !query.patterns.empty() ||
        !query.order.empty() || !query.aggregates.empty() || !query.group_by.empty() ||
        !query.having.empty() || !query.select_expressions.empty() ||
        !query.group_expressions.empty() || query.trailing_values) return {};
    bool has_optional = false, has_path = false, has_union = false;
    const auto detect = [&](const Query::Step& step) {
        has_optional = has_optional || step.kind == Kind::Optional;
        has_union = has_union || step.kind == Kind::Union;
        has_path = has_path || (step.kind == Kind::Triple && step.has_path());
    };
    // Don't allocate scope vectors or revalidate normal GRAPH clauses on
    // the already accepted basic triple path.
    for (const auto& step : query.group->steps) {
        detect(step);
        if (step.kind == Kind::Graph && step.group)
            for (const auto& child : step.group->steps) detect(child);
    }
    if (has_union) {
        if (query.distinct || query.limit || query.offset) return {};
        return scoped_flat_union(*query.group);
    }
    // The two slices are independent: do not mix paths and OPTIONAL,
    // especially inside an optional branch.
    if (has_optional == has_path) return {};
    NamedReadScope result;
    bool saw_optional = false;
    const auto triple = [&](const Query::Step& step) {
        return step.kind == Kind::Triple && (has_path || !step.has_path());
    };
    const auto clean = [](const Query::Group& group) {
        return !group.has_anonymous && group.filters.empty() && !group.steps.empty();
    };
    const auto flat_triples = [&](const Query::Group& group) {
        return clean(group) && std::all_of(group.steps.begin(), group.steps.end(), triple);
    };
    const auto graph = [&](const Query::Step& step, bool allow_optional) {
        if (step.kind != Kind::Graph || step.graph.variable || !step.group || !clean(*step.group))
            return false;
        const std::string_view name = step.graph.text;
        if (name.size() < 3 || name.front() != '<' || name.back() != '>' ||
            triplebit::detail::iri_scheme(name.substr(1, name.size() - 2)).empty()) return false;
        bool mandatory = false, optional = false;
        for (const auto& child : step.group->steps) {
            if (triple(child)) mandatory = true;
            else if (allow_optional && !optional && child.kind == Kind::Optional && child.group &&
                     flat_triples(*child.group)) optional = true;
            else return false;
        }
        if (!mandatory) return false;
        saw_optional = saw_optional || optional;
        if (std::find(result.named.begin(), result.named.end(), name) == result.named.end()) {
            if (result.named.size() == 16) return false;
            result.named.push_back(name);
        }
        return true;
    };
    const auto& outer = *query.group;
    if (!clean(outer)) return {};
    bool mandatory = false, optional = false;
    for (const auto& step : outer.steps) {
        if (triple(step)) {
            mandatory = true;
            result.include_default = true;
        } else if (step.kind == Kind::Graph) {
            if (!graph(step, true)) return {};
            mandatory = true;
        } else if (step.kind == Kind::Optional && !optional && step.group && clean(*step.group)) {
            optional = saw_optional = true;
            for (const auto& child : step.group->steps) {
                if (triple(child)) result.include_default = true;
                else if (!graph(child, false)) return {};
            }
        } else return {};
    }
    if (!mandatory || (!saw_optional && !has_path)) return {};
    return result;
}

// Only plain variable sort keys are admitted. Expressions including EXISTS
// may inspect graphs that are absent from the selected scope.
bool can_scope_variable_order(const triplebit::Query& query) {
    using Query = triplebit::Query;
    if (query.order.empty()) return true;
    if (query.form != Query::Form::Select || query.order.size() > 16) return false;
    return std::all_of(query.order.begin(), query.order.end(), [](const Query::Order& order) {
        const auto& expression = order.expression;
        return expression.op == Query::Expression::Op::Term && expression.term.variable &&
               expression.args.empty() && !expression.pattern;
    });
}

// Simple aggregates and variable-only grouping/projection/order do not inspect
// graphs beyond mandatory triple bindings. Callers still check all group steps.
bool can_scope_variable_aggregate_modifiers(const triplebit::Query& query) {
    using Query = triplebit::Query;
    if (query.form != Query::Form::Select || query.aggregates.empty() ||
        !query.having.empty() || !query.group_expressions.empty()) return false;
    const auto variable_term = [](const Query::Expression& expression) {
        return expression.op == Query::Expression::Op::Term && expression.term.variable &&
               expression.args.empty() && !expression.pattern;
    };
    for (const auto& aggregate : query.aggregates) {
        using Kind = Query::Aggregate::Kind;
        switch (aggregate.kind) {
            case Kind::Count:
                if (!aggregate.star && !variable_term(aggregate.expression)) return false;
                break;
            case Kind::Sum: case Kind::Avg: case Kind::Min: case Kind::Max:
                if (aggregate.star || !variable_term(aggregate.expression)) return false;
                break;
            default: return false;
        }
    }
    for (const auto& expression : query.select_expressions)
        if (!variable_term(expression.expression)) return false;
    for (const auto& order : query.order)
        if (!variable_term(order.expression)) return false;
    return true;
}

// An elementary RDF comparison between mandatory bound variables, or a
// mandatory variable and one recognized constant, cannot access other graphs.
// Keep the original evaluator responsible for equality, errors and promotion.
std::optional<std::array<std::string_view, 2>> scoped_scalar_filter_variables(const triplebit::Query::Expression& filter) {
    using Query = triplebit::Query;
    using Op = Query::Expression::Op;
    using RdfKind = triplebit::detail::RdfKind;
    const auto scalar = [](const Query::Expression& argument) {
        return argument.op == Op::Term && argument.args.empty() && !argument.pattern;
    };
    if (filter.pattern || filter.args.size() != 2 || !scalar(filter.args[0]) || !scalar(filter.args[1]))
        return {};
    const auto& first = filter.args[0].term;
    const auto& second = filter.args[1].term;
    if (!first.variable && !second.variable) return {};
    if (first.variable && second.variable) {
        switch (filter.op) {
            case Op::Equal: case Op::NotEqual: case Op::Less: case Op::LessEqual:
            case Op::Greater: case Op::GreaterEqual:
                return std::array<std::string_view, 2>{first.text, second.text};
            default: return {};
        }
    }
    const auto& variable = first.variable ? first.text : second.text;
    const auto& constant = first.variable ? second.text : first.text;
    switch (filter.op) {
        case Op::SameTerm:
            if (triplebit::detail::rdf_value(constant).kind != RdfKind::Iri) return {};
            break;
        case Op::Equal: case Op::NotEqual: case Op::Less: case Op::LessEqual:
        case Op::Greater: case Op::GreaterEqual:
            switch (triplebit::detail::rdf_value(constant).kind) {
                case RdfKind::Iri: case RdfKind::String: case RdfKind::Language:
                case RdfKind::Boolean: case RdfKind::Integer: case RdfKind::Decimal:
                case RdfKind::Float: case RdfKind::Double: case RdfKind::Date: case RdfKind::DateTime:
                    break;
                default: return {};
            }
            break;
        default: return {};
    }
    return std::array<std::string_view, 2>{variable, {}};
}

// A bounded boolean tree of already supported scalar predicates is still
// graph-local. Track every leaf's mandatory triple binding, rather than
// treating an outer binding as proof that an inner GRAPH filter is safe.
struct ScopedFilterVariables {
    static constexpr std::size_t limit = 8;
    std::array<std::string_view, limit * 2> variables{};
    std::array<bool, limit * 2> bound{};
    std::size_t size = 0, leaves = 0;

    bool add(const triplebit::Query::Expression& expression, std::size_t depth = 0) {
        using Op = triplebit::Query::Expression::Op;
        if (leaves == limit || depth >= limit || expression.pattern) return false;
        if (expression.op == Op::And || expression.op == Op::Or)
            return expression.args.size() == 2 &&
                   add(expression.args[0], depth + 1) && add(expression.args[1], depth + 1);
        if (expression.op == Op::Not)
            return expression.args.size() == 1 && add(expression.args[0], depth + 1);
        const auto pair = scoped_scalar_filter_variables(expression);
        if (!pair) return false;
        ++leaves;
        for (auto variable : *pair) if (!variable.empty()) variables[size++] = variable;
        return true;
    }

    void observe(const triplebit::Query::Pattern& triple) {
        for (std::size_t i = 0; i < size; ++i) {
            if (bound[i]) continue;
            const auto mentions = [&](const triplebit::Query::Term& term) {
                return term.variable && term.text == variables[i];
            };
            bound[i] = mentions(triple.subject) || mentions(triple.predicate) || mentions(triple.object);
        }
    }

    bool all_bound() const {
        return std::all_of(bound.begin(), bound.begin() + size, [](bool value) { return value; });
    }
};

std::optional<ScopedFilterVariables> scoped_filter_variables(const triplebit::Query::Group& group) {
    ScopedFilterVariables variables;
    if (group.filters.size() > ScopedFilterVariables::limit) return {};
    for (const auto& filter : group.filters)
        if (!variables.add(filter)) return {};
    return variables;
}

// Correlated existence filters run their original algebra against the
// visible dataset. Collect every graph syntactically referenced by an outer
// conjunction of simple triple groups and flat EXISTS/NOT EXISTS patterns;
// never prune a graph based on the expected boolean result or bindings.
std::optional<NamedReadScope> scoped_exists_read(const triplebit::Query& query) {
    using Query = triplebit::Query;
    using Kind = Query::Step::Kind;
    using Op = Query::Expression::Op;
    if ((query.form != Query::Form::Select && query.form != Query::Form::Ask &&
         query.form != Query::Form::Construct) || query.has_dataset_clause() ||
        !query.group || !query.patterns.empty() || !query.order.empty() ||
        !query.aggregates.empty() || !query.group_by.empty() ||
        !query.having.empty() || !query.select_expressions.empty() ||
        !query.group_expressions.empty() || query.trailing_values ||
        query.group->has_anonymous || query.group->steps.empty() ||
        query.group->filters.empty() || query.group->filters.size() > 8) return {};
    NamedReadScope scope;
    const auto triple = [](const Query::Step& step) {
        return step.kind == Kind::Triple && !step.has_path();
    };
    const auto flat = [&](const Query::Group& group) {
        if (group.has_anonymous || group.steps.empty()) return false;
        for (const auto& step : group.steps) {
            if (triple(step)) {
                scope.include_default = true;
                continue;
            }
            if (step.kind != Kind::Graph || step.graph.variable || !step.group ||
                step.group->has_anonymous || step.group->steps.empty() ||
                !step.group->filters.empty() ||
                !std::all_of(step.group->steps.begin(), step.group->steps.end(), triple)) return false;
            const std::string_view name = step.graph.text;
            if (name.size() < 3 || name.front() != '<' || name.back() != '>' ||
                triplebit::detail::iri_scheme(name.substr(1, name.size() - 2)).empty()) return false;
            if (std::find(scope.named.begin(), scope.named.end(), name) == scope.named.end()) {
                if (scope.named.size() == 16) return false;
                scope.named.push_back(name);
            }
        }
        return true;
    };
    if (!flat(*query.group)) return {};
    for (const auto& filter : query.group->filters)
        if ((filter.op != Op::Exists && filter.op != Op::NotExists) || !filter.pattern ||
            !filter.args.empty() || !filter.pattern->filters.empty() || !flat(*filter.pattern)) return {};
    return scope;
}

bool can_scope_default_read(const triplebit::Query& query) {
    if (const auto scope = scoped_exists_read(query))
        return scope->include_default && scope->named.empty();
    if (const auto scope = scoped_extended_read(query))
        return scope->include_default && scope->named.empty();
    using Query = triplebit::Query;
    using Form = Query::Form;
    // Expressions outside a basic group can access named graphs via EXISTS.
    // A selector-specific request takes its own path before this check.
    if ((query.form != Form::Select && query.form != Form::Ask && query.form != Form::Construct) || query.has_dataset_clause() ||
        !query.having.empty() || !query.group_expressions.empty())
        return false;
    if (query.form == Form::Construct && (!query.aggregates.empty() || !query.order.empty() ||
                                         !query.group_by.empty() || !query.select_expressions.empty())) return false;
    const bool aggregate = !query.aggregates.empty();
    if (aggregate) {
        if (!can_scope_variable_aggregate_modifiers(query) || !query.group) return false;
    } else if (!can_scope_variable_order(query) || !query.group_by.empty() || !query.select_expressions.empty()) return false;
    if (!query.group) return !query.patterns.empty();

    const auto& group = *query.group;
    if (!query.patterns.empty() || group.has_anonymous || group.steps.empty()) return false;
    const auto ordinary_triple = [](const Query::Step& step) {
        return step.kind == Query::Step::Kind::Triple && !step.has_path();
    };
    // Inline and trailing VALUES bind only RDF terms, including UNDEF;
    // keep the original evaluator, mandatory triple bindings, and filter
    // leaf restrictions. Combining these graph-local forms is safe.
    auto filters = scoped_filter_variables(group);
    if (!filters) return false;
    bool has_triple = false;
    for (const auto& step : group.steps) {
        if (ordinary_triple(step)) {
            has_triple = true;
            filters->observe(step.pattern);
        } else if (step.kind != Query::Step::Kind::Values || !step.values) return false;
    }
    return has_triple && filters->all_bound();
}

std::optional<NamedReadScope> scoped_named_read(const triplebit::Query& query) {
    // A textual dataset clause explicitly selects physical named sources.
    // Dataset::run still constructs the declared default union and named
    // views in original query order, checks unregistered names, and evaluates
    // every expression over that dataset. The physical default is not visible.
    // Leave large or non-absolute source lists on the original path.
    if (query.has_dataset_clause()) {
        NamedReadScope scope;
        const auto add = [&](const auto& names) {
            for (const std::string_view name : names) {
                if (name.size() < 3 || name.front() != '<' || name.back() != '>' ||
                    triplebit::detail::iri_scheme(name.substr(1, name.size() - 2)).empty()) return false;
                if (std::find(scope.named.begin(), scope.named.end(), name) == scope.named.end()) {
                    if (scope.named.size() == 16) return false;
                    scope.named.push_back(name);
                }
            }
            return true;
        };
        if (add(query.from_graphs) && add(query.from_named)) return scope;
        return {};
    }
    if (auto scope = scoped_exists_read(query)) {
        if (!scope->named.empty()) return scope;
        return {};
    }
    if (auto scope = scoped_extended_read(query)) {
        if (!scope->named.empty()) return scope;
        return {};
    }
    using Query = triplebit::Query;
    using Form = Query::Form;
    // Admit only a conjunction of plain default triples and constant GRAPH
    // clauses containing basic triple groups. Evaluate the original query:
    // no algebra rewrite, no changed multiplicities or graph identities.
    if ((query.form != Form::Select && query.form != Form::Ask && query.form != Form::Construct) || query.has_dataset_clause() ||
        !query.patterns.empty() || !query.group || !query.having.empty() ||
        !query.group_expressions.empty())
        return {};
    // These aggregates over mandatory bindings cannot inspect another graph.
    // Require plain variable terms for aggregate inputs, projections and sort keys:
    // expressions such as EXISTS can access graphs outside the basic group.
    if (query.form == Form::Construct && (!query.aggregates.empty() || !query.order.empty() ||
                                         !query.group_by.empty() || !query.select_expressions.empty())) return {};
    if (query.aggregates.empty()) {
        if (!can_scope_variable_order(query) || !query.group_by.empty() || !query.select_expressions.empty()) return {};
    } else if (!can_scope_variable_aggregate_modifiers(query)) return {};
    // Every elementary scalar filter leaf must be bound by a mandatory
    // triple in its own group. Aggregation over these filtered bindings
    // uses the same evaluator; other aggregate forms were rejected above.
    const auto& outer = *query.group;
    auto outer_filters = scoped_filter_variables(outer);
    if (outer.has_anonymous || !outer_filters || outer.steps.empty()) return {};
    // Inline/trailing VALUES bind only RDF terms. Local bounded filters
    // still require mandatory triple bindings in their own groups.
    const auto values = [](const Query::Step& step) {
        return step.kind == Query::Step::Kind::Values && step.values;
    };
    NamedReadScope result;
    for (const auto& step : outer.steps) {
        if (step.kind == Query::Step::Kind::Triple && !step.has_path()) {
            result.include_default = true;
            outer_filters->observe(step.pattern);
            continue;
        }
        if (values(step)) continue;
        if (step.kind != Query::Step::Kind::Graph || step.graph.variable || !step.group) return {};
        const auto name = std::string_view(step.graph.text);
        if (name.size() < 3 || name.front() != '<' || name.back() != '>' ||
            triplebit::detail::iri_scheme(name.substr(1, name.size() - 2)).empty()) return {};
        const auto& group = *step.group;
        auto inner_filters = scoped_filter_variables(group);
        if (group.has_anonymous || !inner_filters || group.steps.empty()) return {};
        bool has_triple = false;
        for (const auto& child : group.steps) {
            if (child.kind == Query::Step::Kind::Triple && !child.has_path()) {
                has_triple = true;
                inner_filters->observe(child.pattern);
                outer_filters->observe(child.pattern);
            } else if (!values(child)) return {};
        }
        if (!has_triple || !inner_filters->all_bound()) return {};
        if (std::find(result.named.begin(), result.named.end(), name) == result.named.end()) {
            if (result.named.size() == 16) return {};
            result.named.push_back(name);
        }
    }
    if (result.named.empty() || !outer_filters->all_bound()) return {};
    return result;
}

void protocol_worker(const char* path, const QueryOptions& options, bool managed = false,
                     bool bounded_data_writes = false,
                     std::optional<std::string_view> expected_version = {},
                     bool scope_default_reads = false, bool coordinate_writes = false, bool write_receipts = false,
                     bool reuse_default_reads = false, bool scope_named_reads = false, bool reuse_named_reads = false,
                     std::uint64_t recorded_min_free_bytes = 0) {
    if (!options.memory) throw std::invalid_argument("protocol worker requires a memory budget");
    if (recorded_min_free_bytes && !write_receipts)
        throw std::invalid_argument("recorded storage reserve requires write receipts");
    if (write_receipts && (!managed || !coordinate_writes || expected_version))
        throw std::invalid_argument("write receipts require coordinated managed updates");
    if (expected_version && (!managed || bounded_data_writes || coordinate_writes || !options.graph_workspace))
        throw std::invalid_argument("fixed catalog version requires read-only managed disk queries");
    if (scope_default_reads && (!managed || !options.graph_workspace))
        throw std::invalid_argument("default graph read scoping requires managed disk reads");
    if (reuse_default_reads && (!scope_default_reads || !managed || !options.graph_workspace))
        throw std::invalid_argument("default graph read reuse requires managed scoped disk reads");
    if (scope_named_reads && (!managed || !options.graph_workspace))
        throw std::invalid_argument("named graph read scoping requires managed disk reads");
    if (reuse_named_reads && !scope_named_reads)
        throw std::invalid_argument("named graph read reuse requires managed scoped named disk reads");
    std::optional<triplebit::detail::WorkerDeadline> worker_timer;
    if (options.timeout.count()) worker_timer.emplace();
    const auto worker_deadline = [&](auto&& action) {
        if (worker_timer) worker_timer->run(options.timeout, std::forward<decltype(action)>(action));
        else action(std::stop_token{});
    };
    triplebit::DatasetStore::DefaultReadCache default_read_cache;
    std::optional<triplebit::DiskReader> reader;
    if (!managed) reader.emplace(path, options.memory);
    std::string header;
    while (std::getline(std::cin, header)) {
        if (header.size() < 3 || header[1] != ' ' || std::string_view(write_receipts ? "QUDWGRKST" : "QUDWG").find(header[0]) == std::string_view::npos)
            throw std::runtime_error("invalid worker frame");
        const auto length = std::string_view(header).substr(2);
        const auto size = length == "0" ? 0 : number_option(length, 1024 * 1024 + (header[0] == 'T' ? 138 : header[0] == 'R' ? 96 : header[0] == 'G' ? 65540 : 0), "invalid worker request size");
        std::string body(size, '\0');
        if (!std::cin.read(body.data(), body.size())) throw std::runtime_error("truncated worker frame");
        try {
            std::string output;
            const bool fenced = header[0] == 'T';
            const bool recorded = fenced || header[0] == 'R';
            if (recorded && body.size() <= 96)
                throw std::invalid_argument("invalid recorded write frame");
            std::size_t request_start = recorded ? 96 : 0;
            std::string version;
            if (fenced) {
                const auto end = body.find('\n', request_start);
                if (end == std::string::npos || end - request_start > 41 || end + 1 >= body.size())
                    throw std::invalid_argument("invalid fenced write frame");
                version = body.substr(request_start, end - request_start);
                const auto dash = version.find('-');
                const auto digit_segment = [](std::string_view segment) {
                    return !segment.empty() && segment.size() <= 20 &&
                        segment.find_first_not_of("0123456789") == std::string_view::npos;
                };
                if (dash == std::string::npos ||
                    !digit_segment(std::string_view(version).substr(0, dash)) ||
                    !digit_segment(std::string_view(version).substr(dash + 1)))
                    throw std::invalid_argument("invalid fenced write version");
                request_start = end + 1;
            }
            if (recorded && body.size() - request_start > 1024 * 1024)
                throw std::invalid_argument("recorded write body is too large");
            const auto key = recorded ? body.substr(0, 32) : std::string{};
            const auto digest = recorded ? body.substr(32, 64) : std::string{};
            std::istringstream request(recorded ? body.substr(request_start) : std::move(body));
            ProtocolResult result{"-", 0, 0};
            // Successful receipt lookups and quota inspection are read-only.
            // Preserve the one-slot graph view across them; the next query
            // still pins the current catalog and verifies its components.
            // Mutations, other selectors and all errors retain invalidation.
            if (header[0] != 'Q' && header[0] != 'K' && header[0] != 'S')
                default_read_cache.reset();
            if (expected_version && header[0] != 'Q')
                throw std::invalid_argument("fixed catalog queries cannot update or use protocol dataset selectors");
            if (header[0] == 'K') {
                worker_deadline([&](std::stop_token stop) {
                    const auto receipt = triplebit::DatasetStore::recorded_write(path, request.str(), stop);
                    if (!receipt) throw std::runtime_error("write receipt not observed");
                    std::ostringstream json;
                    json_write_receipt(json, request.str(), receipt);
                    result.media = "application/json";
                    output = std::move(json).str();
                });
            } else if (header[0] == 'S') {
                if (size != 0) throw std::invalid_argument("receipt usage frame must be empty");
                worker_deadline([&](std::stop_token stop) {
                    std::ostringstream json;
                    json_write_receipt_usage(json, triplebit::DatasetStore::write_receipt_usage(path, stop));
                    result.media = "application/json";
                    output = std::move(json).str();
                });
            } else if (recorded && recorded_min_free_bytes) {
                triplebit::DatasetStore::update_recorded_with_reserve(
                    path, request, key, digest, fenced ? std::string_view(version) : std::string_view{},
                    options.timeout, bounded_data_writes ? options.memory : 0, recorded_min_free_bytes);
            } else if (fenced) {
                triplebit::DatasetStore::update_recorded_at(path, request, key, digest, version, options.timeout,
                                                           bounded_data_writes ? options.memory : 0);
            } else if (recorded) {
                triplebit::DatasetStore::update_recorded(path, request, key, digest, options.timeout,
                                                        bounded_data_writes ? options.memory : 0);
            } else if (header[0] == 'G') {
                if (!managed) throw std::invalid_argument("named Graph Store requires a managed dataset");
                // Mode byte and canonical graph selector on separate lines,
                // followed by the bounded normalized SPARQL operation.
                using Mode = triplebit::DatasetStore::Transaction::NamedGraphMutation;
                std::string mode, name;
                if (!std::getline(request, mode) || !std::getline(request, name) ||
                    (mode != "P" && mode != "A" && mode != "D") ||
                    name.size() < 3 || name.size() > 65536 || name.front() != '<' || name.back() != '>')
                    throw std::invalid_argument("invalid named Graph Store frame");
                const auto iri = std::string_view(name).substr(1, name.size() - 2);
                if (triplebit::detail::iri_scheme(iri).empty() ||
                    iri.find_first_of("<>\"{}|^`\\") != iri.npos ||
                    std::any_of(iri.begin(), iri.end(), [](unsigned char ch) { return ch <= 32 || ch == 127; }) ||
                    size <= mode.size() + name.size() + 2 ||
                    size - mode.size() - name.size() - 2 > 1024 * 1024)
                    throw std::invalid_argument("invalid named Graph Store frame");
                auto tx = triplebit::DatasetStore::begin(path, options.timeout, coordinate_writes);
                const auto existed = tx.apply_named_graph_store(name,
                    mode == "P" ? Mode::Replace : mode == "A" ? Mode::Append : Mode::Delete, request);
                tx.commit();
                output = mode == "D" ? (existed ? "204" : "404") : (existed ? "204" : "201");
            } else if (header[0] == 'U' || header[0] == 'W') {
                const bool scoped = header[0] == 'W';
                if (scoped && !managed) throw std::invalid_argument("protocol update selection requires a managed dataset");
                if (managed && bounded_data_writes && !scoped) {
                    triplebit::DatasetStore::update_preferring_disk_data(path, request, options.memory,
                                                                       options.timeout, coordinate_writes);
                } else if (managed) {
                    std::optional<ProtocolDataset> selection;
                    if (scoped) selection.emplace(request);
                    auto tx = triplebit::DatasetStore::begin(path, options.timeout, coordinate_writes);
                    if (selection) tx.apply_protocol_update(request, selection->defaults, selection->named);
                    else tx.apply_sparql(request);
                    tx.commit();
                } else {
                    triplebit::Store::sparql_update(path, request, options.memory);
                }
            } else {
                std::optional<ProtocolDataset> selection;
                if (header[0] == 'D') {
                    if (!managed) throw std::invalid_argument("protocol dataset selection requires managed reads");
                    selection.emplace(request);
                }
                auto query = triplebit::parse_query(request);
                const auto named_scope = scope_named_reads && !selection ? scoped_named_read(query) : std::nullopt;
                const bool named_reuse = reuse_named_reads && named_scope && !named_scope->include_default &&
                    named_scope->named.size() == 1;
                if (!named_reuse && (!reuse_default_reads || selection || !can_scope_default_read(query)))
                    default_read_cache.reset();
                if (expected_version && query.form != triplebit::Query::Form::Select &&
                    query.form != triplebit::Query::Form::Ask)
                    throw std::invalid_argument("fixed catalog requires SELECT or ASK");
                std::optional<triplebit::Dataset> dataset;
                if (!managed) dataset.emplace(reader->view());
                worker_deadline([&](std::stop_token stop) {
                    if (selection) {
                        dataset.emplace(triplebit::DatasetStore::open_protocol_sources(
                            path, selection->defaults, selection->named, options.graph_workspace, stop));
                        std::move(*selection).apply(query);
                    } else if (named_scope) {
                        try {
                            if (named_reuse)
                                dataset.emplace(triplebit::DatasetStore::open_cached_named_disk_scope(
                                    path, named_scope->named.front(), options.graph_workspace,
                                    default_read_cache, expected_version, stop).first);
                            else
                                dataset.emplace(triplebit::DatasetStore::open_versioned_disk_query_scope(
                                    path, named_scope->named, named_scope->include_default,
                                    options.graph_workspace, expected_version, stop).first);
                        } catch (const triplebit::StaleDatasetVersion&) {
                            throw triplebit::StaleDatasetVersion("fixed catalog version is stale");
                        }
                    } else if (expected_version) {
                        // Compare and open the same snapshot under the native reader pin.
                        try {
                            if (scope_default_reads && can_scope_default_read(query)) {
                                if (reuse_default_reads)
                                    dataset.emplace(triplebit::DatasetStore::open_cached_default_disk(
                                        path, options.graph_workspace, default_read_cache, expected_version, stop).first);
                                else dataset.emplace(triplebit::DatasetStore::open_versioned_disk_graph(
                                    path, "", options.graph_workspace, expected_version, stop).first);
                            } else {
                                dataset.emplace(triplebit::DatasetStore::open_versioned_disk(
                                    path, options.graph_workspace, expected_version, stop).first);
                            }
                        } catch (const triplebit::StaleDatasetVersion&) {
                            throw triplebit::StaleDatasetVersion("fixed catalog version is stale");
                        }
                    } else if (scope_default_reads && can_scope_default_read(query)) {
                        // Open this graph under the same committed catalog pin.
                        // Acquire a new pin for every read; do not cache a view across a write.
                        if (reuse_default_reads)
                            dataset.emplace(triplebit::DatasetStore::open_cached_default_disk(
                                path, options.graph_workspace, default_read_cache, {}, stop).first);
                        else dataset.emplace(triplebit::DatasetStore::open_versioned_disk_graph(
                            path, "", options.graph_workspace, {}, stop).first);
                    } else if (!dataset) {
                        if (options.graph_workspace)
                            dataset.emplace(triplebit::DatasetStore::open_disk(path, options.graph_workspace, stop));
                        else
                            dataset.emplace(triplebit::DatasetStore::open_eager(path, {}, stop));
                    }
                    result = protocol_query(*dataset, query, options.threads, stop, [&](std::string_view part) {
                        if (part.size() > 16 * 1024 * 1024 - output.size()) throw std::length_error("HTTP result exceeds 16 MiB");
                        output.append(part);
                    });
                });
            }
            struct rusage usage{};
            if (::getrusage(RUSAGE_SELF, &usage) != 0) throw std::runtime_error("cannot read engine RSS");
#ifdef __APPLE__
            const auto rss = static_cast<std::uint64_t>(usage.ru_maxrss);
#else
            const auto rss = static_cast<std::uint64_t>(usage.ru_maxrss) * 1024;
#endif
            std::cout << "OK " << result.media << ' ' << result.workspace << ' ' << result.spill << ' '
                      << rss << ' ' << output.size() << '\n' << output;
        } catch (const triplebit::RecordedStorageReserve&) {
            default_read_cache.reset();
            std::cout << "ERR STORAGE_RESERVE 0\n";
        } catch (const triplebit::RecordedStorageProbeUnavailable&) {
            default_read_cache.reset();
            std::cout << "ERR STORAGE_PROBE_UNAVAILABLE 0\n";
        } catch (const std::system_error& error) {
            default_read_cache.reset();
            if (error.code() == std::errc::no_space_on_device) {
                // Preserve the native error category without sending local paths
                // or inferring a publication outcome from the storage error.
                std::cout << "ERR STORAGE_FULL 0\n";
            } else {
                const auto message = std::string_view(error.what()).substr(0, 8192);
                std::cout << "ERR " << message.size() << '\n' << message;
            }
        } catch (const std::exception& error) {
            default_read_cache.reset();
            const auto message = std::string_view(error.what()).substr(0, 8192);
            std::cout << "ERR " << message.size() << '\n' << message;
        }
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("worker response write failed");
    }
}

}  // namespace

int main(int argc, char** argv) {
    try {
        const std::string_view command = argc > 1 ? argv[1] : "";
        if (command == "--help" || command == "-h") {
            usage(std::cout);
        } else if (command == "memory-session") {
            memory_session(argc, argv);
        } else if (command == "dataset-append-graph" && argc >= 4) {
            constexpr std::size_t mib = 1024 * 1024;
            std::size_t workspace = 0;
            std::optional<std::string_view> expected, request_id;
            std::chrono::milliseconds timeout{};
            std::uint64_t reserve = 0;
            std::size_t address_space_mib = 0;
            bool preview = false, with_receipt = false;
            constexpr auto options = "expected --graph-memory-mib <N>, optional --expect-version <token> and --dry-run, --with-receipt or --request-id";
            for (int i = 4; i < argc; ++i) {
                const std::string_view flag = argv[i];
                if (flag == "--dry-run") {
                    if (preview) throw std::invalid_argument("repeated --dry-run");
                    preview = true;
                    continue;
                }
                if (flag == "--with-receipt") {
                    if (with_receipt) throw std::invalid_argument("repeated --with-receipt");
                    with_receipt = true;
                    continue;
                }
                if (i + 1 >= argc) throw std::invalid_argument(options);
                const std::string_view value = argv[++i];
                if (flag == "--graph-memory-mib" && !workspace)
                    workspace = mib * number_option(value, std::numeric_limits<std::size_t>::max() / mib,
                                                     "expected a positive --graph-memory-mib value");
                else if (flag == "--expect-version" && !expected && !value.empty() && !value.starts_with("--"))
                    expected = value;
                else if (flag == "--request-id" && !request_id && value.size() == 32 &&
                         value.find_first_not_of("0123456789abcdef") == value.npos)
                    request_id = value;
                else if (flag == "--timeout-ms" && !timeout.count()) {
                    using namespace std::chrono;
                    constexpr auto maximum = duration_cast<milliseconds>(steady_clock::duration::max() / 2).count();
                    timeout = milliseconds(number_option(value, maximum, "expected a positive --timeout-ms value"));
                } else if (flag == "--address-space-mib" && !address_space_mib)
                    address_space_mib = number_option(value, std::numeric_limits<std::size_t>::max() / mib,
                                                       "expected a positive --address-space-mib value");
                else if (flag == "--recorded-min-free-bytes" && !reserve)
                    reserve = number_option(value, std::numeric_limits<std::int64_t>::max(),
                                            "expected --recorded-min-free-bytes in 1..9223372036854775807");
                else throw std::invalid_argument(options);
            }
            if (!workspace) throw std::invalid_argument(options);
            if ((timeout.count() || reserve || address_space_mib) && !request_id)
                throw std::invalid_argument("recorded append options require --request-id");
            if (request_id) {
                if (!expected || preview || with_receipt)
                    throw std::invalid_argument("--request-id requires --expect-version; no --dry-run or --with-receipt");
                return append_recorded_ground_graph(argv[2], argv[3], workspace, *expected, *request_id,
                                                    timeout, reserve, address_space_mib);
            }
            if (preview && with_receipt) throw std::invalid_argument("--dry-run and --with-receipt are mutually exclusive");
            if (preview && !expected) throw std::invalid_argument("--dry-run requires --expect-version");
            if (with_receipt && !expected) throw std::invalid_argument("--with-receipt requires --expect-version");
            return append_ground_graph(argv[2], argv[3], workspace, expected, preview, with_receipt);
        } else if ((command == "dataset-subclass-membership" || command == "dataset-domain-range-membership" ||
                    command == "dataset-subproperty-membership" || command == "dataset-equivalent-class-membership") && argc >= 5) {
            return subclass_membership(argc, argv, command == "dataset-domain-range-membership" ||
                                        command == "dataset-subproperty-membership",
                                        command == "dataset-subproperty-membership",
                                        command == "dataset-equivalent-class-membership");
        } else if (command == "dataset-bulk-tsv-query") {
            if (argc == 3 && std::string_view(argv[2]) == "--capabilities") {
                std::cout << "bulk-tsv-query-v1\n";
                return std::cout ? 0 : 1;
            }
            // A strict internal command with no output path or format
            // option; parsed request only from stdin.
            if (argc != 12 || std::string_view(argv[3]) != "-" ||
                std::string_view(argv[4]) != "--graph" ||
                std::string_view(argv[6]) != "--expect-version" ||
                std::string_view(argv[8]) != "--graph-memory-mib" ||
                std::string_view(argv[10]) != "--timeout-ms") return 2;
            const auto options = query_options(argc, argv, 4, true, false, false,
                                               MaintenanceDetail::None, true, CatalogReadScope::Managed);
            return bulk_tsv_query(argv[2], options);
        } else if (command == "dataset-bound-graph-query" && argc >= 4) {
            const auto options = query_options(argc, argv, 4, true, false, false, MaintenanceDetail::None, true);
            return bound_graph_query(argv[2], argv[3], options);
        } else if (command == "protocol-normalize-nt" && argc == 2) {
            // The HTTP adapter only receives canonical triples from this
            // data-only parser, never SPARQL operations from a graph upload.
            const auto graph = triplebit::Store::build(std::cin);
            triplebit::Query triples;
            triples.projection = {"s", "p", "o"};
            triples.patterns.push_back({{true, "s"}, {true, "p"}, {true, "o"}});
            graph.select(triples, print_triple);
        } else if ((command == "protocol-worker" || command == "dataset-protocol-worker") && argc >= 3) {
            const bool managed = command == "dataset-protocol-worker";
            const bool bounded_data_writes = managed && argc > 3 &&
                std::string_view(argv[3]) == "--bounded-data-writes";
            int first = bounded_data_writes ? 4 : 3;
            const bool coordinate_writes = managed && argc > first &&
                std::string_view(argv[first]) == "--coordinate-writes";
            if (coordinate_writes) ++first;
            const bool write_receipts = managed && argc > first &&
                std::string_view(argv[first]) == "--write-receipts";
            if (write_receipts) ++first;
            std::uint64_t recorded_min_free_bytes = 0;
            if (managed && argc > first && std::string_view(argv[first]) == "--recorded-min-free-bytes") {
                if (!write_receipts || argc <= first + 1)
                    throw std::invalid_argument("recorded storage reserve requires write receipts and positive bytes");
                const std::string_view value = argv[first + 1];
                const auto end = value.data() + value.size();
                const auto parsed = std::from_chars(value.data(), end, recorded_min_free_bytes);
                if (parsed.ec != std::errc{} || parsed.ptr != end || recorded_min_free_bytes == 0 ||
                    recorded_min_free_bytes > std::numeric_limits<std::int64_t>::max())
                    throw std::invalid_argument("--recorded-min-free-bytes requires 1..9223372036854775807");
                first += 2;
            }
            std::optional<std::string_view> expected;
            if (managed && argc > first && std::string_view(argv[first]) == "--expect-version") {
                if (argc <= first + 1 || !*argv[first + 1] ||
                    std::string_view(argv[first + 1]).size() > 128 ||
                    std::string_view(argv[first + 1]).starts_with("--"))
                    throw std::invalid_argument("--expect-version requires a catalog version");
                expected = argv[first + 1];
                first += 2;
            }
            const bool scope_default_reads = managed && argc > first &&
                std::string_view(argv[first]) == "--scope-default-reads";
            if (scope_default_reads) ++first;
            const bool reuse_default_reads = managed && argc > first &&
                std::string_view(argv[first]) == "--reuse-default-reads";
            if (reuse_default_reads) ++first;
            const bool scope_named_reads = managed && argc > first &&
                std::string_view(argv[first]) == "--scope-named-reads";
            if (scope_named_reads) ++first;
            const bool reuse_named_reads = managed && argc > first &&
                std::string_view(argv[first]) == "--reuse-named-reads";
            if (reuse_named_reads) ++first;
            protocol_worker(argv[2], query_options(argc, argv, first, true, false, false,
                                                   MaintenanceDetail::None, managed),
                            managed, bounded_data_writes, expected, scope_default_reads, coordinate_writes, write_receipts, reuse_default_reads, scope_named_reads, reuse_named_reads, recorded_min_free_bytes);
        } else if (command == "build" && argc >= 4) {
            const auto memory = query_options(argc, argv, 4, false).memory;
            with_input(argv[2], [&](std::istream& input) {
                const auto count = triplebit::Store::build_snapshot(input, argv[3], memory);
                std::cerr << "stored " << count << " triples\n";
            });
        } else if (command == "pack" && argc == 4) {
            if (std::filesystem::exists(argv[3]) && std::filesystem::equivalent(argv[2], argv[3])) {
                throw std::invalid_argument("pack requires a separate output snapshot");
            }
            triplebit::Store::open(argv[2]).save(argv[3]);
        } else if (command == "transaction" && argc >= 4) {
            const auto options = query_options(argc, argv, 4, false, true);
            with_input(argv[3], [&](std::istream& script) { transaction(argv[2], script, options); });
        } else if (command == "sparql-update" && argc >= 4) {
            const auto options = query_options(argc, argv, 4, false, true);
            with_input(argv[3], [&](std::istream& request) {
                using triplebit::Store;
                const auto sources = update_sources(options);
                auto tx = options.memory ? Store::begin_disk(argv[2], options.memory) : Store::begin(argv[2]);
                apply_sparql(tx, request, sources, options.write_graph);
                const auto result = tx.commit();
                std::cerr << "deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
            });
        } else if (command == "checkpoint" && argc >= 3) {
            const auto options = query_options(argc, argv, 3, false, false, false, MaintenanceDetail::StandaloneCheckpoint);
            if (options.timing || options.pin_inputs) {
                using Preparation = triplebit::Store::CheckpointPreparation;
                const auto t = triplebit::Store::checkpoint_with_timing(argv[2], options.memory,
                    options.pin_inputs ? Preparation::PinnedInputs : Preparation::Default);
                if (options.timing) std::cout << "{\"wrote_snapshot\":" << (t.wrote_snapshot ? "true" : "false")
                          << ",\"wal_segments\":" << t.wal_segments
                          << ",\"optimistic_retries\":" << t.optimistic_retries
                          << ",\"exclusive_retries\":" << t.exclusive_retries
                          << ",\"lock_wait_ns\":" << t.lock_wait_ns
                          << ",\"journal_read_ns\":" << t.journal_read_ns
                          << ",\"prepare_ns\":" << t.prepare_ns
                          << ",\"encode_ns\":" << t.encode_ns
                          << ",\"snapshot_sync_ns\":" << t.snapshot_sync_ns
                          << ",\"publish_ns\":" << t.publish_ns
                          << ",\"wal_cleanup_ns\":" << t.wal_cleanup_ns
                          << ",\"total_ns\":" << t.total_ns << "}\n";
            } else {
                triplebit::Store::checkpoint(argv[2], options.memory);
            }
        } else if (command == "dataset-create" && argc == 3) {
            triplebit::DatasetStore::create(argv[2], triplebit::Dataset(triplebit::Store{}));
        } else if (command == "dataset-list" && argc >= 3) {
            std::chrono::milliseconds timeout{};
            int limit = argc;
            if (argc >= 5 && std::string_view(argv[argc - 2]) == "--timeout-ms") {
                timeout = copy_timeout(argv[argc - 1]);
                limit -= 2;
            }
            if (limit == 3) {
                std::vector<std::string> names;
                with_deadline(timeout, [&](std::stop_token stop) {
                    names = triplebit::DatasetStore::list_graphs(argv[2], stop);
                }, "dataset list timed out");
                for (const auto& name : names) std::cout << (name.empty() ? "DEFAULT" : name) << '\n';
            } else if (std::string_view(argv[3]) == "--json") {
                print_graph_page(limit, argv, false, timeout);
            } else {
                throw std::invalid_argument("expected --json or trailing --timeout-ms");
            }
        } else if (command == "dataset-neighbors" && argc >= 4) {
            ExplorationVersion version;
            std::size_t hops = 0;
            const auto options = neighbor_options(argc, argv, 4, version, &hops);
            if (hops) {
                // Multi-hop discovery always reads and returns a single
                // committed catalog version, even on a first request.
                auto [dataset, token] = open_versioned_exploration(argv[2], options, version.expected);
                print_neighborhood(dataset.neighborhood(argv[3], hops, options), token);
            } else if (version.enabled) {
                auto [dataset, token] = open_versioned_exploration(argv[2], options, version.expected);
                print_neighbors(dataset.neighbors(argv[3], options), token);
            } else {
                print_neighbors(triplebit::DatasetStore::open(argv[2]).neighbors(argv[3], options));
            }
        } else if (command == "dataset-shortest-path" && argc >= 5) {
            triplebit::ShortestPathOptions options;
            ExplorationVersion version;
            options.traversal = neighbor_options(argc, argv, 5, version, &options.max_hops);
            if (version.enabled) {
                auto [dataset, token] = open_versioned_exploration(argv[2], options.traversal, version.expected);
                print_shortest_path(dataset.shortest_path(argv[3], argv[4], options), token);
            } else {
                print_shortest_path(triplebit::DatasetStore::open(argv[2]).shortest_path(argv[3], argv[4], options));
            }
        } else if (command == "dataset-personalized-rank" && argc >= 5) {
            personalized_rank_command(argc, argv);
        } else if (command == "dataset-health" && argc >= 3) {
            std::chrono::milliseconds timeout{};
            int limit = argc;
            if (argc >= 5 && std::string_view(argv[argc - 2]) == "--timeout-ms") {
                timeout = copy_timeout(argv[argc - 1]);
                limit -= 2;
            }
            if (limit == 3 || std::string_view(argv[3]) != "--graph") {
                const bool versioned = argc > 3;
                const bool with_headroom = limit > 3 && std::string_view(argv[limit - 1]) == "--with-receipt-headroom";
                const bool with_receipts = with_headroom || (limit > 3 && std::string_view(argv[limit - 1]) == "--with-receipt-usage");
                const int pin_limit = limit - static_cast<int>(with_receipts);
                const auto expected = pin_limit > 3 ? catalog_receipt_options(pin_limit, argv, 3) : std::nullopt;
                triplebit::DatasetStore::HealthReceiptHeadroom result;
                try {
                    with_deadline(timeout, [&](std::stop_token stop) {
                        result = triplebit::DatasetStore::health_with_receipt_headroom(argv[2], expected, stop);
                    }, "dataset health timed out");
                } catch (const triplebit::StaleDatasetVersion&) {
                    throw;  // A stale token gets no readiness receipt.
                } catch (const std::exception& error) {
                    std::cout << "{\"status\":\"not_ready\",\"check\":\"metadata\"";
                    if (timeout.count() && std::string_view(error.what()) == "dataset health timed out")
                        std::cout << ",\"reason\":\"timeout\"";
                    std::cout << "}\n";
                    throw;
                }
                const auto& health = result.active.health.counts;
                std::cout << "{\"status\":\"ready\",\"check\":\"metadata\",\"graphs\":" << health.graphs
                          << ",\"named_graphs\":" << health.named_graphs << ",\"wal_segments\":" << health.wal_segments;
                if (versioned) {
                    std::cout << ",\"version\":";
                    json_string(std::cout, result.active.health.version);
                }
                if (with_receipts) {
                    std::cout << ",\"receipt_usage\":";
                    json_write_receipt_usage(std::cout, result.active.receipts);
                }
                if (with_headroom)
                    std::cout << ",\"cold_headroom\":{\"segments_used\":" << result.cold_segments_used
                              << ",\"segments_limit\":" << result.cold_segments_limit
                              << ",\"segments_remaining\":" << result.cold_segments_limit - result.cold_segments_used
                              << ",\"verified\":false}";
                std::cout << "}\n";
            } else {
                const auto [name, expected] = graph_maintenance_scope(limit, argv);
                try {
                    triplebit::DatasetStore::GraphHealth report;
                    with_deadline(timeout, [&](std::stop_token stop) {
                        report = triplebit::DatasetStore::health_graph(argv[2], name, expected, stop);
                    }, "dataset health timed out");
                    const auto& [version, graph, wal] = report;
                    std::ostringstream result;
                    result << "{\"status\":\"ready\",\"check\":\"metadata\",\"scope\":\"single_graph\",\"version\":";
                    json_string(result, version);
                    result << ",\"graph\":";
                    json_graph_name(result, graph);
                    result << ",\"wal_segments\":" << wal;
                    std::cout << result.str() << "}\n";
                } catch (const triplebit::StaleDatasetVersion&) {
                    throw; // Exit 4 without output, as with other pinned graph diagnostics.
                } catch (const std::exception& error) {
                    std::ostringstream result;
                    result << "{\"status\":\"not_ready\",\"check\":\"metadata\",\"scope\":\"single_graph\",\"graph\":";
                    json_graph_name(result, name);
                    if (timeout.count() && std::string_view(error.what()) == "dataset health timed out")
                        result << ",\"reason\":\"timeout\"";
                    std::cout << result.str() << "}\n";
                    throw;
                }
            }
        } else if (command == "dataset-info" && argc >= 3) {
            std::chrono::milliseconds timeout{};
            int limit = argc;
            if (argc >= 5 && std::string_view(argv[argc - 2]) == "--timeout-ms") {
                timeout = copy_timeout(argv[argc - 1]);
                limit -= 2;
            }
            if (argc == 3) {
                const auto graphs = triplebit::DatasetStore::info(argv[2]);
                std::cout << "graph\ttriples\twal_segments\n";
                for (const auto& graph : graphs)
                    std::cout << (graph.name.empty() ? "DEFAULT" : graph.name) << '\t'
                              << graph.triples << '\t' << graph.wal_segments << '\n';
            } else if (std::string_view(argv[3]) != "--graph") {
                std::optional<std::string_view> expected;
                bool with_version = false;
                std::size_t workspace = 0;
                for (int i = 3; i < limit; ++i) {
                    const std::string_view flag(argv[i]);
                    if (flag == "--with-version" && !with_version && !expected) with_version = true;
                    else if (flag == "--expect-version" && !with_version && !expected && i + 1 < limit &&
                             *argv[i + 1] && !std::string_view(argv[i + 1]).starts_with("--")) expected = argv[++i];
                    else if (flag == "--graph-memory-mib" && !workspace && i + 1 < limit) {
                        constexpr auto mib = std::size_t{1024 * 1024};
                        workspace = mib * number_option(argv[++i], std::numeric_limits<std::size_t>::max() / mib,
                                                       "expected a positive --graph-memory-mib value");
                    } else throw std::invalid_argument("invalid or duplicate dataset-info option");
                }
                triplebit::DatasetStore::VersionedInfo report;
                with_deadline(timeout, [&](std::stop_token stop) {
                    report = triplebit::DatasetStore::info_versioned(argv[2], expected, workspace, stop);
                }, "dataset info timed out");
                std::cout << "{\"scope\":\"dataset\",\"version\":";
                json_string(std::cout, report.version);
                std::cout << ",\"graphs\":[";
                bool first = true;
                for (const auto& graph : report.graphs) {
                    if (!first) std::cout << ',';
                    first = false;
                    std::cout << "{\"graph\":";
                    json_graph_name(std::cout, graph.name);
                    std::cout << ",\"triples\":" << graph.triples << ",\"wal_segments\":" << graph.wal_segments << '}';
                }
                std::cout << "]}\n";
            } else {
                auto scope_argc = limit;
                std::size_t workspace = 0;
                if (scope_argc >= 7 && std::string_view(argv[scope_argc - 2]) == "--graph-memory-mib") {
                    constexpr auto mib = std::size_t{1024 * 1024};
                    workspace = mib * number_option(argv[scope_argc - 1], std::numeric_limits<std::size_t>::max() / mib,
                                                   "expected a positive --graph-memory-mib value");
                    scope_argc -= 2;
                }
                const auto [name, expected] = graph_maintenance_scope(scope_argc, argv);
                triplebit::DatasetStore::ScopedGraphInfo report;
                with_deadline(timeout, [&](std::stop_token stop) {
                    report = triplebit::DatasetStore::info_graph(argv[2], name, expected, workspace, stop);
                }, "dataset info timed out");
                const auto& [version, graph] = report;
                std::ostringstream result;
                result << "{\"scope\":\"single_graph\",\"version\":";
                json_string(result, version);
                result << ",\"graph\":";
                json_graph_name(result, graph.name);
                result << ",\"triples\":" << graph.triples << ",\"wal_segments\":" << graph.wal_segments;
                std::cout << result.str() << "}\n";
            }
        } else if (command == "dataset-analyze" && argc >= 3) {
            std::chrono::milliseconds timeout{};
            int limit = argc;
            if (argc >= 5 && std::string_view(argv[argc - 2]) == "--timeout-ms") {
                timeout = copy_timeout(argv[argc - 1]);
                limit -= 2;
            }
            std::size_t workspace = 0;
            if (limit >= 5 && std::string_view(argv[limit - 2]) == "--memory-mib") {
                constexpr auto mib = std::size_t{1024 * 1024};
                workspace = mib * number_option(argv[limit - 1], std::numeric_limits<std::size_t>::max() / mib,
                                                "expected a positive --memory-mib value");
                limit -= 2;
            }
            if (limit == 3) {
                if (workspace) throw std::invalid_argument("disk statistics require --graph and --yield-to-writes");
                if (timeout.count()) throw std::invalid_argument("analysis timeout requires --graph");
                const auto count = triplebit::DatasetStore::analyze(argv[2]);
                std::cout << "analyzed\t" << count << " graph-predicate pairs\n";
            } else {
                const bool yield = std::string_view(argv[limit - 1]) == "--yield-to-writes";
                if (workspace && !yield) throw std::invalid_argument("disk statistics require --yield-to-writes");
                const auto [name, expected] = graph_maintenance_scope(limit - (yield ? 1 : 0), argv);
                std::optional<triplebit::DatasetStore::AnalyzeGraphResult> analyzed;
                with_deadline(timeout, [&](std::stop_token stop) {
                    if (yield) analyzed = triplebit::DatasetStore::analyze_graph_yielding(argv[2], name, expected, workspace, stop);
                    else analyzed = triplebit::DatasetStore::analyze_graph(argv[2], name, expected, stop);
                }, "graph statistics analysis timed out");
                if (!analyzed) {
                    std::cerr << "graph statistics deferred: publication lock busy\n";
                    return 75;
                }
                const auto& [version, predicates] = *analyzed;
                std::ostringstream result;
                result << "{\"status\":\"analyzed\",\"scope\":\"single_graph\",\"version\":";
                json_string(result, version);
                result << ",\"graph\":";
                json_graph_name(result, name);
                result << ",\"predicates\":" << predicates;
                std::cout << result.str() << "}\n";
            }
        } else if (command == "dataset-write-receipt") {
            if (argc != 4) throw std::invalid_argument("expected dataset-write-receipt <dataset-dir> <request-id>");
            const auto receipt = triplebit::DatasetStore::recorded_write(argv[2], argv[3]);
            json_write_receipt(std::cout, argv[3], receipt);
            std::cout << '\n';
        } else if (command == "dataset-write-receipt-policy") {
            if (argc != 3 && (argc != 6 || std::string_view(argv[3]) != "--require-fenced" ||
                                          std::string_view(argv[4]) != "--expect-version"))
                throw std::invalid_argument("expected dataset-write-receipt-policy <dataset-dir> [--require-fenced --expect-version <token>]");
            const auto policy = argc == 3 ? triplebit::DatasetStore::write_receipt_policy(argv[2])
                : triplebit::DatasetStore::enable_fenced_receipts(argv[2], argv[5]);
            std::cout << "{\"receipt_usage\":";
            json_write_receipt_usage(std::cout, policy.usage);
            std::cout << ",\"require_fenced_receipts\":" << (policy.require_fenced_receipts ? "true" : "false") << "}\n";
        } else if (command == "dataset-backup-write-receipt") {
            if (argc != 6 || std::string_view(argv[4]) != "--expect-archive-id")
                throw std::invalid_argument("expected dataset-backup-write-receipt <backup-dir> <request-id> --expect-archive-id <id>");
            const auto receipt = triplebit::DatasetStore::backup_recorded_write(argv[2], argv[5], argv[3]);
            std::cout << "{\"archive_id\":";
            json_string(std::cout, argv[5]);
            std::cout << ",\"scope\":\"archive_catalog\",\"receipt\":";
            json_write_receipt(std::cout, argv[3], receipt);
            if (receipt) {
                std::cout << ",\"digest\":";
                json_string(std::cout, receipt->digest);
            }
            std::cout << "}\n";
        } else if (command == "dataset-write-receipt-segment-stage" ||
                   command == "dataset-write-receipt-segment-verify") {
            const bool stage = command == "dataset-write-receipt-segment-stage";
            if (argc != (stage ? 9 : 11) || std::string_view(argv[5]) != "--expect-version" ||
                std::string_view(argv[7]) != "--expect-archive-id" ||
                (!stage && std::string_view(argv[9]) != "--expect-segment-id"))
                throw std::invalid_argument("expected dataset, backup, candidate, --expect-version TOKEN --expect-archive-id ID and --expect-segment-id SHA256 for verify");
            const auto report = stage
                ? triplebit::DatasetStore::stage_write_receipt_segment(argv[2], argv[6], argv[3], argv[8], argv[4])
                : triplebit::DatasetStore::verify_write_receipt_segment(argv[2], argv[6], argv[3], argv[8], argv[4], argv[10]);
            std::cout << "{\"receipt_usage\":";
            json_write_receipt_usage(std::cout, report.preflight.usage);
            std::cout << ",\"archive_id\":";
            json_string(std::cout, report.preflight.archive_id);
            std::cout << ",\"segment_id\":";
            json_string(std::cout, report.segment_id);
            std::cout << ",\"matched_receipts\":" << report.preflight.matched_receipts
                      << ",\"verified_archive_graphs\":" << report.preflight.archive_graphs
                      << ",\"scope\":\"unbound_segment_candidate\",\"rotation_authorized\":false}\n";
        } else if (command == "dataset-write-receipt-rotate") {
            if (argc != 11 || std::string_view(argv[5]) != "--expect-version" ||
                std::string_view(argv[7]) != "--expect-archive-id" ||
                std::string_view(argv[9]) != "--expect-segment-id")
                throw std::invalid_argument("rotation requires dataset, backup, candidate, --expect-version TOKEN --expect-archive-id ID --expect-segment-id SHA256");
            const auto result = triplebit::DatasetStore::rotate_write_receipts(
                argv[2], argv[6], argv[3], argv[8], argv[4], argv[10]);
            std::cout << "{\"status\":\"committed\",\"previous_version\":";
            json_string(std::cout, result.previous_version);
            std::cout << ",\"receipt_usage\":";
            json_write_receipt_usage(std::cout, result.usage);
            std::cout << ",\"segment_id\":";
            json_string(std::cout, result.segment_id);
            std::cout << ",\"rotated_receipts\":" << result.rotated_receipts
                      << ",\"cold_segment_count\":" << result.cold_segments << "}\n";
        } else if (command == "dataset-write-receipt-segment-status") {
            const VerificationLimits limits(argc, argv);
            if (limits.argument_count != 3 && (limits.argument_count != 5 ||
                    std::string_view(argv[3]) != "--expect-version" || !*argv[4]))
                throw std::invalid_argument(
                    "expected dataset-write-receipt-segment-status <dataset-dir> [--expect-version TOKEN] [--timeout-ms N] [--address-space-mib N]");
            triplebit::DatasetStore::WriteReceiptSegmentStatus result{};
            limits.verify([&](std::stop_token stop) {
                result = limits.argument_count == 3
                    ? triplebit::DatasetStore::write_receipt_segment_status(argv[2], stop)
                    : triplebit::DatasetStore::write_receipt_segment_status_at(argv[2], argv[4], stop);
            }, "receipt segment status timed out",
               "receipt segment status allocation failed under address-space limit");
            std::cout << "{\"receipt_usage\":";
            json_write_receipt_usage(std::cout, result.usage);
            std::cout << ",\"segment_ids\":[";
            bool first = true;
            for (const auto& id : result.segment_ids) {
                if (!first) std::cout << ',';
                first = false;
                json_string(std::cout, id);
            }
            std::cout << "],\"cold_usage\":{\"segments_used\":" << result.segment_ids.size()
                      << ",\"segments_limit\":" << result.segment_limit
                      << ",\"segments_remaining\":" << result.segment_limit - result.segment_ids.size()
                      << ",\"archived_receipts\":" << result.archived_receipts
                      << ",\"entries_per_segment_limit\":" << result.entries_per_segment_limit
                      << "}}\n";
        } else if (command == "dataset-write-receipt-segments-compact") {
            if (argc != 5 || std::string_view(argv[3]) != "--expect-version")
                throw std::invalid_argument("expected dataset-write-receipt-segments-compact <dataset-dir> --expect-version <token>");
            const auto result = triplebit::DatasetStore::compact_write_receipt_segments(argv[2], argv[4]);
            std::cout << "{\"status\":";
            json_string(std::cout, result.previous_version == result.usage.version ? "unchanged" : "committed");
            std::cout << ",\"previous_version\":";
            json_string(std::cout, result.previous_version);
            std::cout << ",\"receipt_usage\":";
            json_write_receipt_usage(std::cout, result.usage);
            std::cout << ",\"segments_before\":" << result.segments_before
                      << ",\"segments_after\":" << result.segments_after
                      << ",\"merged_receipts\":" << result.merged_receipts << "}\n";
        } else if (command == "dataset-write-receipt-archive-preflight") {
            if (argc != 8 || std::string_view(argv[4]) != "--expect-version" ||
                             std::string_view(argv[6]) != "--expect-archive-id")
                throw std::invalid_argument("expected dataset-write-receipt-archive-preflight <dataset-dir> <backup-dir> --expect-version <token> --expect-archive-id <id>");
            const auto report = triplebit::DatasetStore::preflight_write_receipt_archive(
                argv[2], argv[5], argv[3], argv[7]);
            std::cout << "{\"receipt_usage\":";
            json_write_receipt_usage(std::cout, report.usage);
            std::cout << ",\"archive_id\":";
            json_string(std::cout, report.archive_id);
            std::cout << ",\"verified_archive_graphs\":" << report.archive_graphs
                      << ",\"matched_receipts\":" << report.matched_receipts
                      << ",\"scope\":\"receipt_set_only\",\"rotation_authorized\":false}\n";
        } else if (command == "dataset-write-receipt-preflight") {
            const VerificationLimits limits(argc, argv);
            if (limits.argument_count != 5 || std::string_view(argv[3]) != "--expect-version" || !*argv[4])
                throw std::invalid_argument(
                    "expected dataset-write-receipt-preflight <dataset-dir> --expect-version <token> [--timeout-ms N] [--address-space-mib N]");
            triplebit::DatasetStore::WriteReceiptRotationPreflight report{};
            limits.verify([&](std::stop_token stop) {
                report = triplebit::DatasetStore::preflight_write_receipt_rotation(argv[2], argv[4], stop);
            }, "receipt preflight timed out",
               "receipt preflight allocation failed under address-space limit");
            std::cout << "{\"receipt_usage\":";
            json_write_receipt_usage(std::cout, report.usage);
            std::cout << ",\"verified_pages\":" << report.verified_pages << ",\"verified_inline\":"
                      << report.verified_inline << ",\"permanent_reader_lock\":"
                      << (report.permanent_reader_lock ? "true" : "false")
                      << ",\"rotation_authorized\":false}\n";
        } else if (command == "dataset-write-receipt-limit") {
            if (argc != 4 && (argc != 6 || std::string_view(argv[4]) != "--expect-version" || !*argv[5]))
                throw std::invalid_argument("expected dataset-write-receipt-limit <dataset-dir> <1024|4096> [--expect-version <token>]");
            const auto limit = receipt_limit_option(argv[3]);
            json_write_receipt_usage(std::cout, argc == 6
                ? triplebit::DatasetStore::set_write_receipt_limit_at(argv[2], limit, argv[5])
                : triplebit::DatasetStore::set_write_receipt_limit(argv[2], limit));
            std::cout << '\n';
        } else if (command == "dataset-write-receipt-list" && argc >= 3) {
            std::size_t limit = 50;
            std::optional<std::string_view> after, expected;
            std::chrono::milliseconds timeout{};
            bool limit_set = false, timeout_set = false;
            for (int i = 3; i < argc; i += 2) {
                const std::string_view key(argv[i]);
                if (i + 1 == argc || !*argv[i + 1]) throw std::invalid_argument("missing receipt list option value");
                if (key == "--limit" && !limit_set) {
                    limit = number_option(argv[i + 1], 100, "active receipt page limit must be 1..100");
                    limit_set = true;
                } else if (key == "--after" && !after) after = argv[i + 1];
                else if (key == "--expect-version" && !expected) expected = argv[i + 1];
                else if (key == "--timeout-ms" && !timeout_set) {
                    timeout = copy_timeout(argv[i + 1]);
                    timeout_set = true;
                } else throw std::invalid_argument("unknown or repeated receipt list option");
            }
            triplebit::DatasetStore::ActiveReceiptPage page;
            with_deadline(timeout, [&](std::stop_token stop) {
                page = triplebit::DatasetStore::list_active_receipts(argv[2], limit, after, expected, stop);
            }, "active receipt listing timed out");
            std::cout << "{\"scope\":\"active_receipts\",\"receipt_usage\":";
            json_write_receipt_usage(std::cout, page.usage);
            std::cout << ",\"receipts\":[";
            bool first = true;
            for (const auto& entry : page.entries) {
                if (!first) std::cout << ',';
                first = false;
                json_write_receipt(std::cout, entry.request_id, entry.receipt);
            }
            std::cout << "],\"next_after\":";
            if (page.next_after) json_string(std::cout, *page.next_after);
            else std::cout << "null";
            std::cout << "}\n";
        } else if (command == "dataset-write-receipts") {
            if (argc != 3) throw std::invalid_argument("expected dataset-write-receipts <dataset-dir>");
            json_write_receipt_usage(std::cout, triplebit::DatasetStore::write_receipt_usage(argv[2]));
            std::cout << '\n';
        } else if (command == "dataset-verify" && argc >= 3) {
            const VerificationLimits limits(argc, argv);
            const auto limit = limits.argument_count;
            const auto verify = [&](auto action) {
                limits.verify(action, "dataset verification timed out",
                    "dataset verification allocation failed under address-space limit");
            };
            if (limit == 3) {
                triplebit::DatasetStore::VerificationResult receipt{};
                verify([&](std::stop_token stop) {
                    receipt = triplebit::DatasetStore::verify_versioned(argv[2], {}, stop);
                });
                std::cout << "verified\t" << receipt.graphs << " graphs\n";
            } else if (std::string_view(argv[3]) != "--graph") {
                const auto expected = catalog_receipt_options(limit, argv, 3);
                triplebit::DatasetStore::VerificationResult receipt{};
                verify([&](std::stop_token stop) {
                    receipt = triplebit::DatasetStore::verify_versioned(argv[2], expected, stop);
                });
                std::cout << "{\"status\":\"verified\",\"scope\":\"dataset\",\"version\":";
                json_string(std::cout, receipt.version);
                std::cout << ",\"graphs\":" << receipt.graphs << "}\n";
            } else {
                const bool with_count = limit >= 6 && std::string_view(argv[limit - 1]) == "--with-triple-count";
                const auto [name, expected] = graph_maintenance_scope(limit - (with_count ? 1 : 0), argv);
                if (with_count && !expected)
                    throw std::invalid_argument("--with-triple-count requires --expect-version");
                triplebit::DatasetStore::GraphVerification receipt{};
                verify([&](std::stop_token stop) {
                    receipt = triplebit::DatasetStore::verify_graph_with_count(argv[2], name, expected, stop);
                });
                std::ostringstream result;
                result << "{\"status\":\"verified\",\"scope\":\"single_graph\",\"version\":";
                json_string(result, receipt.version);
                result << ",\"graph\":";
                json_graph_name(result, name);
                if (with_count) result << ",\"triples\":" << receipt.triples;
                std::cout << result.str() << "}\n";
            }
        } else if (command == "dataset-validate" && argc >= 5) {
            return validate_managed_shacl(argc, argv);
        } else if (command == "dataset-export" && argc >= 4) {
            dataset_export(argc, argv);
        } else if (command == "dataset-update" && argc >= 4) {
            const auto options = managed_write_options(argc, argv, false);
            // Eager validation is not a disk query workspace. A recorded
            // write may lose its reply after publication, so resource
            // failure is never a general assertion of non-commit.
            try {
                if (options.address_space_mib) limit_verification_address_space(options.address_space_mib);
                with_input(argv[3], [&](std::istream& request) {
                    if (options.request_id) {
                        // Read at most one byte past the API cap; an oversized
                        // or interrupted input never reaches the writer.
                        std::string text(1024 * 1024 + 1, '\0');
                        request.read(text.data(), static_cast<std::streamsize>(text.size()));
                        if (request.bad() || (!request.eof() && request.fail()))
                            throw std::runtime_error("could not read guarded update");
                        text.resize(static_cast<std::size_t>(request.gcount()));
                        if (text.size() > 1024 * 1024)
                            throw std::invalid_argument("guarded recorded request exceeds 1 MiB");
                        const auto& [data, shapes] = *options.validation;
                        const auto receipt = triplebit::DatasetStore::update_recorded_validated_at(
                            argv[2], text, *options.request_id, *options.expected_version, data, shapes, {}, options.recorded_min_free_bytes);
                        json_write_receipt(std::cout, *options.request_id, receipt);
                        std::cout << '\n';
                        return;
                    }
                    auto tx = options.expected_version
                        ? triplebit::DatasetStore::begin_at(argv[2], *options.expected_version)
                        : triplebit::DatasetStore::begin(argv[2]);
                    if (options.dry_run) {
                        const auto initial = tx.named_graphs();
                        const auto edits = apply_managed_update(tx, request, options.documents);
                        if (options.validation) {
                            const auto& [data, shapes] = *options.validation;
                            tx.validate_staged(data, shapes);
                        }
                        const auto staged = tx.named_graphs();
                        tx.rollback();
                        const auto names_only_in = [&](const auto& names, const auto& excluded) {
                            std::cout << '[';
                            bool first = true;
                            for (const auto& name : names) {
                                if (std::binary_search(excluded.begin(), excluded.end(), name)) continue;
                                if (!first) std::cout << ',';
                                first = false;
                                json_graph_name(std::cout, name);
                            }
                            std::cout << ']';
                        };
                        std::cout << "{\"status\":\"preview\",\"version\":";
                        json_string(std::cout, *options.expected_version);
                        std::cout << ",\"staged_inserted\":" << edits.inserted
                                  << ",\"staged_deleted\":" << edits.deleted
                                  << ",\"registered_graphs\":";
                        names_only_in(staged, initial);
                        std::cout << ",\"removed_graphs\":";
                        names_only_in(initial, staged);
                        if (options.validation) std::cout << ",\"shacl_conforms\":true";
                        std::cout << "}\n";
                        return;
                    }
                    apply_managed_update(tx, request, options.documents);
                    const auto result = commit_managed(tx, options);
                    std::cerr << "deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
                });
            } catch (const triplebit::RecordedStorageReserve&) {
                if (!options.request_id) throw;
                std::cerr << "guarded recorded write refused: storage reserve reached\n";
                return 5; // typed pre-application refusal, no receipt
            } catch (const triplebit::RecordedStorageProbeUnavailable&) {
                if (!options.request_id) throw;
                std::cerr << "guarded recorded write refused: storage probe unavailable\n";
                return 6; // typed pre-application refusal, no receipt
            } catch (const std::bad_alloc&) {
                if (!options.address_space_mib) throw;
                if (options.request_id)
                    throw std::runtime_error("guarded recorded write allocation failed under address-space limit; check the write receipt");
                throw std::runtime_error("dataset update preview allocation failed under address-space limit");
            }
        } else if (command == "dataset-transaction" && argc >= 4) {
            const auto options = managed_write_options(argc, argv, true);
            with_input(argv[3], [&](std::istream& script) { dataset_transaction(argv[2], script, options); });
        } else if (command == "dataset-checkpoint" && argc >= 4 && std::string_view(argv[3]) == "--wal-only") {
            bool yield = false, preview = false, with_receipt = false;
            std::size_t memory = 0;
            std::chrono::milliseconds timeout{}, publication_retry{};
            std::optional<std::string_view> expected, graph;
            std::optional<std::size_t> minimum_segments, max_graphs_per_pass, graph_window_offset;
            bool allow_budget_skip = false;
            std::size_t budget_skipped_graphs = 0;
            for (int i = 4; i < argc; ++i) {
                const std::string_view option = argv[i];
                if (option == "--yield-to-writes" && !yield) yield = true;
                else if (option == "--dry-run" && !preview) preview = true;
                else if (option == "--with-receipt" && !with_receipt) with_receipt = true;
                else if (option == "--timeout-ms" && !timeout.count() && i + 1 < argc)
                    timeout = copy_timeout(argv[++i]);
                else if (option == "--publication-retry-ms" && !publication_retry.count() && i + 1 < argc)
                    publication_retry = std::chrono::milliseconds(number_option(argv[++i], 1000,
                        "expected --publication-retry-ms in 1..1000"));
                else if (option == "--max-graphs-per-pass" && !max_graphs_per_pass && i + 1 < argc)
                    max_graphs_per_pass = number_option(argv[++i], triplebit::DatasetStore::max_wal_compaction_graphs,
                        "expected --max-graphs-per-pass in 1..32");
                else if (option == "--graph-window-offset" && !graph_window_offset && i + 1 < argc)
                    graph_window_offset = number_option(argv[++i], std::numeric_limits<std::size_t>::max(),
                        "expected nonnegative graph window offset", true);
                else if (option == "--allow-budget-skip" && !allow_budget_skip) allow_budget_skip = true;
                else if (option == "--graph" && !graph && i + 1 < argc) {
                    const std::string_view name(argv[++i]);
                    if (name == "DEFAULT") graph = std::string_view{};
                    else if (triplebit::detail::rdf_value(name).kind == triplebit::detail::RdfKind::Iri) graph = name;
                    else throw std::invalid_argument("expected DEFAULT or a named graph IRI");
                } else if (option == "--min-wal-segments" && !minimum_segments && i + 1 < argc) {
                    minimum_segments = number_option(argv[++i], std::numeric_limits<std::size_t>::max(),
                                                     "expected --min-wal-segments of at least two");
                    if (*minimum_segments < 2) throw std::invalid_argument("expected --min-wal-segments of at least two");
                } else if (option == "--memory-mib" && !memory && i + 1 < argc) {
                    constexpr std::size_t mib = 1024 * 1024;
                    memory = mib * number_option(argv[++i], std::numeric_limits<std::size_t>::max() / mib,
                                                  "expected a positive --memory-mib value");
                } else if (option == "--expect-version" && !expected && i + 1 < argc && *argv[i + 1] &&
                           !std::string_view(argv[i + 1]).starts_with("--")) expected = argv[++i];
                else throw std::invalid_argument("expected --wal-only [--graph DEFAULT|<iri>] [--min-wal-segments <N>] [--dry-run|--yield-to-writes] [--memory-mib <N>] [--expect-version <token>] [--with-receipt] [--timeout-ms <N>] [--publication-retry-ms <N>] [--max-graphs-per-pass <N>] [--allow-budget-skip] [--graph-window-offset <N>] without duplicates");
            }
            if (preview) {
                if (yield || memory || with_receipt || timeout.count() || publication_retry.count() || max_graphs_per_pass || allow_budget_skip || graph_window_offset)
                    throw std::invalid_argument("WAL-only --dry-run does not accept execution options");
                print_checkpoint_plan(triplebit::DatasetStore::checkpoint_plan(
                    argv[2], minimum_segments.value_or(2), expected, graph), true);
                return 0;
            }
            if (publication_retry.count() && (!yield || !timeout.count()))
                throw std::invalid_argument("publication retry requires --yield-to-writes and --timeout-ms");
            if (max_graphs_per_pass && (!yield || !timeout.count() || graph))
                throw std::invalid_argument("graph cap requires unscoped --yield-to-writes and --timeout-ms");
            if (allow_budget_skip && !max_graphs_per_pass)
                throw std::invalid_argument("budget skip requires --max-graphs-per-pass");
            if (graph_window_offset && !max_graphs_per_pass)
                throw std::invalid_argument("graph window requires --max-graphs-per-pass");
            if (!memory) memory = 64 * 1024 * 1024;
            std::optional<std::size_t> count;
            std::optional<triplebit::DatasetStore::WalCompactionReceipt> receipt;
            if (with_receipt || timeout.count()) {
                with_deadline(timeout, [&](std::stop_token stop) {
                    receipt = triplebit::DatasetStore::compact_wal_with_receipt(
                        argv[2], minimum_segments.value_or(2), memory, yield, expected, graph, stop, publication_retry, max_graphs_per_pass,
                        allow_budget_skip ? &budget_skipped_graphs : nullptr,
                        graph_window_offset ? &*graph_window_offset : nullptr);
                }, "WAL compaction timed out before publication");
                if (receipt) count = receipt->compacted_graphs;
            } else if (minimum_segments) count = triplebit::DatasetStore::compact_wal_min_segments(
                argv[2], *minimum_segments, memory, yield, expected, graph);
            else if (graph) count = triplebit::DatasetStore::compact_graph_wal(argv[2], *graph, memory, yield, expected);
            else if (expected) count = triplebit::DatasetStore::compact_wal_at(argv[2], *expected, memory, yield);
            else if (yield) count = triplebit::DatasetStore::try_compact_wal(argv[2], memory);
            else count = triplebit::DatasetStore::compact_wal(argv[2], memory);
            if (!count) {
                std::cerr << "WAL compaction deferred: managed write admission busy or publication lock busy\n";
                return 75;
            }
            if (with_receipt && receipt) {
                std::ostringstream out;
                out << "{\"status\":\"" << (*count ? "compacted" : budget_skipped_graphs ? "budget_blocked" : "no_op") << "\",\"captured_version\":";
                json_string(out, receipt->captured_version);
                out << ",\"previous_version\":";
                if (receipt->previous_version) json_string(out, *receipt->previous_version);
                else out << "null";
                out << ",\"committed_version\":";
                if (receipt->committed_version) json_string(out, *receipt->committed_version);
                else out << "null";
                out << ",\"compacted_graphs\":" << *count
                    << ",\"preserved_tail_segments\":" << receipt->preserved_tail_segments;
                if (allow_budget_skip) out << ",\"budget_skipped_graphs\":" << budget_skipped_graphs;
                if (graph_window_offset) out << ",\"next_graph_offset\":" << *graph_window_offset;
                out << "}\n";
                std::cout << out.str();
            } else {
                std::cout << "compacted WAL\t" << *count << " graphs";
                if (allow_budget_skip) std::cout << "\t" << budget_skipped_graphs << " budget-skipped";
                if (graph_window_offset) std::cout << "\t" << *graph_window_offset << " next-graph-offset";
                std::cout << "\n";
            }
        } else if (command == "dataset-checkpoint" && argc >= 3) {
            const auto options = query_options(argc, argv, 3, false, false, false, MaintenanceDetail::DatasetCheckpoint);
            if (options.checkpoint_dry_run) {
                if (options.progress || options.timing || options.memory || options.yield_to_writes ||
                    options.no_locked_rebuild || options.timeout.count())
                    throw std::invalid_argument("checkpoint --dry-run does not accept execution options");
                const auto plan = triplebit::DatasetStore::checkpoint_plan(argv[2],
                    options.minimum_checkpoint_segments.value_or(1), options.checkpoint_version, options.checkpoint_graph);
                print_checkpoint_plan(plan, false);
                return 0;
            }
            // A closed observer pipe must not terminate a maintenance write.
            if (options.progress) std::signal(SIGPIPE, SIG_IGN);
            const std::function<void(const triplebit::DatasetStore::CheckpointProgress&)> observer =
                options.progress ? checkpoint_progress : nullptr;
            using Policy = triplebit::DatasetStore::CheckpointPolicy;
            if (options.yield_to_writes && options.no_locked_rebuild)
                throw std::invalid_argument("--yield-to-writes already forbids a locked rebuild");
            const auto policy = options.yield_to_writes ? Policy::YieldToWrites
                : options.no_locked_rebuild ? Policy::NoLockedRebuild : Policy::EnsureProgress;
            const bool can_defer = policy != Policy::EnsureProgress;
            const auto defer_message = options.yield_to_writes
                ? "checkpoint deferred: write admission busy, publication lock busy, or catalog changed; retry later\n"
                : "checkpoint deferred: dataset changed before publication; retry later\n";
            if (options.timeout.count()) {
                triplebit::DatasetStore::CheckpointResult result;
                std::optional<triplebit::detail::CheckpointDiagnostic> diagnostic;
                if (options.timing) diagnostic.emplace();
                const triplebit::detail::CheckpointDiagnosticScope trace(diagnostic ? &*diagnostic : nullptr);
                try {
                    with_deadline(options.timeout, [&](std::stop_token stop) {
                        result = triplebit::DatasetStore::checkpoint_interruptible(argv[2], options.memory, policy,
                            options.checkpoint_version, options.checkpoint_graph, options.minimum_checkpoint_segments,
                            observer, stop);
                    }, "checkpoint timed out before publication");
                } catch (const std::runtime_error& error) {
                    if (diagnostic && std::string_view(error.what()) == "checkpoint timed out before publication")
                        checkpoint_timeout_diagnostic(*diagnostic);
                    throw;
                }
                if (options.timing) print_checkpoint_timing(result.timing,
                    can_defer ? std::optional<bool>(result.deferred) : std::nullopt);
                if (result.deferred) {
                    if (!options.progress) std::cerr << defer_message;
                    return 75;
                }
                if (!options.timing) std::cout << "checkpointed\t" << result.timing.compacted_graphs << " graphs\n";
            } else if (options.checkpoint_graph || options.yield_to_writes || options.minimum_checkpoint_segments) {
                const auto result = options.minimum_checkpoint_segments
                    ? triplebit::DatasetStore::checkpoint_min_wal_segments(argv[2], *options.minimum_checkpoint_segments,
                        options.memory, policy, options.checkpoint_version, options.checkpoint_graph, observer)
                    : options.checkpoint_graph
                    ? triplebit::DatasetStore::checkpoint_graph(argv[2], *options.checkpoint_graph,
                        options.memory, policy, options.checkpoint_version, observer)
                    : triplebit::DatasetStore::checkpoint_with_policy(argv[2], options.memory,
                        policy, observer, options.checkpoint_version);
                if (options.timing) print_checkpoint_timing(result.timing,
                    can_defer ? std::optional<bool>(result.deferred) : std::nullopt);
                if (result.deferred) {
                    if (!options.progress)
                        std::cerr << defer_message;
                    return 75;
                }
                if (!options.timing) std::cout << "checkpointed\t" << result.timing.compacted_graphs << " graphs\n";
            } else if (options.checkpoint_version) {
                const auto timing = triplebit::DatasetStore::checkpoint_at(
                    argv[2], *options.checkpoint_version, options.memory, observer);
                if (options.timing) print_checkpoint_timing(timing,
                    options.no_locked_rebuild ? std::optional<bool>(false) : std::nullopt);
                else std::cout << "checkpointed\t" << timing.compacted_graphs << " graphs\n";
            } else if (options.timing || options.no_locked_rebuild) {
                const auto result = triplebit::DatasetStore::checkpoint_with_policy(
                    argv[2], options.memory, policy, observer);
                if (options.timing) print_checkpoint_timing(result.timing,
                    options.no_locked_rebuild ? std::optional<bool>(result.deferred) : std::nullopt);
                if (result.deferred) {
                    if (!options.progress)
                        std::cerr << "checkpoint deferred: dataset changed before publication; retry later\n";
                    return 75; // Temporary failure; not an I/O error or an ordinary no-op.
                }
                if (!options.timing) std::cout << "checkpointed\t" << result.timing.compacted_graphs << " graphs\n";
            } else {
                const auto count = triplebit::DatasetStore::checkpoint(argv[2], options.memory, observer);
                std::cout << "checkpointed\t" << count << " graphs\n";
            }
        } else if (command == "dataset-vacuum" && argc >= 3) {
            bool progress = false, prepare_first = false, dry_run = false, reclaim_cold = false;
            std::optional<std::string_view> expected;
            for (int i = 3; i < argc; ++i) {
                const std::string_view flag = argv[i];
                if (flag == "--progress" && !progress) progress = true;
                else if (flag == "--verify-before-exclusive" && !prepare_first) prepare_first = true;
                else if (flag == "--dry-run" && !dry_run) dry_run = true;
                else if (flag == "--reclaim-cold" && !reclaim_cold) reclaim_cold = true;
                else if (flag == "--expect-version" && !expected && i + 1 < argc && *argv[i + 1] &&
                         !std::string_view(argv[i + 1]).starts_with("--")) expected = argv[++i];
                else throw std::invalid_argument("expected dataset-vacuum --progress, --verify-before-exclusive, --dry-run, --reclaim-cold or --expect-version <token> without duplicates");
            }
            if (reclaim_cold && !expected) throw std::invalid_argument("--reclaim-cold requires --expect-version");
            if (progress) std::signal(SIGPIPE, SIG_IGN);
            using Policy = triplebit::DatasetStore::VacuumPolicy;
            const std::function<void(const triplebit::DatasetStore::VacuumProgress&)> observer =
                progress ? vacuum_progress : nullptr;
            const auto policy = prepare_first ? Policy::VerifyBeforeExclusiveLocks : Policy::VerifyUnderExclusiveLocks;
            const auto deferred = [&] {
                if (!progress) std::cerr << "dataset vacuum deferred: a lock or the prepared generation changed\n";
                return 75;
            };
            if (dry_run) {
                const auto preview = reclaim_cold
                    ? triplebit::DatasetStore::preview_vacuum_cold_at(argv[2], *expected, policy, observer)
                    : triplebit::DatasetStore::preview_vacuum(argv[2], policy, expected, observer);
                if (preview.deferred) return deferred();
                std::cout << "{\"status\":\"preview\",\"version\":";
                json_string(std::cout, preview.version);
                std::cout << ",\"reclaimable_files\":" << preview.reclaimable_files
                          << ",\"reclaimable_logical_bytes\":" << preview.reclaimable_logical_bytes
                          << ",\"would_remove_graph_owners\":"
                          << (preview.would_remove_graph_owners ? "true" : "false");
                if (reclaim_cold) std::cout << ",\"reclaimable_cold_files\":" << preview.reclaimable_cold_files
                    << ",\"reclaimable_cold_logical_bytes\":" << preview.reclaimable_cold_logical_bytes
                    << ",\"unverified_cold_files\":" << preview.unverified_cold_files;
                std::cout << "}\n";
            } else {
                const auto result = reclaim_cold
                    ? triplebit::DatasetStore::vacuum_cold_at(argv[2], *expected, policy, observer)
                    : (expected ? triplebit::DatasetStore::vacuum_at(argv[2], *expected, policy, observer)
                                : triplebit::DatasetStore::vacuum_with_policy(argv[2], policy, observer));
                if (result.deferred) return deferred();
                std::cout << "removed\t" << result.removed_files << " files\n";
            }
        } else if (command == "dataset-backup" && argc >= 4) {
            bool version = false, archive = false, progress = false;
            std::optional<std::string_view> expected;
            std::chrono::milliseconds timeout{};
            for (int i = 4; i < argc; ++i) {
                const std::string_view flag = argv[i];
                if (flag == "--with-version" && !version && !expected) version = true;
                else if (flag == "--with-archive-id" && !archive) archive = true;
                else if (flag == "--progress" && !progress) progress = true;
                else if (flag == "--timeout-ms" && !timeout.count() && i + 1 < argc) timeout = copy_timeout(argv[++i]);
                else if (flag == "--expect-version" && !expected && !version && i + 1 < argc &&
                         *argv[i + 1] && !std::string_view(argv[i + 1]).starts_with("--")) expected = argv[++i];
                else throw std::invalid_argument("invalid dataset-backup option, duplicate, or missing value");
            }
            triplebit::DatasetStore::BackupArchiveReceipt backup{};
            with_deadline(timeout, [&](std::stop_token stop) {
                backup = triplebit::DatasetStore::backup_with_archive_id(
                    argv[2], argv[3], expected, copy_progress(progress, "backup"), stop);
            }, "backup timed out before publication");
            if (version || expected || archive) {
                // Emit the opt-in archive ID only after publication and sync.
                std::cout << "{\"status\":\"backed_up\",\"source_version\":";
                json_string(std::cout, backup.source_version);
                if (archive) {
                    std::cout << ",\"archive_id\":";
                    json_string(std::cout, backup.archive_id);
                }
                std::cout << ",\"graphs\":" << backup.graphs << "}\n";
            }
        } else if (command == "dataset-backup-export" && argc >= 3) {
            backup_export(argc, argv);
        } else if (command == "dataset-backup-compare-counts") {
            return compare_backup_counts(argc, argv);
        } else if (command == "dataset-backup-compare-graph") {
            return compare_backup_graph(argc, argv);
        } else if (command == "dataset-backup-list" && argc >= 3) {
            print_graph_page(argc, argv, true);
        } else if (command == "dataset-backup-verify" && argc >= 3) {
            const VerificationLimits limits(argc, argv);
            const auto limit = limits.argument_count;
            const auto verify = [&](auto action) {
                limits.verify(action, "backup verification timed out",
                    "backup verification allocation failed under address-space limit");
            };
            if (limit == 3) {
                std::size_t count = 0;
                verify([&](std::stop_token stop) {
                    count = triplebit::DatasetStore::verify_backup_receipt_usage(argv[2], {}, stop).archive.graphs;
                });
                std::cout << "verified\t" << count << " graphs\n";
            } else if (std::string_view(argv[3]) == "--graph") {
                const bool with_count = limit >= 6 && std::string_view(argv[limit - 1]) == "--with-triple-count";
                const auto [name, expected] = graph_maintenance_scope(limit - (with_count ? 1 : 0), argv, true);
                if (with_count && !expected)
                    throw std::invalid_argument("--with-triple-count requires --expect-archive-id");
                std::optional<std::uint64_t> count;
                std::string id;
                verify([&](std::stop_token stop) {
                    if (with_count) {
                        auto checked = triplebit::DatasetStore::verify_backup_graph_with_count(argv[2], name, expected, stop);
                        count = checked.triples;
                        id = std::move(checked.archive_id);
                    } else {
                        id = triplebit::DatasetStore::verify_backup_graph(argv[2], name, expected, stop);
                    }
                });
                std::ostringstream result;
                result.exceptions(std::ios::badbit | std::ios::failbit);
                result << "{\"status\":\"verified\",\"scope\":\"single_graph\",\"archive_id\":";
                json_string(result, id);
                result << ",\"graph\":";
                json_graph_name(result, name);
                if (count) result << ",\"triples\":" << *count;
                std::cout << result.str() << "}\n";
            } else {
                bool usage = false, archive_id = false, with_graph_counts = false;
                std::optional<std::size_t> restore_limit, minimum;
                std::optional<std::string_view> expected;
                for (int i = 3; i < limit; ++i) {
                    const std::string_view flag(argv[i]);
                    if (flag == "--with-archive-id" && !archive_id) archive_id = true;
                    else if (flag == "--with-receipt-usage" && !usage) usage = true;
                    else if (flag == "--with-graph-counts" && !with_graph_counts) with_graph_counts = true;
                    else if (flag == "--expect-archive-id" && !expected && i + 1 < limit && *argv[i + 1] &&
                             !std::string_view(argv[i + 1]).starts_with("--")) expected = argv[++i];
                    else if (flag == "--restore-receipt-limit" && !restore_limit && i + 1 < limit)
                        restore_limit = receipt_limit_option(argv[++i]);
                    else if (flag == "--require-receipt-headroom" && !minimum && i + 1 < limit)
                        minimum = number_option(argv[++i], std::numeric_limits<std::size_t>::max(),
                                                "expected a nonnegative receipt headroom", true);
                    else throw std::invalid_argument("invalid dataset-backup-verify option or missing archive ID");
                }
                if (archive_id && (expected || usage || minimum || with_graph_counts)) {
                    throw std::invalid_argument("--with-archive-id cannot be combined with other options");
                }
                if (restore_limit && !usage && !minimum)
                    throw std::invalid_argument("--restore-receipt-limit requires --with-receipt-usage or --require-receipt-headroom for verification");
                std::vector<triplebit::DatasetStore::GraphInfo> graph_counts;
                triplebit::DatasetStore::BackupArchiveReceiptUsage check{};
                verify([&](std::stop_token stop) {
                    using triplebit::DatasetStore;
                    if (with_graph_counts) {
                        auto inventory = DatasetStore::verify_backup_inventory(argv[2], expected, restore_limit, stop);
                        graph_counts = std::move(inventory.graphs);
                        check = std::move(inventory.usage);
                    } else {
                        check = restore_limit
                            ? DatasetStore::verify_backup_receipt_usage_for_limit(argv[2], *restore_limit, expected, stop)
                            : DatasetStore::verify_backup_receipt_usage(argv[2], expected, stop);
                    }
                });
                const auto remaining = check.used < check.restore_limit ? check.restore_limit - check.used : 0;
                if (minimum && remaining < *minimum)
                    throw std::runtime_error("insufficient write receipt headroom after restore: " +
                        std::to_string(remaining) + " available, " + std::to_string(*minimum) + " required");
                std::ostringstream buffered;
                if (limits.address_mib) buffered.exceptions(std::ios::badbit | std::ios::failbit);
                std::ostream& output = limits.address_mib ? static_cast<std::ostream&>(buffered) : std::cout;
                output << "{\"status\":\"verified\",\"archive_id\":";
                json_string(output, check.archive.archive_id);
                output << ",\"graphs\":" << check.archive.graphs;
                if (usage || minimum) {
                    output << ",\"receipt_usage_after_restore\":{\"used\":" << check.used
                              << ",\"limit\":" << check.restore_limit
                              << ",\"remaining\":" << remaining << '}';
                }
                if (minimum) output << ",\"required_receipt_headroom\":" << *minimum;
                if (with_graph_counts) {
                    output << ",\"graph_counts\":[";
                    bool first = true;
                    for (const auto& graph : graph_counts) {
                        if (!first) output << ',';
                        first = false;
                        output << "{\"graph\":";
                        json_graph_name(output, graph.name);
                        output << ",\"triples\":" << graph.triples << '}';
                    }
                    output << ']';
                }
                output << "}\n";
                if (limits.address_mib) std::cout << buffered.str();
            }
        } else if (command == "dataset-restore" && argc >= 4) {
            std::optional<std::string_view> expected;
            bool with_receipt = false, with_usage = false, progress = false;
            std::optional<std::size_t> minimum, restore_limit;
            std::chrono::milliseconds timeout{};
            for (int i = 4; i < argc; ++i) {
                const std::string_view flag(argv[i]);
                if (flag == "--with-receipt" && !with_receipt) with_receipt = true;
                else if (flag == "--progress" && !progress) progress = true;
                else if (flag == "--timeout-ms" && !timeout.count() && i + 1 < argc) timeout = copy_timeout(argv[++i]);
                else if (flag == "--with-receipt-usage" && !with_usage) with_usage = true;
                else if (flag == "--expect-archive-id" && !expected && i + 1 < argc && *argv[i + 1] &&
                         !std::string_view(argv[i + 1]).starts_with("--")) expected = argv[++i];
                else if (flag == "--require-receipt-headroom" && !minimum && i + 1 < argc) {
                    minimum = number_option(argv[++i], std::numeric_limits<std::size_t>::max(),
                                            "expected a nonnegative receipt headroom", true);
                } else if (flag == "--restore-receipt-limit" && !restore_limit && i + 1 < argc)
                    restore_limit = receipt_limit_option(argv[++i]);
                else throw std::invalid_argument("invalid dataset-restore option, duplicate, or missing value");
            }
            if (with_usage && !with_receipt)
                throw std::invalid_argument("--with-receipt-usage requires --with-receipt for restore");
            triplebit::DatasetStore::RestoreReceiptWithUsage result{};
            with_deadline(timeout, [&](std::stop_token stop) {
                result = triplebit::DatasetStore::restore_with_receipt_usage(
                    argv[2], argv[3], minimum.value_or(0), restore_limit, expected, copy_progress(progress, "restore"), stop);
            }, "restore timed out before publication");
            const auto& receipt = result.receipt;
            // Never re-read the destination to construct this receipt: another
            // writer may already have advanced it after durable publication.
            if (with_receipt) {
                std::cout << "{\"status\":\"restored\",\"archive_id\":";
                json_string(std::cout, receipt.archive_id);
                std::cout << ",\"restored_version\":";
                json_string(std::cout, receipt.restored_version);
                std::cout << ",\"graphs\":" << receipt.graphs;
                if (with_usage) {
                    std::cout << ",\"receipt_usage_after_restore\":{\"used\":" << result.used
                              << ",\"limit\":" << result.limit
                              << ",\"remaining\":" << (result.used < result.limit ? result.limit - result.used : 0)
                              << '}';
                }
                std::cout << "}\n";
            }
        } else if ((command == "hybrid-search" && argc >= 6) || (command == "dataset-hybrid-search" && argc >= 7)) {
            const bool managed = command == "dataset-hybrid-search";
            const auto vector_arg = managed ? 5 : 4;
            const auto text_arg = vector_arg + 1;
            triplebit::HybridOptions opts;
            std::optional<triplebit::Query> filter;
            std::string text_predicate;
            std::map<std::string_view, std::string_view> args;
            for (int i = text_arg + 1; i < argc; i += 2) {
                if (i + 1 == argc || !args.emplace(argv[i], argv[i+1]).second)
                    throw std::invalid_argument("missing or duplicate hybrid-search option");
            }
            for (const auto& [key, value] : args) {
                if (key == "--text-predicate") {
                    if (managed) throw std::invalid_argument("text predicate is fixed by the persisted text index");
                    text_predicate = value;
                } else if (key == "--lang") opts.language = value;
                else if (key == "--expand") opts.expand_predicate = value;
                else if (key == "--filter") {
                    with_input(value, [&](std::istream& input) { filter = triplebit::parse_query(input); });
                    opts.filter = &*filter;
                } else {
                    const auto n = value == "0" ? 0 : number_option(value, std::numeric_limits<std::size_t>::max(),
                                                                      "expected nonnegative size");
                    if (key == "--limit") opts.limit = n;
                    else if (key == "--candidates") opts.candidates = n;
                    else if (key == "--vector-budget") opts.vector_budget = n;
                    else if (key == "--depth") opts.depth = n;
                    else if (key == "--edges") opts.edges = n;
                    else throw std::invalid_argument("unknown hybrid-search option");
                }
            }
            const auto vector = std::string_view(argv[vector_arg]) == "-" ? std::vector<float>{}
                                : triplebit::parse_vector(argv[vector_arg]);
            const auto index = [&] {
                if (managed) {
                    const auto saved = triplebit::ManagedHybridIndex::open(argv[2], argv[3], argv[4]);
                    std::cerr << "version=" << saved.version() << " graph="
                              << (saved.graph().empty() ? "DEFAULT" : saved.graph()) << '\n';
                    return saved.index();
                }
                return triplebit::HybridIndex(triplebit::Store::open(argv[2]), argv[3], text_predicate);
            }();
            for (const auto& hit : index.search(argv[text_arg], vector, opts)) {
                std::cout << "hit\t" << hit.resource << '\t' << std::setprecision(17) << hit.score << '\n';
                if (hit.text) std::cout << "text\t" << hit.resource << '\t' << hit.text_rank << '\t' << hit.text->score
                    << '\t' << hit.text->predicate << '\t' << hit.text->literal << '\n';
                if (hit.embedding) std::cout << "vector\t" << hit.resource << '\t' << hit.vector_rank << '\t'
                    << hit.cosine << '\t' << hit.embedding->predicate << '\t' << hit.embedding->object << '\n';
                for (const auto& edge : hit.graph)
                    std::cout << "edge\t" << hit.resource << '\t' << edge.depth << '\t' << edge.subject
                              << '\t' << edge.predicate << '\t' << edge.object << '\n';
            }
        } else if (command == "dataset-retrieve" && argc >= 8) {
            const auto graph = std::string_view(argv[5]) == "-" ? std::string_view{} : std::string_view(argv[5]);
            const std::string_view vector_arg = argv[6], text = argv[7];
            if (vector_arg.size() > 131072) throw std::invalid_argument("evidence vector input exceeds byte limit");
            triplebit::HybridOptions opts;
            std::optional<triplebit::Query> filter;
            const std::string_view keys[] = {"--limit", "--candidates", "--vector-budget", "--edges", "--depth",
                                             "--expand", "--filter"};
            std::set<std::string_view> seen;
            for (int i = 8; i < argc; i += 2) {
                const std::string_view key = argv[i];
                if (i + 1 == argc || !seen.insert(key).second || std::find(std::begin(keys), std::end(keys), key) == std::end(keys))
                    throw std::invalid_argument("missing, duplicate or unknown evidence option");
                const std::string_view value = argv[i + 1];
                if (key == "--expand") opts.expand_predicate = value;
                else if (key == "--filter") {
                    with_input(value, [&](std::istream& input) { filter = triplebit::parse_query(input); });
                    opts.filter = &*filter;
                } else {
                    const auto n = value == "0" ? 0 : number_option(value, 100000, "expected bounded evidence size");
                    if (key == "--limit") opts.limit = n;
                    else if (key == "--candidates") opts.candidates = n;
                    else if (key == "--vector-budget") opts.vector_budget = n;
                    else if (key == "--edges") opts.edges = n;
                    else opts.depth = n;
                }
            }
            const auto vector = vector_arg == "-" ? std::vector<float>{} : triplebit::parse_vector(vector_arg);
            const auto index = triplebit::ManagedHybridIndex::open(argv[2], argv[3], argv[4]);
            const auto result = index.retrieve(graph, text, vector, opts);
            const auto put = [](std::string_view value) { json_string(std::cout, value); };
            const auto maybe_string = [&](const std::optional<std::string>& value) {
                if (value) put(*value); else std::cout << "null";
            };
            const auto maybe_offset = [](const std::optional<std::size_t>& value) {
                if (value) std::cout << *value; else std::cout << "null";
            };
            const auto edge_json = [&](const triplebit::GraphEvidence& edge) {
                std::cout << "{\"subject\":";
                put(edge.subject);
                std::cout << ",\"predicate\":";
                put(edge.predicate);
                std::cout << ",\"object\":";
                put(edge.object);
                std::cout << ",\"depth\":" << edge.depth << '}';
            };
            std::cout << std::setprecision(17) << "{\"version\":";
            put(result.version);
            std::cout << ",\"graph\":";
            if (result.graph.empty()) std::cout << "null"; else put(result.graph);
            std::cout << ",\"hits\":[";
            bool comma = false;
            for (const auto& item : result.hits) {
                if (comma) std::cout << ',';
                comma = true;
                const auto& hit = item.ranked;
                const auto& source = item.source;
                std::cout << "{\"resource\":";
                put(hit.resource);
                std::cout << ",\"score\":" << hit.score << ",\"text_rank\":" << hit.text_rank
                          << ",\"vector_rank\":" << hit.vector_rank << ",\"cosine\":";
                if (hit.vector_rank) std::cout << hit.cosine; else std::cout << "null";
                std::cout << ",\"text\":";
                if (hit.text) edge_json({hit.resource, hit.text->predicate, hit.text->literal, 0});
                else std::cout << "null";
                std::cout << ",\"embedding\":";
                if (hit.embedding) edge_json(*hit.embedding); else std::cout << "null";
                std::cout << ",\"edges\":[";
                for (std::size_t i = 0; i < hit.graph.size(); ++i) {
                    if (i) std::cout << ',';
                    edge_json(hit.graph[i]);
                }
                std::cout << "],\"paths\":[";
                for (std::size_t i = 0; i < item.paths.size(); ++i) {
                    if (i) std::cout << ',';
                    const auto& path = item.paths[i];
                    std::cout << "{\"target\":";
                    put(path.target);
                    std::cout << ",\"edge_indices\":[";
                    for (std::size_t j = 0; j < path.edge_indices.size(); ++j) {
                        if (j) std::cout << ',';
                        std::cout << path.edge_indices[j];
                    }
                    std::cout << "]}";
                }
                std::cout << "],\"source\":{\"state\":";
                put(source.state);
                std::cout << ",\"reason\":";
                if (source.reason.empty()) std::cout << "null"; else put(source.reason);
                std::cout << ",\"document\":";
                maybe_string(source.document);
                std::cout << ",\"revision\":";
                maybe_string(source.revision);
                std::cout << ",\"representation\":";
                maybe_string(source.representation);
                std::cout << ",\"start\":";
                maybe_offset(source.start);
                std::cout << ",\"end\":";
                maybe_offset(source.end);
                std::cout << ",\"quote\":";
                maybe_string(source.quote);
                std::cout << "}}";
            }
            std::cout << "]}\n";
        } else if (command == "dataset-index-status" && argc == 5) {
            const std::string_view kind = argv[3];
            if (kind != "text" && kind != "vector") throw std::invalid_argument("index kind must be text or vector");
            const auto status = kind == "text" ? triplebit::ManagedTextIndex::status(argv[2], argv[4])
                                               : triplebit::ManagedVectorIndex::status(argv[2], argv[4]);
            const auto nullable = [](std::string_view value) {
                if (value.empty()) std::cout << "null";
                else json_string(std::cout, value);
            };
            std::cout << "{\"kind\":";
            json_string(std::cout, kind);
            std::cout << ",\"state\":";
            json_string(std::cout, status.current() ? "current" : "stale");
            std::cout << ",\"dataset_version\":";
            json_string(std::cout, status.dataset_version);
            std::cout << ",\"index_version\":";
            json_string(std::cout, status.index_version);
            std::cout << ",\"graph\":";
            nullable(status.graph);
            std::cout << ",\"predicate\":";
            nullable(status.predicate);
            std::cout << ",\"entries\":" << status.entries << ",\"dimensions\":";
            if (kind == "text") std::cout << "null";
            else std::cout << status.dimensions;
            std::cout << ",\"has_wal_coverage\":" << (status.has_wal_coverage ? "true" : "false") << "}\n";
        } else if (command == "dataset-text-index" && argc >= 4) {
            std::optional<std::string> graph, predicate;
            for (int i = 4; i < argc; i += 2) {
                if (i + 1 == argc || !*argv[i + 1]) throw std::invalid_argument("missing text index option value");
                const std::string_view option = argv[i];
                if (option == "--graph" && !graph) graph = argv[i + 1];
                else if (option == "--predicate" && !predicate) predicate = argv[i + 1];
                else throw std::invalid_argument("unexpected or duplicate text index option");
            }
            const auto index = triplebit::ManagedTextIndex::build(argv[2], argv[3], graph.value_or(""), predicate.value_or(""));
            std::cout << "{\"version\":";
            json_string(std::cout, index.version());
            std::cout << ",\"graph\":";
            if (index.graph().empty()) std::cout << "null";
            else json_string(std::cout, index.graph());
            std::cout << ",\"documents\":" << index.index().size() << "}\n";
        } else if (command == "dataset-text-refresh" && argc == 5) {
            std::size_t changed = 0;
            const auto next = triplebit::ManagedTextIndex::refresh(argv[2], argv[3], argv[4], &changed);
            std::cout << "{\"version\":";
            json_string(std::cout, next.version());
            std::cout << ",\"changed_subjects\":" << changed << ",\"documents\":" << next.index().size() << "}\n";
        } else if (command == "dataset-text-search" && argc >= 5) {
            std::optional<std::size_t> limit;
            std::optional<std::string_view> language;
            for (int i = 5; i < argc; i += 2) {
                if (i + 1 == argc) throw std::invalid_argument("missing text-search option value");
                const std::string_view option = argv[i];
                if (option == "--limit" && !limit)
                    limit = number_option(argv[i + 1], std::numeric_limits<std::size_t>::max(), "expected a positive limit");
                else if (option == "--lang" && !language) language = argv[i + 1];
                else throw std::invalid_argument("unexpected or duplicate text-search option");
            }
            const auto index = triplebit::ManagedTextIndex::open(argv[2], argv[3]);
            const auto result = index.index().search(argv[4], limit.value_or(10), language.value_or(""));
            for (const auto& hit : result.hits)
                std::cout << hit.resource << '\t' << std::setprecision(17) << hit.score
                          << '\t' << hit.predicate << '\t' << hit.literal << '\n';
        } else if (command == "text-search" && argc >= 4) {
            std::optional<std::size_t> limit;
            std::optional<std::string_view> language, predicate;
            for (int i = 4; i < argc; i += 2) {
                if (i + 1 == argc) throw std::invalid_argument("missing text-search option value");
                const std::string_view option = argv[i];
                if (option == "--limit" && !limit)
                    limit = number_option(argv[i + 1], std::numeric_limits<std::size_t>::max(), "expected a positive limit");
                else if (option == "--lang" && !language) language = argv[i + 1];
                else if (option == "--predicate" && !predicate) predicate = argv[i + 1];
                else throw std::invalid_argument("unknown or duplicate text-search option");
            }
            const triplebit::TextIndex index(triplebit::Store::open(argv[2]), predicate.value_or(""));
            const auto result = index.search(argv[3], limit.value_or(10), language.value_or(""));
            for (const auto& hit : result.hits)
                std::cout << hit.resource << '\t' << std::setprecision(17) << hit.score
                          << '\t' << hit.predicate << '\t' << hit.literal << '\n';
        } else if (command == "dataset-vector-index" && (argc == 5 || argc == 7)) {
            std::string graph;
            if (argc == 7) {
                if (std::string_view(argv[5]) != "--graph" || !*argv[6])
                    throw std::invalid_argument("expected --graph '<iri>'");
                graph = argv[6];
            }
            const auto index = triplebit::ManagedVectorIndex::build(argv[2], argv[3], argv[4], std::move(graph));
            std::cout << "{\"version\":";
            json_string(std::cout, index.version());
            std::cout << ",\"graph\":";
            if (index.graph().empty()) std::cout << "null";
            else json_string(std::cout, index.graph());
            std::cout << ",\"vectors\":" << index.index().size()
                      << ",\"dimensions\":" << index.index().dimensions() << "}\n";
        } else if (command == "dataset-vector-refresh" && argc == 5) {
            std::size_t changed = 0;
            const auto next = triplebit::ManagedVectorIndex::refresh(argv[2], argv[3], argv[4], &changed);
            std::cout << "{\"version\":";
            json_string(std::cout, next.version());
            std::cout << ",\"changed_subjects\":" << changed << ",\"vectors\":" << next.index().size()
                      << ",\"dimensions\":" << next.index().dimensions() << "}\n";
        } else if ((command == "vector-search" || command == "dataset-vector-search") && argc >= 5) {
            std::optional<std::size_t> limit, candidates;
            for (int i = 5; i < argc; i += 2) {
                if (i + 1 == argc) throw std::invalid_argument("missing vector-search option value");
                const std::string_view option = argv[i];
                const auto n = number_option(argv[i + 1], std::numeric_limits<std::size_t>::max(), "expected a positive size");
                if (option == "--limit" && !limit) limit = n;
                else if (option == "--candidates" && !candidates) candidates = n;
                else throw std::invalid_argument("unknown or duplicate vector-search option");
            }
            const auto query = triplebit::parse_vector(argv[4]);
            const auto index = [&] {
                if (command == "dataset-vector-search")
                    return triplebit::ManagedVectorIndex::open(argv[2], argv[3]).index();
                return triplebit::VectorIndex(triplebit::Store::open(argv[2]), argv[3]);
            }();
            const auto result = candidates ? index.nearest_approximate(query, limit.value_or(10), *candidates)
                                           : index.nearest(query, limit.value_or(10));
            for (const auto& hit : result.hits)
                std::cout << hit.resource << '\t' << std::setprecision(17) << hit.score << '\n';
        } else if (command == "analyze" && argc == 3) {
            const auto count = triplebit::Store::analyze(argv[2]);
            std::cout << "analyzed\t" << count << " predicates\n";
        } else if (command == "verify" && argc == 3) {
            const auto count = triplebit::Store::verify(argv[2]);
            std::cout << "verified\t" << count << " triples\n";
        } else if (command == "backup" && argc == 4) {
            triplebit::Store::backup(argv[2], argv[3]);
        } else if (command == "restore" && argc == 4) {
            triplebit::Store::restore(argv[2], argv[3]);
        } else if ((command == "insert" || command == "delete") && argc >= 4) {
            const auto memory = query_options(argc, argv, 4, false).memory;
            const auto edit = command == "insert" ? triplebit::Store::Edit::Insert : triplebit::Store::Edit::Delete;
            with_input(argv[3], [&](std::istream& input) {
                const auto changed = triplebit::Store::edit_snapshot(argv[2], input, edit, memory);
                std::cerr << (command == "insert" ? "inserted " : "deleted ") << changed << " triples\n";
            });
        } else if (command == "update" && argc >= 5) {
            const auto memory = query_options(argc, argv, 5, false).memory;
            if (std::string_view(argv[3]) == "-" && std::string_view(argv[4]) == "-") {
                throw std::invalid_argument("only one update input can use stdin");
            }
            with_input(argv[3], [&](std::istream& deletions) {
                with_input(argv[4], [&](std::istream& insertions) {
                    const auto result = triplebit::Store::update_snapshot(argv[2], deletions, insertions, memory);
                    std::cerr << "deleted " << result.deleted << ", inserted " << result.inserted << " triples\n";
                });
            });
        } else if (argc >= 4 && (command == "query" || command == "dataset-query" ||
                   command == "explain" || command == "dataset-explain" || command == "profile" ||
                   command == "dataset-profile" || command == "dataset-backup-query" || command == "protocol-query")) {
            const bool explaining = command == "explain" || command == "dataset-explain";
            const bool profiling = command == "profile" || command == "dataset-profile";
            const bool backup_query = command == "dataset-backup-query";
            const bool managed = command.starts_with("dataset-");
            const auto read_scope = backup_query ? CatalogReadScope::Backup :
                                    managed ? CatalogReadScope::Managed : CatalogReadScope::None;
            const auto options = query_options(argc, argv, 4, true, false,
                                               command == "query" || command == "dataset-query" || backup_query,
                                               MaintenanceDetail::None, managed && !backup_query, read_scope);
            if (backup_query && !options.read_graph)
                throw std::invalid_argument("dataset-backup-query requires --graph DEFAULT or a named graph");
            if (options.output && std::string_view(argv[3]) != "-" && std::filesystem::exists(*options.output) &&
                std::filesystem::equivalent(argv[3], *options.output))
                throw std::invalid_argument("query output must not overwrite the query input file");
            if (explaining && options.timeout.count() != 0) {
                throw std::invalid_argument("--timeout-ms applies to query and profile");
            }
            const auto threads = options.threads;
            if (options.join && (command != "profile" || threads != 1 || !options.named_graphs.empty()))
                throw std::invalid_argument("--join requires a single-graph, single-worker profile");
            if (managed && (options.memory || !options.named_graphs.empty()))
                throw std::invalid_argument(std::string(command) +
                    " opens the complete managed dataset in memory and does not accept snapshot overrides");
            auto graph = managed ? triplebit::Store{} : open_for_query(argv[2], options);
            const auto open_store = [&](std::stop_token stop) {
                using triplebit::DatasetStore;
                if (!managed) return triplebit::Dataset(graph);
                if (backup_query)
                    return triplebit::Dataset(DatasetStore::open_backup_graph(argv[2], *options.read_graph,
                                                                            options.read_version, stop));
                if (options.read_graph)
                    return triplebit::Dataset(DatasetStore::open_graph(
                        argv[2], *options.read_graph, options.graph_workspace, options.read_version, stop));
                if (options.graph_workspace && (options.read_version || stop.stop_possible()))
                    return DatasetStore::open_versioned_disk(
                        argv[2], options.graph_workspace, options.read_version, stop).first;
                if (options.read_version || (stop.stop_possible() && !options.graph_workspace))
                    return DatasetStore::open_eager(argv[2], options.read_version, stop);
                if (options.graph_workspace) return DatasetStore::open_disk(argv[2], options.graph_workspace);
                return DatasetStore::open(argv[2]);
            };
            const bool measure_preparation = profiling && managed;
            using ProfileClock = std::chrono::steady_clock;
            ProfileClock::duration open_elapsed{}, parse_elapsed{};
            const auto with_store = [&](std::stop_token stop, const auto& action) {
                const auto open_start = measure_preparation ? ProfileClock::now() : ProfileClock::time_point{};
                auto store = open_store(stop);
                for (const auto& [name, path] : options.named_graphs)
                    store.add_graph(name, open_for_query(path.c_str(), options));
                if (!measure_preparation) {
                    with_input(argv[3], [&](std::istream& input) { action(store, triplebit::parse_query(input)); });
                    return;
                }
                const auto parse_start = ProfileClock::now();
                open_elapsed = parse_start - open_start;
                with_input(argv[3], [&](std::istream& input) {
                    const auto query = triplebit::parse_query(input);
                    parse_elapsed = ProfileClock::now() - parse_start;
                    action(store, query);
                });
            };
            const auto execute = [&](triplebit::Dataset& store, const triplebit::Query& query, std::stop_token stop) {
                if (explaining) {
                    const auto plan = store.explain(query, threads);
                    if (managed) {
                        std::cout << (options.read_graph ? "scope=managed-single-graph" : "scope=managed-dataset")
                                  << " query_executed=false\n";
                        if (plan.strategy == triplebit::QueryPlan::Strategy::Algebra)
                            std::cout << "algebra_operator_estimates=unavailable\n";
                    }
                    print_plan(std::cout, query, plan);
                } else {
                    if (command == "protocol-query") {
                        const auto result = protocol_query(store, query, threads, stop,
                            [](std::string_view text) { std::cout << text; });
                        std::cerr << "workspace=" << result.workspace << " spill=" << result.spill << '\n'
                                  << "response_type=" << result.media << '\n';
                    } else if (profiling) {
                        const auto emit = query.returns_graph() ? print_triple : print_row;
                        const auto profile = options.join ? graph.profile_join(query, *options.join, emit, stop)
                                                          : store.profile(query, emit, threads, stop, managed);
                        if (query.form == triplebit::Query::Form::Ask) {
                            std::cout << (profile.output_rows != 0 ? "true" : "false") << '\n';
                        }
                        if (managed) {
                            std::cerr << (options.read_graph ? "scope=managed-single-graph" : "scope=managed-dataset")
                                      << " query_executed=true\n";
                            using std::chrono::duration_cast;
                            using std::chrono::nanoseconds;
                            std::cerr << "dataset_open_elapsed_ns=" << duration_cast<nanoseconds>(open_elapsed).count()
                                      << '\n' << "query_parse_elapsed_ns=" << duration_cast<nanoseconds>(parse_elapsed).count()
                                      << '\n';
                            if (profile.plan.strategy == triplebit::QueryPlan::Strategy::Algebra) {
                                const auto has_estimates = std::any_of(profile.operators.begin(), profile.operators.end(),
                                    [](const auto& node) { return node.scan_candidate_upper_bound.has_value(); });
                                std::cerr << "algebra_operator_estimates="
                                          << (has_estimates ? "indexed-scans-only" : "unavailable")
                                          << " graph_operator_details="
                                          << (profile.operators.empty() ? "unavailable" : "available")
                                          << " projection_operator_details=unavailable\n";
                            } else {
                                std::cerr << "operator_elapsed_ns=unavailable\n";
                            }
                        }
                        print_profile(std::cerr, query, profile);
                    } else {
                        const auto render = [&](std::ostream& out) {
                            switch (options.format) {
                                case QueryOptions::Format::Csv: print_csv(store, query, threads, stop, out); break;
                                case QueryOptions::Format::Xml: print_xml(store, query, threads, stop, out); break;
                                case QueryOptions::Format::Json: print_json(store, query, threads, stop, out); break;
                                case QueryOptions::Format::Tsv: print_tsv(store, query, threads, stop, out); break;
                                case QueryOptions::Format::Native: print_query(store, query, threads, stop, out); break;
                            }
                        };
                        if (options.output) write_export(argv[2], options.output, render, stop);
                        else render(std::cout);
                    }
                }
            };
            // Budget opening and validating the input as well as execution.
            // Checks are cooperative, not an interrupt for blocking I/O.
            if (managed && options.timeout.count()) {
                with_deadline(options.timeout, [&](std::stop_token stop) {
                    with_store(stop, [&](auto& store, const auto& query) { execute(store, query, stop); });
                });
            } else {
                with_store({}, [&](auto& store, const auto& query) {
                    if (explaining) execute(store, query, {});
                    else with_deadline(options.timeout, [&](std::stop_token stop) { execute(store, query, stop); });
                });
            }
        } else if (command == "info" && argc >= 3) {
            std::cout << "triples\t" << open_for_query(argv[2], query_options(argc, argv, 3, false)).size() << '\n';
        } else {
            usage(std::cerr);
            return 2;
        }
        std::cout.flush();
        if (!std::cout) throw std::runtime_error("output write failed");
    } catch (const triplebit::StaleDatasetVersion& error) {
        std::cerr << "triplebit: " << error.what() << '\n';
        return 4;
    } catch (const triplebit::ShaclViolation& error) {
        print_shacl_report(std::cerr, error.violations());
        return 3;
    } catch (const std::exception& error) {
        std::cerr << "triplebit: " << error.what() << '\n';
        return 1;
    }
}
