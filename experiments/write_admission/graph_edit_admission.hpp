#pragma once

#include <triplebit.hpp>

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <filesystem>
#include <istream>
#include <list>
#include <map>
#include <mutex>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>

namespace triplebit::experimental {

// Source-only, process-local wrapper for explicit, blind single-graph edits.
class GraphEditAdmission {
public:
    struct Full : std::runtime_error {
        Full() : std::runtime_error("graph edit waiting queue is full") {}
    };
    struct Cancelled : std::runtime_error {
        Cancelled() : std::runtime_error("graph edit cancelled before admission") {}
    };
    struct Conflict : std::runtime_error {
        using std::runtime_error::runtime_error;
    };
    struct State { bool active; std::size_t waiting; };
    struct Timing {
        std::chrono::steady_clock::duration admission_wait{};
        std::chrono::steady_clock::duration commit_call{};
    };

    GraphEditAdmission(const std::filesystem::path& dir, const std::vector<std::string>& allowed,
                       std::size_t max_waiters, std::size_t graph_workspace = 0)
        : root_(std::filesystem::canonical(dir)), capacity_(max_waiters), workspace_(graph_workspace) {
        if (allowed.empty() || allowed.size() > 64 || capacity_ > 1024)
            throw std::invalid_argument("unbounded graph edit admission configuration");
        const auto registered = DatasetStore::list_graphs(root_);
        for (const auto& name : allowed) {
            if (std::find(registered.begin(), registered.end(), name) == registered.end())
                throw std::invalid_argument("allowlist requires exact existing graph names");
            if (!lanes_.try_emplace(name).second)
                throw std::invalid_argument("duplicate graph edit admission lane");
        }
    }

    GraphEditAdmission(const GraphEditAdmission&) = delete;
    GraphEditAdmission& operator=(const GraphEditAdmission&) = delete;

    State status(std::string_view graph) {
        auto& lane = find(graph);
        std::lock_guard lock(lane.mutex);
        return {lane.active, lane.waiting.size()};
    }

    // Timings are optional and meaningful only after a successful return.
    // Ordinary edits make no clock calls.
    Store::UpdateResult apply(std::string_view graph, std::istream& deletions, std::istream& additions,
                              std::stop_token stop = {}, Timing* timing = nullptr) {
        using Clock = std::chrono::steady_clock;
        const auto entry = lanes_.find(graph);
        if (entry == lanes_.end()) throw std::invalid_argument("graph is not in the admission allowlist");
        const auto arrival = timing ? Clock::now() : Clock::time_point{};
        Ticket ticket(entry->second, capacity_, stop);
        const auto admitted = timing ? Clock::now() : Clock::time_point{};
        auto tx = DatasetStore::begin_graph_edits(root_, workspace_);
        tx.apply(entry->first, deletions, Store::Edit::Delete);
        tx.apply(entry->first, additions, Store::Edit::Insert);
        const auto committing = timing ? Clock::now() : Clock::time_point{};
        try {
            auto result = tx.commit();
            if (timing) *timing = {admitted - arrival, Clock::now() - committing};
            return result;
        } catch (const std::runtime_error& error) {
            // This is the native managed conflict diagnostic. Other errors,
            // including uncertain durability failures, are never translated or retried.
            if (std::string_view(error.what()).starts_with("dataset transaction conflict: "))
                throw Conflict(error.what());
            throw;
        }
    }

private:
    struct Waiter {};
    struct Lane {
        std::mutex mutex;
        std::condition_variable_any changed;
        std::list<Waiter> waiting;
        bool active = false;
    };
    class Ticket {
    public:
        Ticket(Lane& lane, std::size_t capacity, std::stop_token stop) : lane_(lane) {
            std::unique_lock lock(lane_.mutex);
            if (stop.stop_requested()) throw Cancelled();
            if (!lane_.active && lane_.waiting.empty()) {
                lane_.active = true;
                return;
            }
            if (lane_.waiting.size() >= capacity) throw Full();
            const auto slot = lane_.waiting.emplace(lane_.waiting.end());
            bool ready;
            try {
                ready = lane_.changed.wait(lock, stop, [&] {
                    return !lane_.active && slot == lane_.waiting.begin();
                });
            } catch (...) {
                lane_.waiting.erase(slot);
                lane_.changed.notify_all();
                throw;
            }
            lane_.waiting.erase(slot);
            if (!ready || stop.stop_requested()) {
                lane_.changed.notify_all();
                throw Cancelled();
            }
            lane_.active = true;
        }
        Ticket(const Ticket&) = delete;
        Ticket& operator=(const Ticket&) = delete;
        ~Ticket() {
            {
                std::lock_guard lock(lane_.mutex);
                lane_.active = false;
            }
            lane_.changed.notify_all();
        }
    private:
        Lane& lane_;
    };
    Lane& find(std::string_view graph) {
        const auto entry = lanes_.find(graph);
        if (entry == lanes_.end()) throw std::invalid_argument("graph is not in the admission allowlist");
        return entry->second;
    }
    const std::filesystem::path root_;
    const std::size_t capacity_, workspace_;
    std::map<std::string, Lane, std::less<>> lanes_;
};
} // namespace triplebit::experimental
