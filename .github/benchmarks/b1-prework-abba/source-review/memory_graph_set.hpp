#pragma once

#include "memory_generation.hpp"

#include <utility>
#include <vector>

namespace triplebit::experimental {

// Internal fixed-scope volatile preview. Each lane is an independent default
// graph with its own MemoryGenerationOwner; this is not SPARQL named-graph
// support, sharding of one logical graph, or an atomic multi-graph transaction.
// Scoped operations on distinct lanes have no shared owner lock.
class MemoryGraphSet {
    using Owner = MemoryGenerationOwner;
public:
    using LaneLimits = Owner::Limits;
    using Busy = Owner::Busy;
    using Stale = Owner::Stale;
    struct Version {
        std::size_t lane;
        Owner::Version generation;
        bool operator==(const Version&) const = default;
    };
    struct Commit {
        Version previous, current;
        Store::UpdateResult changes;
    };
    // The sum of all lane reservations may not exceed the original M1
    // per-owner policy maxima. Unused capacity is not transferable.
    struct Maxima {
        static constexpr std::size_t readers = 8;
        static constexpr std::size_t generations = 8;
        static constexpr std::uint64_t graph_triples = 1000000;
        static constexpr std::size_t committed_input_bytes = 64 * 1024 * 1024;
    };

private:
    using Lanes = std::vector<std::unique_ptr<Owner>>;
    template<class T>
    static void reserve(T& remaining, T amount) {
        if (amount > remaining)
            throw std::invalid_argument("memory graph set aggregate limit exceeded");
        remaining -= amount;
    }
    static Lanes create(const std::vector<LaneLimits>& limits) {
        // Minimum two retained/current/stage slots per lane implies at most
        // four lanes. Validate all aggregate sums without overflow first.
        if (limits.size() < 2 || limits.size() > Maxima::generations / 2)
            throw std::invalid_argument("memory graph set lane count");
        auto readers = Maxima::readers;
        auto generations = Maxima::generations;
        auto triples = Maxima::graph_triples;
        auto bytes = Maxima::committed_input_bytes;
        for (const auto& lane : limits) {
            reserve(readers, lane.readers);
            reserve(generations, lane.generations);
            reserve(triples, lane.graph_triples);
            reserve(bytes, lane.committed_input_bytes);
        }
        Lanes result;
        result.reserve(limits.size());
        // Owner additionally validates every individual quota, including the
        // minima. Construction failure exposes no partially built set.
        for (const auto& lane : limits)
            result.emplace_back(std::make_unique<Owner>(lane));
        return result;
    }
    Owner& lane(std::size_t index) const {
        if (index >= lanes_.size())
            throw std::out_of_range("memory graph set lane index");
        return *lanes_[index];
    }
    static Version scoped(std::size_t index, Owner::Version version) noexcept {
        return {index, version};
    }
    // Reuse the exact M1 update protocol, including same-lane writer
    // admission, epoch/revision check, budget, private stage and publish.
    // The callable provides only a deterministic internal test seam.
    friend struct MemoryGraphSetTestAccess;
    template<class Update>
    Commit update_impl(std::size_t index, Version expected, Update&& update) {
        auto& selected = lane(index);
        if (expected.lane != index)
            throw Stale("memory graph set foreign lane version");
        const auto receipt = std::forward<Update>(update)(selected, expected.generation);
        return {scoped(index, receipt.previous), scoped(index, receipt.current), receipt.changes};
    }

public:
    class ReadPin {
        friend class MemoryGraphSet;
        ReadPin(std::size_t index, Owner::ReadPin pin) noexcept
            : lane_(index), pin_(std::move(pin)) {}
    public:
        ReadPin(const ReadPin&) = delete;
        ReadPin& operator=(const ReadPin&) = delete;
        ReadPin(ReadPin&& other) noexcept = default;
        ReadPin& operator=(ReadPin&&) = delete;
        Version version() const { return scoped(lane_, pin_.version()); }
        std::uint64_t size() const { return pin_.size(); }
        void select(std::string_view request, const std::function<void(const Store::Row&)>& emit,
                    std::stop_token stop = {}) const {
            pin_.select(request, emit, stop);
        }
        bool ask(std::string_view request, std::stop_token stop = {}) const {
            return pin_.ask(request, stop);
        }
    private:
        std::size_t lane_;
        Owner::ReadPin pin_;
    };

    explicit MemoryGraphSet(const std::vector<LaneLimits>& limits) : lanes_(create(limits)) {}
    MemoryGraphSet(const MemoryGraphSet&) = delete;
    MemoryGraphSet& operator=(const MemoryGraphSet&) = delete;

    std::size_t size() const noexcept { return lanes_.size(); }
    Version version(std::size_t index) const { return scoped(index, lane(index).version()); }
    ReadPin pin(std::size_t index, std::stop_token stop = {}) const {
        return ReadPin(index, lane(index).pin(stop));
    }
    Commit update(std::size_t index, std::string_view request, Version expected,
                  std::stop_token stop = {}) {
        return update_impl(index, expected, [&](Owner& selected, Owner::Version generation) {
            return selected.update(request, generation, stop);
        });
    }

private:
    // Immutable lane table after construction. Owner lifetime must cover
    // calls, just as for M1. Completed ReadPins can outlive the set.
    const Lanes lanes_;
};

} // namespace triplebit::experimental
