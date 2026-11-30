#include "graph.hpp"

#include <iterator>

namespace triplebit::detail {
namespace {

template<class Predicate>
std::size_t partition_point(std::size_t first, std::size_t last, Predicate before) {
    while (first < last) {
        const auto middle = first + (last - first) / 2;
        if (before(middle)) first = middle + 1;
        else last = middle;
    }
    return first;
}

}  // namespace

std::size_t Graph::scan_chunk_count(Id predicate) const {
    if (predicate != 0) {
        const auto bucket = buckets_.find(predicate);
        return bucket == buckets_.end() ? 0 : bucket->second.so.blocks.size();
    }
    std::size_t count = 0;
    for (const auto& entry : buckets_) count += entry.second.so.blocks.size();
    return count;
}

std::vector<Graph::ScanChunk> Graph::scan_chunks(Id predicate) const {
    std::vector<ScanChunk> chunks;
    auto bucket = predicate == 0 ? buckets_.begin() : buckets_.find(predicate);
    const auto end = predicate != 0 && bucket != buckets_.end() ? std::next(bucket) : buckets_.end();
    for (; bucket != end; ++bucket) {
        for (const auto& block : bucket->second.so.blocks) {
            chunks.push_back(ScanChunk{bucket->first, block});
        }
    }
    return chunks;
}

void Graph::ScanChunk::append_to(std::vector<Triple>& rows) const {
    std::size_t offset = 0;
    for (std::size_t i = 0; i < block_->size; ++i) {
        const auto [subject, object] = block_->decode(offset);
        rows.push_back({subject, predicate_, object});
    }
}

void Graph::Cursor::reset(const Graph& graph, Triple terms, bool prefer_object,
                          QueryProfile::Scan* stats) {
    *this = Cursor{};
    graph_ = &graph;
    stats_ = stats;
    if (stats_) ++stats_->opens;
    filter = terms;
    object_order = prefer_object;
    bucket = graph.buckets_.begin();
    bucket_end = graph.buckets_.end();
    const auto [subject, predicate, object] = filter;
    if (subject != 0) subjects = graph.posting(graph.outgoing_, subject);
    if (object != 0) objects = graph.posting(graph.incoming_, object);
    if ((subject != 0 && subjects == nullptr) || (object != 0 && objects == nullptr)) {
        bucket = bucket_end;
        return;
    }
    if (predicate != 0) {
        bucket = graph.buckets_.find(predicate);
        if (bucket != bucket_end) bucket_end = std::next(bucket);
        return;
    }
    candidates = subjects != nullptr ? subjects : objects;
    if (subjects != nullptr && objects != nullptr && objects->size() < subjects->size()) {
        candidates = objects;
    }
    if (subjects != nullptr && objects != nullptr) {
        other = candidates == subjects ? objects : subjects;
    }
}

bool Graph::Cursor::next(Triple& triple) {
    for (;;) {
        if (row < end) {
            const auto& block = direction->blocks[block_index - 1];
            const auto [key, value] = block.decode(offset);
            ++row;
            if (stats_) ++stats_->rows;
            triple = reversed ? Triple{value, predicate, key} : Triple{key, predicate, value};
            return true;
        }
        if (direction != nullptr && block_index < block_end) {
            const auto& block = direction->blocks[block_index++];
            if (stats_) ++stats_->chunks;
            range(block);
            if (row < end) {
                offset = block.restarts[row / Block::restart_interval];
                for (std::size_t i = 0; i < row % Block::restart_interval; ++i) {
                    block.decode(offset);
                }
            }
            continue;
        }
        if (!next_bucket()) return false;
    }
}

QueryPlan::PatternPlan Graph::Cursor::describe() && {
    QueryPlan::PatternPlan plan;
    while (next_bucket()) {
        auto& chunks = reversed ? plan.os_chunks : plan.so_chunks;
        chunks += block_end - block_index;
    }
    return plan;
}

void Graph::Cursor::range(const Block& block) {
    row = 0;
    end = block.size;
    if (key_filter == 0) return;
    if (block.min_key < key_filter) {
        row = partition_point(row, end, [&](auto i) { return block.at(i).first < key_filter; });
    }
    if (block.max_key > key_filter) {
        end = partition_point(row, end, [&](auto i) { return block.at(i).first <= key_filter; });
    }
    if (value_filter == 0) return;
    row = partition_point(row, end, [&](auto i) { return block.at(i).second < value_filter; });
    end = partition_point(row, end, [&](auto i) { return block.at(i).second <= value_filter; });
}

bool Graph::Cursor::next_bucket() {
    const Bucket* selected = nullptr;
    if (candidates != nullptr) {
        while ((predicate = posting_iterator.next(*candidates)) != 0) {
            if (other == nullptr || other->degree(predicate) != 0) {
                selected = &graph_->buckets_.find(predicate)->second;
                break;
            }
        }
    } else if (bucket != bucket_end) {
        predicate = bucket->first;
        selected = &bucket->second;
        ++bucket;
    }
    if (selected == nullptr) return false;
    reversed = subjects == nullptr && objects == nullptr ? object_order :
               objects != nullptr &&
               (subjects == nullptr || objects->degree(predicate) < subjects->degree(predicate));
    key_filter = reversed ? filter[2] : filter[0];
    value_filter = reversed ? filter[0] : filter[2];
    direction = reversed ? &selected->os : &selected->so;
    const auto [first, last] = key_filter == 0 ? std::pair{std::size_t{0}, direction->blocks.size()}
                                              : direction->chunk_range(key_filter);
    block_index = first;
    block_end = last;
    return true;
}

}  // namespace triplebit::detail
