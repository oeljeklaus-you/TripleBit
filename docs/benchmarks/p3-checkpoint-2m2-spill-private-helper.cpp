// Private diagnostic driver, not a shipped command. Calls the same native
// bounded checkpoint and captures the internal trace on success or refusal.
#include <triplebit.hpp>
#include "storage/checkpoint_diagnostic.hpp"
#include <chrono>
#include <condition_variable>
#include <iostream>
#include <mutex>
#include <stdexcept>
#include <string_view>
#include <thread>

using triplebit::detail::CheckpointDiagnostic;
using triplebit::detail::CheckpointDiagnosticScope;
using triplebit::detail::checkpoint_phase_names;

void print_trace(std::ostream& out, CheckpointDiagnostic& trace, std::string_view outcome,
                 const triplebit::DatasetStore::CheckpointResult* result) {
    trace.finish();
    out << "{\"outcome\":\"" << outcome << "\",\"phase\":\""
        << checkpoint_phase_names[static_cast<std::size_t>(trace.phase)]
        << "\",\"partial_wall_ns\":" << trace.total_ns
        << ",\"attempts\":" << trace.attempts << ",\"staged_graphs\":" << trace.staged_graphs
        << ",\"replay_operations\":" << trace.replay_operations
        << ",\"examined_changes\":" << trace.examined_changes
        << ",\"effective_changes\":" << trace.effective_changes
        << ",\"spill_graphs\":" << trace.spill_graphs
        << ",\"phase_wall_ns\":{";
    for (std::size_t i=0;i<checkpoint_phase_names.size();++i) {
        if(i)out << ',';
        out << '\"' << checkpoint_phase_names[i] << "\":" << trace.elapsed_ns[i];
    }
    out << "}";
    if(result) {
        out << ",\"compacted_graphs\":" << result->timing.compacted_graphs
            << ",\"native_total_ns\":" << result->timing.total_ns
            << ",\"deferred\":" << (result->deferred?"true":"false")
            << ",\"native_attempts\":[";
        for(std::size_t i=0;i<result->timing.attempt_count;++i) {
            if(i)out<<',';
            auto& a=result->timing.attempts[i];
            out << "{\"graph_open_replay_ns\":" << a.graph_open_replay_ns
                << ",\"encode_ns\":" << a.encode_ns
                << ",\"snapshot_sync_ns\":" << a.snapshot_sync_ns
                << ",\"catalog_publish_ns\":" << a.catalog_publish_ns << '}';
        }
        out<<']';
    }
    out << "}\n";
}

int main(int argc,char** argv) {
    if(argc!=3 || std::string_view(argv[1])!="dataset-checkpoint")return 2;
    std::stop_source cancellation;
    CheckpointDiagnostic trace;
    CheckpointDiagnosticScope scope(&trace);
    std::jthread timer([&](std::stop_token stop){
        std::mutex mutex;
        std::condition_variable_any wake;
        std::unique_lock lock(mutex);
        wake.wait_for(lock,stop,std::chrono::milliseconds(120000),[]{return false;});
        if(!stop.stop_requested())cancellation.request_stop();
    });
    try {
        auto result=triplebit::DatasetStore::checkpoint_interruptible(argv[2],64*1024*1024,
            triplebit::DatasetStore::CheckpointPolicy::EnsureProgress, {}, {}, {}, {}, cancellation.get_token());
        print_trace(std::cout,trace,"completed",&result);
        return result.deferred?75:0;
    } catch(const std::runtime_error& error) {
        print_trace(std::cerr,trace,"refused",nullptr);
        if(cancellation.stop_requested() && std::string_view(error.what())=="query cancelled")
            std::cerr<<"triplebit: checkpoint timed out before publication\n";
        else std::cerr<<"triplebit: "<<error.what()<<'\n';
        return 1;
    }
}
