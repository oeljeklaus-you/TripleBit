#pragma once

// Private single-calling-thread path/service discriminator; not a product API.
#ifdef TRIPLEBIT_PRIVATE_ADAPTIVE_TAIL_TRACE
#ifndef __linux__
#error TRIPLEBIT_PRIVATE_ADAPTIVE_TAIL_TRACE is a Linux-only diagnostic
#endif
#include <array>
#include <cstdint>
#include <ctime>
#include <limits>
#include <ostream>
#include <triplebit.hpp>

namespace triplebit::detail {
#define TB_TAIL_WORK_FIELDS(X) \
    X(cursor_resets) X(merge_admitted) X(merge_bucket_calls) \
    X(merge_candidate_nonzero) X(merge_other_pulls) X(merge_matches) \
    X(fallback_candidate_nonzero) X(selected_buckets) X(range_calls) \
    X(cursor_emitted) X(describe_calls) X(describe_buckets) \
    X(degree_calls) X(degree_compressed_calls) X(degree_code_bytes) \
    X(iterator_calls) X(iterator_code_bytes)

struct AdaptiveTailTrace {
    enum class Mark : std::size_t {
        InputRead, BeforeArm, ActionEnter, Parsed, QueryDone, ActionExit,
        DeadlineReturned, BeforeFlush, AfterFlush, Count
    };
    struct Stamp { std::uint64_t wall = 0, cpu = 0; bool wall_valid = false, cpu_valid = false; };
    struct Work {
#define TB_FIELD(field) std::uint64_t field = 0;
        TB_TAIL_WORK_FIELDS(TB_FIELD)
#undef TB_FIELD
    };
    std::array<Stamp, static_cast<std::size_t>(Mark::Count)> stamps{};
    Work non_describe, describe;
    bool describing = false;
    std::uint64_t sequence = 0, version = 0, output_bytes = 0;
    std::uint64_t planned_strategy = 0, actual_strategy = 0, workers = 0,
        plan_patterns = 0, runtime_patterns = 0, solutions = 0, output_rows = 0,
        estimated_rows = 0, plan_so_chunks = 0, plan_os_chunks = 0,
        probe_opens = 0, probe_rows = 0, probe_chunks = 0, probe_decoded_bytes = 0,
        column_batches = 0, column_input_rows = 0, column_selected_rows = 0,
        profile_elapsed_ns = 0, profile_planning_ns = 0, profile_scan_ns = 0,
        profile_project_ns = 0, profile_output_ns = 0, profile_other_ns = 0;

    static bool clock_value(clockid_t kind, std::uint64_t& v) noexcept {
        timespec ts{};
        if (::clock_gettime(kind, &ts) != 0 || ts.tv_sec < 0 ||
            ts.tv_nsec < 0 || ts.tv_nsec >= 1000000000) return false;
        const auto sec = static_cast<std::uint64_t>(ts.tv_sec);
        if (sec > std::numeric_limits<std::uint64_t>::max() / 1000000000ULL - 1) return false;
        v = sec * 1000000000ULL + static_cast<std::uint64_t>(ts.tv_nsec);
        return true;
    }
    void mark(Mark phase) noexcept {
        auto& stamp = stamps[static_cast<std::size_t>(phase)];
        stamp.wall_valid = clock_value(CLOCK_MONOTONIC, stamp.wall);
        stamp.cpu_valid = clock_value(CLOCK_THREAD_CPUTIME_ID, stamp.cpu);
    }
    Work& work() noexcept { return describing ? describe : non_describe; }
    void capture(const QueryProfile& p) noexcept {
        planned_strategy = static_cast<std::uint64_t>(p.plan.strategy);
        actual_strategy = static_cast<std::uint64_t>(p.actual_strategy);
        workers = p.workers; plan_patterns = p.plan.patterns.size();
        runtime_patterns = p.patterns.size(); solutions = p.solutions; output_rows = p.output_rows;
        if (!p.plan.patterns.empty()) {
            const auto& x = p.plan.patterns.front();
            estimated_rows = x.estimated_rows; plan_so_chunks = x.so_chunks; plan_os_chunks = x.os_chunks;
        }
        if (!p.patterns.empty()) {
            const auto& x = p.patterns.front().probe;
            probe_opens = x.opens; probe_rows = x.rows; probe_chunks = x.chunks; probe_decoded_bytes = x.decoded_bytes;
        }
        column_batches = p.column_batches; column_input_rows = p.column_input_rows; column_selected_rows = p.column_selected_rows;
        profile_elapsed_ns = p.timing.elapsed_ns;
        const auto phase = [&](QueryProfile::Phase f) { return p.timing.phase_ns[static_cast<std::size_t>(f)]; };
        profile_planning_ns = phase(QueryProfile::Phase::Planning); profile_scan_ns = phase(QueryProfile::Phase::Scan);
        profile_project_ns = phase(QueryProfile::Phase::Project); profile_output_ns = phase(QueryProfile::Phase::Output);
        profile_other_ns = phase(QueryProfile::Phase::Other);
    }
    static void write_work(std::ostream& os, const Work& work) {
        bool first = true; os << '{';
#define TB_WRITE(field) do { if (!first) os << ','; first = false; os << "\"" #field "\":" << work.field; } while (false);
        TB_TAIL_WORK_FIELDS(TB_WRITE)
#undef TB_WRITE
        os << '}';
    }
    void json(std::ostream& os) const {
        os << "{\"kind\":\"adaptive-tail-trace-v1\",\"sequence\":" << sequence
           << ",\"version\":" << version << ",\"output_bytes\":" << output_bytes
           << ",\"marks\":[";
        bool first = true;
        for (const auto& s : stamps) {
            if (!first) os << ',';
            first = false;
            os << "{\"wall_valid\":" << (s.wall_valid ? 1 : 0) << ",\"cpu_valid\":" << (s.cpu_valid ? 1 : 0)
               << ",\"wall_ns\":" << s.wall << ",\"calling_thread_cpu_ns\":" << s.cpu << '}';
        }
        os << "],\"non_describe\":"; write_work(os, non_describe);
        os << ",\"describe\":"; write_work(os, describe);
        os << ",\"profile\":{";
#define TB_PROFILE(field) os << "\"" #field "\":" << field << ',';
        TB_PROFILE(planned_strategy) TB_PROFILE(actual_strategy) TB_PROFILE(workers) TB_PROFILE(plan_patterns)
        TB_PROFILE(runtime_patterns) TB_PROFILE(solutions) TB_PROFILE(output_rows) TB_PROFILE(estimated_rows)
        TB_PROFILE(plan_so_chunks) TB_PROFILE(plan_os_chunks) TB_PROFILE(probe_opens) TB_PROFILE(probe_rows)
        TB_PROFILE(probe_chunks) TB_PROFILE(probe_decoded_bytes) TB_PROFILE(column_batches)
        TB_PROFILE(column_input_rows) TB_PROFILE(column_selected_rows) TB_PROFILE(profile_elapsed_ns)
        TB_PROFILE(profile_planning_ns) TB_PROFILE(profile_scan_ns) TB_PROFILE(profile_project_ns) TB_PROFILE(profile_output_ns)
#undef TB_PROFILE
        os << "\"profile_other_ns\":" << profile_other_ns << "}}\n";
    }
};
#undef TB_TAIL_WORK_FIELDS

inline thread_local AdaptiveTailTrace* adaptive_tail_trace = nullptr;
struct AdaptiveTailScope {
    AdaptiveTailTrace* previous;
    explicit AdaptiveTailScope(AdaptiveTailTrace* current) noexcept : previous(adaptive_tail_trace) {
        adaptive_tail_trace = current;
    }
    ~AdaptiveTailScope() { adaptive_tail_trace = previous; }
    AdaptiveTailScope(const AdaptiveTailScope&) = delete;
    AdaptiveTailScope& operator=(const AdaptiveTailScope&) = delete;
};
struct AdaptiveDescribeScope {
    AdaptiveTailTrace* trace = adaptive_tail_trace;
    bool previous = trace ? trace->describing : false;
    AdaptiveDescribeScope() noexcept { if (trace) trace->describing = true; }
    ~AdaptiveDescribeScope() { if (trace) trace->describing = previous; }
    AdaptiveDescribeScope(const AdaptiveDescribeScope&) = delete;
    AdaptiveDescribeScope& operator=(const AdaptiveDescribeScope&) = delete;
};
}
#define TB_ADAPTIVE_TAIL_INC(field) do { if (auto* t = ::triplebit::detail::adaptive_tail_trace) ++t->work().field; } while (false)
#endif
