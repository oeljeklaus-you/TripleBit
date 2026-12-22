#pragma once

#include <triplebit.hpp>
#include <array>
#include <cstdint>
#include <limits>
#include <optional>

namespace triplebit::detail {

// Bounded summary of effective WAL operations. A slot
// remembers one exact key from the beginning of replay; a collision makes
// the entire slot unknown until the next base generation. Never overwrite a
// collided slot with a misleading partial count.
class OverlayEstimates {
    struct Table {
        static constexpr std::int64_t unknown = std::numeric_limits<std::int64_t>::min();
        struct Entry { std::uint64_t key = 0; std::int64_t delta = 0; };
        std::array<Entry, 64> entries{};
        static std::size_t index(std::uint64_t key) {
            key ^= key >> 33;
            key *= 0xff51afd7ed558ccdULL;
            key ^= key >> 33;
            return static_cast<std::size_t>(key % 64);
        }
        void change(std::uint64_t key, bool inserted) {
            auto& entry = entries[index(key)];
            if (entry.delta == unknown) return;
            if (entry.key && entry.key != key) {
                entry.delta = unknown;
                return;
            }
            if (!entry.key) entry.key = key;
            if ((inserted && entry.delta == std::numeric_limits<std::int64_t>::max()) ||
                (!inserted && entry.delta == unknown + 1)) {
                entry.delta = unknown;
                return;
            }
            entry.delta += inserted ? 1 : -1;
        }
        // A noncolliding slot occupied by another key proves this key was
        // never changed. A zero *net delta* for the same key does not prove
        // absence: cancelled operations still leave final overlay tags.
        bool possibly_changed(std::uint64_t key) const {
            const auto& entry = entries[index(key)];
            return entry.delta == unknown || entry.key == key;
        }
        bool can_prove_absence() const {
            for (const auto& entry : entries)
                if (entry.delta != unknown) return true;
            return false;
        }
        std::optional<std::int64_t> delta(std::uint64_t key) const {
            const auto& entry = entries[index(key)];
            if (entry.delta == unknown) return std::nullopt;
            // If the slot has never collided, another key was never
            // changed. An untouched endpoint has an exact zero delta.
            return entry.key == key ? entry.delta : 0;
        }
    };
    static std::uint64_t key(Id predicate, Id endpoint = 0) {
        return (std::uint64_t{predicate} << 32) | endpoint;
    }
    Table predicate_, subject_, object_;
public:
    void change(Id subject, Id predicate, Id object, bool inserted) {
        predicate_.change(key(predicate), inserted);
        subject_.change(key(predicate, subject), inserted);
        object_.change(key(predicate, object), inserted);
    }
    // Safe negative proof only. Collisions and changed keys must use the
    // exact WAL overlay; do not infer a negative from a zero delta.
    bool possibly_touched(Id predicate, Id subject = 0, Id object = 0) const {
        if (predicate == 0) return true;
        return predicate_.possibly_changed(key(predicate)) &&
               (subject == 0 || subject_.possibly_changed(key(predicate, subject))) &&
               (object == 0 || object_.possibly_changed(key(predicate, object)));
    }
    bool endpoint_can_prune(bool incoming) const {
        return (incoming ? object_ : subject_).can_prove_absence();
    }
    bool endpoint_possibly_touched(bool incoming, Id predicate, Id endpoint) const {
        return (incoming ? object_ : subject_).possibly_changed(key(predicate, endpoint));
    }
    std::optional<std::int64_t> predicate(Id predicate) const {
        return predicate_.delta(key(predicate));
    }
    std::optional<std::int64_t> degree(bool incoming, Id predicate, Id endpoint) const {
        return (incoming ? object_ : subject_).delta(key(predicate, endpoint));
    }
};
static_assert(sizeof(OverlayEstimates) <= 4096);

} // namespace triplebit::detail
