#pragma once

#include "wal_changes.hpp"

#include <cstdint>

namespace triplebit::detail {

// The key is shared with the actual external-sort comparator. A proof for a
// different permutation must not substitute for the requested ordering.
inline constexpr Triple checkpoint_order_key(const Triple& triple, const Triple& columns) {
    return {triple[columns[0]], triple[columns[1]], triple[columns[2]]};
}

class CheckpointOrderProof {
public:
    void observe(const Triple& next) noexcept {
        if (observed_) {
            for (std::size_t i = 0; i < orders_.size(); ++i) {
                const auto bit = std::uint8_t{1} << i;
                if ((mask_ & bit) && !(checkpoint_order_key(previous_, orders_[i]) <
                                         checkpoint_order_key(next, orders_[i]))) {
                    mask_ = static_cast<std::uint8_t>(mask_ & ~bit);
                }
            }
        }
        previous_ = next;
        observed_ = true;
    }

    // Cardinality (>1) and complete-stream provenance are checked by the
    // spool owner. Equality or inversion clears a bit irreversibly.
    bool proves(const Triple& columns) const noexcept {
        if (!observed_) return false;
        for (std::size_t i = 0; i < orders_.size(); ++i) {
            if (orders_[i] == columns) return (mask_ & (std::uint8_t{1} << i)) != 0;
        }
        return false;
    }

private:
    inline static constexpr std::array<Triple, 4> orders_{{
        {1, 0, 2}, {1, 2, 0}, {0, 1, 2}, {2, 1, 0}
    }};
    Triple previous_{};
    std::uint8_t mask_ = 0x0f;
    bool observed_ = false;
};

static_assert(sizeof(CheckpointOrderProof) <= 16);

}  // namespace triplebit::detail
