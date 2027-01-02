// Exact resident prefix window in an independent translation unit.
// The generic scan.cpp and Cursor::next stay unchanged.
#if defined(TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP) && TRIPLEBIT_PRIVATE_RESIDENT_MERGE_WINDOW_GALLOP
#include "graph.hpp"

#include <algorithm>
#include <stdexcept>

namespace triplebit::detail {

bool Graph::initial_merge_block(std::string_view predicate, bool object_first,
                                std::size_t group_cap, InitialMergeBlock& result) const {
    constexpr std::size_t max_headers = 4;
    if (disk_ || visible_blanks_ || !group_cap || predicate.size() < 3 ||
        predicate.size() > 4096 || predicate.front() != '<' ||
        predicate.back() != '>' || predicate.find('\\') != std::string_view::npos ||
        predicate.find('"') != std::string_view::npos) return false;
    // Same raw lookup as the prior root preflight. The new query TU also
    // confirms the authoritative Graph::lookup result before admission.
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    const auto& index = frozen_dictionary_ ? frozen_dictionary_->ids : ids_;
#else
    const auto& index = ids_;
#endif
    const auto id = index.find(predicate);
    if (id == index.end() || !id->second) return false;
    const auto bucket = buckets_.find(id->second);
    if (bucket == buckets_.end() || !bucket->second.size) return false;
    const auto& blocks = object_first ? bucket->second.os.blocks : bucket->second.so.blocks;
    if (blocks.empty() || blocks.size() > max_headers) return false;
    const auto limit = dictionary_view().size();
    std::uint64_t total = 0;
    std::size_t chain = 0, upper = 0;
    Id previous = 0;
    for (const auto& block : blocks) {
        if (!block.size || block.size > block_rows || block.object_first != object_first ||
            !block.min_key || block.min_key > block.max_key || block.max_key >= limit ||
            previous > block.min_key || block.bytes.size() < 2 * block.size ||
            block.bytes.size() > 10 * block.size ||
            block.restarts.size() != (block.size - 1) / Block::restart_interval + 1 ||
            block.restarts.empty() || block.restarts.front() != 0 ||
            block.restarts.back() >= block.bytes.size() ||
            block.size > bucket->second.size || total > bucket->second.size - block.size)
            return false;
        // A single key can cross only equal adjacent boundaries. Summing
        // whole blocks in that chain is conservative even when the labels
        // of adjacent equal boundaries differ. Never underestimate a group.
        chain = total && previous == block.min_key ? chain + block.size : block.size;
        if (chain > group_cap) return false;
        upper = std::max(upper, chain);
        total += block.size;
        previous = block.max_key;
    }
    if (total != bucket->second.size) return false;
    const auto& first = blocks.front();
    result = {id->second, first.min_key, first.max_key, first.size, upper,
              total, blocks.size() > 1};
    return true;
}

bool Graph::Cursor::try_merge_window(Id target, bool object_first, Triple& current,
                                     std::stop_token stop) {
    constexpr std::size_t min_skip = 64;
    constexpr auto interval = Block::restart_interval;
    const auto endpoint = object_first ? 2U : 0U;
    const auto current_key = current[endpoint];
    if (!graph_ || graph_->disk_ || stats_ || degrees_ || !current_key ||
        target <= current_key || target - current_key < min_skip ||
        filter[0] || !filter[1] || filter[2] || predicate != filter[1] ||
        current[1] != predicate || !current[object_first ? 0U : 2U] ||
        key_filter || value_filter || reversed != object_first || object_order != object_first ||
        subjects || objects || candidates || other || overlay_ || disk_posting_ ||
        fixed_bucket_pending_ || bucket != bucket_end ||
        !direction || !block_index || block_index > block_end ||
        block_end != direction->blocks.size() || !row || row > end)
        return false;
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    check();
    const auto& blocks = direction->blocks;
    const auto id_limit = graph_->dictionary_view().size();
    const auto header = [&](std::size_t i) -> const Block& {
        check();
        const auto& b = blocks.at(i);
        if (!b.size || b.size > block_rows || b.object_first != object_first ||
            !b.min_key || b.min_key > b.max_key || b.max_key >= id_limit ||
            b.bytes.size() < 2 * b.size || b.bytes.size() > 10 * b.size ||
            b.restarts.size() != (b.size - 1) / interval + 1 ||
            b.restarts.empty() || b.restarts.front() != 0 ||
            b.restarts.back() >= b.bytes.size())
            throw std::logic_error("resident merge window header invariant");
        return b;
    };
    const auto current_index = block_index - 1;
    // The header must prove at least 64 unconsumed rows strictly below
    // the common lower bound. Do not decode in-block proof anchors or
    // combine a tail with another block. A following block must exist.
    if (blocks[current_index].max_key >= target || end - row < min_skip || block_index == block_end)
        return false;
    const auto& prior = header(current_index);
    if (end != prior.size ||
        current_key < prior.min_key || current_key > prior.max_key ||
        !offset || offset > prior.bytes.size() || (row == end) != (offset == prior.bytes.size()))
        return false;
    const auto anchor_key = [&](const Block& b, std::size_t r) {
        check();
        if (r >= b.size || r % interval || r / interval >= b.restarts.size() ||
            b.restarts[r / interval] >= b.bytes.size())
            throw std::logic_error("resident merge window restart invariant");
        const auto pair = b.at(r);
        if (pair.first >= id_limit || pair.second >= id_limit)
            throw std::logic_error("resident merge window ID invariant");
        return pair.first;
    };
    // Every residual current row is excluded. Gallop exact ordered
    // maximum headers, then binary lower_bound; equality is retained.
    const auto base = block_index;
    auto block_lo = base, block_hi = block_end;
    std::size_t width = 1;
    while (block_lo < block_hi) {
        const auto span = block_hi - base;
        const auto probe = base + std::min(width - 1, span - 1);
        if (header(probe).max_key >= target) {
            block_hi = probe + 1;
            break;
        }
        block_lo = probe + 1;
        if (block_lo == block_hi) break;
        width = width >= span - width ? span : width * 2;
    }
    while (block_lo < block_hi) {
        const auto middle = block_lo + (block_hi - block_lo) / 2;
        if (header(middle).max_key < target) block_lo = middle + 1;
        else block_hi = middle;
    }
    if (block_lo == block_end) {
        check();
        row = end;
        offset = prior.bytes.size();
        block_index = block_end;
        current[endpoint] = 0;
        return true;
    }
    const auto selected = block_lo;
    constexpr std::size_t first_row = 0;
    const auto& chosen = header(selected);
    if (chosen.max_key < target || first_row >= chosen.size)
        throw std::logic_error("resident merge window rank invariant");
    // Same bounded restart lower_bound rule as range(), using primary
    // ID only. Preserve the first equal row across restart boundaries.
    const auto first_anchor = (first_row + interval - 1) / interval;
    auto lo = first_anchor;
    auto hi = (chosen.size + interval - 1) / interval;
    while (lo < hi) {
        const auto middle = lo + (hi - lo) / 2;
        if (anchor_key(chosen, middle * interval) < target) lo = middle + 1;
        else hi = middle;
    }
    const auto finish = std::min(chosen.size, lo * interval);
    auto found = lo == 0 ? first_row : std::max(first_row, (lo - 1) * interval);
    const auto restart_offset = [&](std::size_t r) {
        check();
        const auto index = r / interval;
        if (r >= chosen.size || index >= chosen.restarts.size() ||
            chosen.restarts[index] >= chosen.bytes.size())
            throw std::logic_error("resident merge window offset invariant");
        std::size_t position = chosen.restarts[index];
        for (std::size_t i = 0; i < r % interval; ++i) {
            check();
            chosen.decode(position);
        }
        return position;
    };
    if (found < finish) {
        auto position = restart_offset(found);
        for (; found < finish; ++found) {
            check();
            const auto pair = chosen.decode(position);
            if (pair.first >= id_limit || pair.second >= id_limit)
                throw std::logic_error("resident merge window ID invariant");
            if (pair.first >= target) break;
        }
    }
    if (found >= chosen.size)
        throw std::logic_error("resident merge window missing qualifying row");
    const auto position = restart_offset(found);
    check();
    row = found;
    end = chosen.size;
    offset = position;
    block_index = selected + 1;
    if (!next(current) || current[endpoint] < target || current[1] != predicate)
        throw std::logic_error("resident merge window cursor invariant");
    return true;
}

}  // namespace triplebit::detail
#endif
