#pragma once

#include "../storage/checkpoint_diagnostic.hpp"

#include <sstream>
#include <string>

namespace triplebit::detail {

// Serialize at most one complete, atomic observer record. The full form is
// unchanged for regular files and sufficiently large PIPE_BUF. The compact
// form keeps the current phase and exact remaining wall as an explicitly
// marked aggregate; it does not imply measurements for individual omitted
// stages. Returning empty means even the compact form cannot fit.
inline std::string checkpoint_diagnostic_json(const CheckpointDiagnostic& trace, std::size_t limit) {
    const auto phase = static_cast<std::size_t>(trace.phase);
    if (phase >= checkpoint_phase_names.size() || trace.elapsed_ns[phase] > trace.total_ns)
        return {};
    const auto render = [&](bool compact) {
        std::ostringstream line;
        line << "{\"event\":\"checkpoint_timeout_phase\",\"phase\":\""
             << checkpoint_phase_names[phase]
             << "\",\"partial_wall_ns\":" << trace.total_ns
             << ",\"attempts\":" << trace.attempts << ",\"staged_graphs\":" << trace.staged_graphs
             << ",\"replay_operations\":" << trace.replay_operations
             << ",\"examined_changes\":" << trace.examined_changes
             << ",\"effective_changes\":" << trace.effective_changes
             << ",\"spill_graphs\":" << trace.spill_graphs;
        if (compact) line << ",\"detail_truncated\":true";
        line << ",\"phase_wall_ns\":{";
        if (compact) {
            line << '\"' << checkpoint_phase_names[phase] << "\":" << trace.elapsed_ns[phase]
                 << ",\"other_phases\":" << (trace.total_ns - trace.elapsed_ns[phase]);
        } else {
            for (std::size_t i = 0; i < checkpoint_phase_names.size(); ++i) {
                if (i) line << ',';
                line << '\"' << checkpoint_phase_names[i] << "\":" << trace.elapsed_ns[i];
            }
        }
        line << "}}\n";
        return line.str();
    };
    auto line = render(false);
    if (line.size() <= limit) return line;
    line = render(true);
    if (line.size() <= limit) return line;
    return {};
}

} // namespace triplebit::detail
