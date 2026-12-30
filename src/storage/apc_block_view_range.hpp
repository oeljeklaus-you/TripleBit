#pragma once
// Private correctness-only shared restart range; no new public Cursor state.
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
#error explicit private block view required
#endif
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
#error prior private block codec required
#endif
#include <triplebit.hpp>
#include <algorithm>
namespace triplebit::detail::apc_block_view {
template<class Predicate>
std::size_t partition_point(std::size_t first,std::size_t last,Predicate before) {
    while(first<last) {
        const auto middle=first+(last-first)/2;
        if(before(middle))first=middle+1;
        else last=middle;
    }
    return first;
}
template<class BlockLike,class Restart>
void range(const BlockLike& block,Id key_filter,Id value_filter,std::size_t& row,std::size_t& end,
           QueryProfile::Scan* stats_,Restart restart) {
    row = 0;
    end = block.size;
    if (key_filter == 0) return;
    // A probe at an arbitrary row decodes up to restart_interval pairs to
    // reach that row. Binary-search just the restart anchors instead: each
    // comparison decodes one pair, and at most one restart interval remains
    // to scan. Restrict the finishing scan to [first,last), including when
    // either bound falls inside a restart interval.
    const auto seek = [&](std::size_t first, std::size_t last, auto before) {
        if (first == last) return first;
        constexpr std::size_t interval = 8;
        const auto first_anchor = (first + interval - 1) / interval;
        const auto last_anchor = (last + interval - 1) / interval;
        const auto anchor = partition_point(first_anchor, last_anchor, [&](auto i) {
            return before(block.at(i * interval, stats_));
        });
        const auto finish = std::min(last, anchor * interval);
        auto i = anchor == 0 ? first : std::max(first, (anchor - 1) * interval);
        if (i == finish) return finish;
        const auto start = restart(i / interval);
        std::size_t position = start;
        for (std::size_t skip = 0; skip < i % interval; ++skip) block.decode(position);
        for (; i < finish; ++i) if (!before(block.decode(position))) break;
        if (stats_) stats_->decoded_bytes += position - start;
        return i;
    };
    if (value_filter != 0) {
        // Both endpoints are fixed. Pairs are unique and ordered in either
        // direction, so one lexicographic seek can find the exact pair.
        const Pair target{key_filter, value_filter};
        row = seek(row, end, [&](Pair pair) { return pair < target; });
        end = row < end && block.at(row, stats_) == target ? row + 1 : row;
        return;
    }
    if (block.min_key < key_filter) {
        row = seek(row, end, [&](Pair pair) { return pair.first < key_filter; });
    }
    if (block.max_key > key_filter) {
        end = seek(row, end, [&](Pair pair) { return pair.first <= key_filter; });
    }
}
} // namespace triplebit::detail::apc_block_view
