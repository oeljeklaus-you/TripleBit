#include "disk.hpp"
#include "recovery_test.hpp"
#include "ordered_probe_test.hpp"

#include <algorithm>
#include <bit>
#include <iterator>
#include <stdexcept>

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

std::size_t Graph::ScanChunk::append_to(std::vector<Triple>& rows) const {
    std::size_t offset = 0;
    for (std::size_t i = 0; i < block_->size; ++i) {
        const auto [subject, object] = block_->decode(offset);
        rows.push_back({subject, predicate_, object});
    }
    return offset;
}

std::uint64_t Graph::ScanChunk::count_matches(const Match& equal, QueryProfile::Scan& scan,
                                              std::uint64_t& batches) const {
    std::size_t offset = 0;
    std::uint64_t count = 0;
    for (std::size_t first = 0; first < block_->size; first += 64) {
        const auto lanes = std::min(std::size_t{64}, block_->size - first);
        std::uint64_t selected = 0;
        for (std::size_t lane = 0; lane < lanes; ++lane) {
            const auto [s, o] = block_->decode(offset);
            const bool match = (!equal.subject || equal.subject == s) && (!equal.object || equal.object == o) &&
                (!equal.subject_object || s == o) &&
                (!equal.subject_predicate || s == predicate_) && (!equal.predicate_object || o == predicate_);
            selected |= std::uint64_t{match} << lane;
        }
        count += std::popcount(selected);
        ++batches;
    }
    ++scan.chunks;
    scan.rows += block_->size;
    scan.decoded_bytes += offset;
    return count;
}

void Graph::Cursor::reset(const Graph& graph, Triple terms, bool prefer_object,
                          QueryProfile::Scan* stats, DegreeCache* degrees) {
    auto previous_block = std::move(disk_block_);
    const auto same_graph = graph_ == &graph;
    const auto previous_index = same_graph ? cached_block_ : std::nullopt;
    const auto previous_predicate = same_graph ? cached_bucket_predicate_ : Id{0};
    const auto previous_bucket = cached_bucket_record_;
    *this = Cursor{};
    disk_block_ = std::move(previous_block);
    cached_block_ = previous_index;
    cached_bucket_predicate_ = previous_predicate;
    if (previous_predicate != 0) cached_bucket_record_ = previous_bucket;
    graph_ = &graph;
    stats_ = stats;
    degrees_ = degrees;
    if (stats_) ++stats_->opens;
    filter = terms;
    object_order = prefer_object;
    if (graph.disk_) {
        const auto& disk = *graph.disk_;
        const auto [s, p, o] = terms;
        if (const auto& summary = graph.overlay_estimates_) {
            // Bound endpoints are proved once per selected bucket below.
            // Fully collided endpoint tables cannot reject any row key.
            disk_prune_subject_ = s == 0 && summary->endpoint_can_prune(false);
            disk_prune_object_ = o == 0 && summary->endpoint_can_prune(true);
        }
        disk_bucket_end_ = disk.count(Disk::Buckets);
        if (p != 0) {
            if (cached_bucket_predicate_ != p) {
                const auto record = disk.bucket(p);
                std::copy_n(record.begin(), cached_bucket_record_.size(), cached_bucket_record_.begin());
                cached_bucket_predicate_ = p;
            }
            fixed_bucket_pending_ = cached_bucket_record_[0] != 0;
        } else if (s != 0 || o != 0) {
            const auto outgoing = s == 0 ? std::pair<std::uint64_t, std::uint64_t>{} : disk.postings(false, s);
            const auto incoming = o == 0 ? std::pair<std::uint64_t, std::uint64_t>{} : disk.postings(true, o);
            disk_posting_ = true;
            disk_incoming_ = s == 0 || (o != 0 && incoming.second - incoming.first < outgoing.second - outgoing.first);
            const auto range = disk_incoming_ ? incoming : outgoing;
            disk_post_ = range.first;
            disk_post_end_ = range.second;
        }
        return;
    }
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
    const auto* disk = graph_->disk_.get();
    for (;;) {
        if (row < end) {
            // range() admits a both-bound row only after block.at(row)
            // has decoded and verified this exact pair. Its restart prefix
            // and pair need not be decoded again merely to emit the same IDs.
            Pair pair{key_filter, value_filter};
            if (key_filter == 0 || value_filter == 0) {
                const auto& block = disk ? disk_block_ : direction->blocks[block_index - 1];
                const auto start = offset;
                pair = block.decode(offset);
                if (stats_) stats_->decoded_bytes += offset - start;
            }
            const auto [key, value] = pair;
            ++row;
            triple = reversed ? Triple{value, predicate, key} : Triple{key, predicate, value};
            if (disk && disk_overlay_possible_) {
                const auto& summary = graph_->overlay_estimates_;
                if ((!disk_prune_subject_ || summary->endpoint_possibly_touched(false, triple[1], triple[0])) &&
                    (!disk_prune_object_ || summary->endpoint_possibly_touched(true, triple[1], triple[2]))) {
                    if (summary) observe_recovery_stage(RecoveryStage::DiskOverlayLookup);
                    if (graph_->disk_changes_.find(triple).has_value()) continue;
                }
            }
            if (stats_) ++stats_->rows;
            return true;
        }
        if (block_index < block_end) {
            if (disk) {
                if (cached_block_ != block_index || disk_block_.object_first != reversed) {
                    cached_block_.reset();
                    disk->load_block(block_index, reversed, disk_block_);
                    cached_block_ = block_index;
                    if (stats_) ++stats_->disk_reads;
                } else if (stats_) {
                    ++stats_->disk_hits;
                }
            }
            const auto& block = disk ? disk_block_ : direction->blocks[block_index];
            ++block_index;
            if (stats_) ++stats_->chunks;
            range(block);
            // The exact both-bound range has already verified its only row;
            // every other range still needs its original sequential offset.
            if (row < end && (key_filter == 0 || value_filter == 0)) {
                const auto start = block.restarts[row / Block::restart_interval];
                offset = start;
                for (std::size_t i = 0; i < row % Block::restart_interval; ++i) {
                    block.decode(offset);
                }
                if (stats_) stats_->decoded_bytes += offset - start;
            }
            continue;
        }
        if (!next_bucket()) return disk && next_overlay(triple);
    }
}

bool Graph::Cursor::next_batch(Batch& batch, std::size_t limit) {
    batch.size = 0;
    Triple triple;
    limit = std::min(limit, Batch::capacity);
    while (batch.size < limit && next(triple)) {
        for (std::size_t col = 0; col < triple.size(); ++col) batch.columns[col][batch.size] = triple[col];
        ++batch.size;
    }
    batch.selected = batch.size == Batch::capacity ? ~std::uint64_t{0} : (std::uint64_t{1} << batch.size) - 1;
    return batch.size != 0;
}

void Graph::Cursor::seek_ordered_key(OrderedProbe& probe, Id key) {
    // This is an index access path, not an estimate: derive exact candidate
    // chunk bounds from the fixed, sorted bucket. Never use it for overlay
    // cursors (base and WAL are not a globally ordered stream).
    if (!graph_ || !graph_->on_disk() || !graph_->has_exact_degrees() ||
        filter[0] || !filter[1] || filter[2] || key == 0 || key <= probe.previous)
        throw std::invalid_argument("invalid ordered disk key probe");
    const auto& disk = *graph_->disk_;
    if (!probe.initialized) {
        probe.initialized = true;
        if (next_disk_bucket()) {
            probe.first = block_index;
            probe.last = block_end;
        }
    }
    probe.previous = key;
    key_filter = key;
    row = end = offset = 0;
    if (probe.first == probe.last) {
        block_index = block_end = probe.last;
        return;
    }
    // Previously drained key ranges are monotonic. A checked last block
    // may already cover this new key; strict bounds preserve duplicate-key
    // continuations across adjacent blocks at either boundary. On a fresh
    // ordered interval, reset may retain a checked block from a prior key.
    if (cached_block_ && *cached_block_ >= probe.first && *cached_block_ < probe.last &&
        disk_block_.object_first == reversed) {
        if (disk_block_.max_key < key) {
            probe.first = *cached_block_ + 1;
        } else if (disk_block_.min_key < key && key < disk_block_.max_key) {
            block_index = *cached_block_;
            block_end = block_index + 1;
            probe.first = block_index;
            observe_ordered_probe(OrderedProbeStage::BlockReuse);
            return;
        } else if (disk_block_.min_key < key) {
            probe.first = *cached_block_;
        }
    }
    // The checked chunk descriptors still define the exact range; no
    // broad predicate scan or unchecked degree/row-count hint. An absent
    // key may lie inside a candidate chunk, which is checked normally.
    observe_ordered_probe(OrderedProbeStage::ChunkSeek);
    block_index = disk.lower(Disk::Chunks, probe.first, probe.last, 1, key);
    probe.first = block_index;
    block_end = disk.lower(Disk::Chunks, block_index, probe.last, 0, std::uint64_t{key} + 1);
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
    // A probe at an arbitrary row decodes up to restart_interval pairs to
    // reach that row. Binary-search just the restart anchors instead: each
    // comparison decodes one pair, and at most one restart interval remains
    // to scan. Restrict the finishing scan to [first,last), including when
    // either bound falls inside a restart interval.
    const auto seek = [&](std::size_t first, std::size_t last, auto before
#ifdef TRIPLEBIT_PRIVATE_RASP_RESTART_PREDICTION
                          , std::uint64_t restart_threshold = 0
#endif
                          ) {
        if (first == last) return first;
        constexpr auto interval = Block::restart_interval;
        const auto first_anchor = (first + interval - 1) / interval;
        const auto last_anchor = (last + interval - 1) / interval;
#ifdef TRIPLEBIT_PRIVATE_RASP_RESTART_PREDICTION
        const auto ordinary = [&](std::size_t low, std::size_t high) {
            return partition_point(low, high, [&](auto i) {
                return before(block.at(i * interval, stats_));
            });
        };
        // Experimental restart-anchor prediction, resident canonical
        // single-endpoint range only. Do not alter disk validation, lexicographic
        // both-bound seeks, anchor encoding or the original finishing scan.
        const auto guarded = [&]() -> std::size_t {
            // All products below fit uint64_t: IDs are uint32_t, block_rows
            // <=1024, interval=8, and the density witness scale is 100.
            static_assert(block_rows <= 1024 && interval == 8);
            if (!restart_threshold || graph_->disk_ || !graph_->canonical_terms_ ||
                value_filter != 0 || last_anchor - first_anchor < 16 ||
                !block.min_key || block.min_key >= block.max_key ||
                restart_threshold <= block.min_key || restart_threshold > block.max_key ||
                block.size <= 1 || block.size > block_rows ||
                block.restarts.size() != (block.size + interval - 1) / interval ||
                last_anchor > block.restarts.size()) {
                return ordinary(first_anchor, last_anchor);
            }
            std::size_t low = first_anchor, high = last_anchor, probes = 0;
            const auto key_at = [&](std::size_t anchor_index) -> std::uint64_t {
                ++probes;
                return block.at(anchor_index * interval, stats_).first;
            };
            // First ordinary binary pivot is a density witness. No extra
            // probe on an ineligible or skewed segment. Maintain exact monotone
            // partition bounds based only on actual decoded restart keys.
            std::uint64_t base_key = block.min_key, extent = std::uint64_t{block.max_key} - block.min_key;
            std::uint64_t start = 0, stop = block.size - 1;
            const auto observe = [&](std::size_t mid, std::uint64_t key) {
                const auto pos = std::uint64_t{mid} * interval;
                if (key < restart_threshold) low = mid + 1;
                else high = mid;
                if (pos <= start || pos >= stop || key < base_key || key > base_key + extent) return false;
                const auto actual = (key - base_key) * (stop - start);
                const auto predicted = extent * (pos - start);
                const auto delta = actual > predicted ? actual - predicted : predicted - actual;
                if (delta * 100 > extent * (stop - start) * 5) return false;
                if (key < restart_threshold) {
                    extent = base_key + extent - key;
                    base_key = key;
                    start = pos;
                } else {
                    extent = key - base_key;
                    stop = pos;
                }
                return extent != 0 && restart_threshold >= base_key &&
                       restart_threshold <= base_key + extent && stop > start;
            };
            auto mid = low + (high - low) / 2;
            if (!observe(mid, key_at(mid)) || high - low < 8) return ordinary(low, high);
            // A second ordinary binary pivot catches symmetric density gaps
            // invisible to one witness. Its actual key refines the local segment.
            mid = low + (high - low) / 2;
            if (!observe(mid, key_at(mid)) || low == high) return ordinary(low, high);
            const auto denominator = extent * interval;
            const auto numerator = (restart_threshold - base_key) * (stop - start) + start * extent;
            const auto guess = static_cast<std::size_t>((numerator + denominator - 1) / denominator);
            const auto pivot = std::clamp(guess, low, high - 1);
            const auto depth = [](std::size_t n) {
                return static_cast<std::size_t>(std::bit_width(n));
            };
            // Bound worst remaining work to ordinary binary worst + one
            // comparison. A smaller/special case uses ordinary continuation.
            // No prediction is accepted without exact adjacent decoded keys.
            const auto budget = probes + depth(high - low) + 1;
            if (1 + std::max(depth(pivot - low), depth(high - pivot - 1)) > budget - probes)
                return ordinary(low, high);
            if (key_at(pivot) < restart_threshold) {
                low = pivot + 1;
                if (low == high) return low;
                if (1 + depth(high - low - 1) <= budget - probes) {
                    if (key_at(low) >= restart_threshold) return low;
                    ++low;
                }
            } else {
                high = pivot;
                if (low == high) return high;
                if (1 + depth(high - low - 1) <= budget - probes) {
                    if (key_at(high - 1) < restart_threshold) return high;
                    --high;
                }
            }
            return ordinary(low, high);
        };
        const auto anchor = guarded();
#else
        const auto anchor = partition_point(first_anchor, last_anchor, [&](auto i) {
            return before(block.at(i * interval, stats_));
        });
#endif
        const auto finish = std::min(last, anchor * interval);
        auto i = anchor == 0 ? first : std::max(first, (anchor - 1) * interval);
        if (i == finish) return finish;
        const auto start = block.restarts[i / interval];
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
        row = seek(row, end, [&](Pair pair) { return pair.first < key_filter; }
#ifdef TRIPLEBIT_PRIVATE_RASP_RESTART_PREDICTION
                   , std::uint64_t{key_filter}
#endif
                   );
    }
    if (block.max_key > key_filter) {
        end = seek(row, end, [&](Pair pair) { return pair.first <= key_filter; }
#ifdef TRIPLEBIT_PRIVATE_RASP_RESTART_PREDICTION
                   , std::uint64_t{key_filter} + 1
#endif
                   );
    }
}

bool Graph::Cursor::next_bucket() {
    if (graph_->disk_) return next_disk_bucket();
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

bool Graph::Cursor::next_disk_bucket() {
    const auto& disk = *graph_->disk_;
    const auto [s, p, o] = filter;
    Disk::Record selected{};
    for (;;) {
        if (p != 0) {
            if (!fixed_bucket_pending_) return false;
            fixed_bucket_pending_ = false;
            std::copy(cached_bucket_record_.begin(), cached_bucket_record_.end(), selected.begin());
        } else if (disk_posting_) {
            if (disk_post_ == disk_post_end_) return false;
            const auto entry = disk.record(disk_incoming_ ? Disk::Incoming : Disk::Outgoing, disk_post_++);
            if (entry[1] == 0 || entry[1] > disk.count(Disk::Terms)) {
                throw std::runtime_error("invalid disk index predicate");
            }
            selected = disk.bucket(static_cast<Id>(entry[1]));
        } else {
            if (disk_bucket_ == disk_bucket_end_) return false;
            selected = disk.record(Disk::Buckets, disk_bucket_++);
        }
        if (selected[0] == 0 || selected[0] > disk.count(Disk::Terms) || selected[1] == 0 ||
            selected[1] > disk.triples) throw std::runtime_error("invalid disk predicate bucket");
        predicate = static_cast<Id>(selected[0]);
        const auto sd = s == 0 ? 0 : graph_->checked_disk_degree(false, s, predicate, degrees_, true);
        const auto od = o == 0 ? 0 : graph_->checked_disk_degree(true, o, predicate, degrees_, true);
        if ((s != 0 && sd == 0) || (o != 0 && od == 0)) continue;
        reversed = s == 0 && o == 0 ? object_order : o != 0 && (s == 0 || od < sd);
        break;
    }
    key_filter = reversed ? o : s;
    value_filter = reversed ? s : o;
    const auto& summary = graph_->overlay_estimates_;
    if (summary) observe_recovery_stage(RecoveryStage::DiskOverlayBucketProbe);
    disk_overlay_possible_ = graph_->disk_changes_.size() != 0 &&
        (!summary || summary->possibly_touched(predicate, s, o));
    const auto chunks = (selected[1] - 1) / block_rows + 1;
    const auto first = selected[reversed ? 3 : 2];
    if (first > disk.count(Disk::Chunks) || chunks > disk.count(Disk::Chunks) - first) {
        throw std::runtime_error("invalid disk bucket chunk range");
    }
    const auto last = first + chunks;
    // Ordinary fixed-predicate probes can revisit a checked chunk in
    // the same cursor/view (reset preserves it only for that Graph).
    // Strictly interior keys cannot span adjacent chunks in the sorted
    // disk index. Like the monotone ordered probe, use its already
    // CRC/order-validated boundaries, not a degree estimate. Leave the
    // regular descriptor searches for endpoints, both-bound probes,
    // variable predicates and every live overlay.
    if (p != 0 && ((s == 0) != (o == 0)) && graph_->has_exact_degrees() &&
        cached_block_ && *cached_block_ >= first && *cached_block_ < last &&
        disk_block_.object_first == reversed && disk_block_.min_key < key_filter &&
        key_filter < disk_block_.max_key) {
        block_index = *cached_block_;
        block_end = block_index + 1;
        return true;
    }
    block_index = key_filter == 0 ? first : disk.lower(Disk::Chunks, first, last, 1, key_filter);
    block_end = key_filter == 0 ? last :
        disk.lower(Disk::Chunks, block_index, last, 0, std::uint64_t{key_filter} + 1);
    return true;
}

bool Graph::Cursor::next_overlay(Triple& triple) {
    const auto [s, p, o] = filter;
    if (!overlay_) {
        const auto& summary = graph_->overlay_estimates_;
        if (summary) {
            if (!summary->possibly_touched(p, s, o)) return false;
            observe_recovery_stage(RecoveryStage::DiskOverlayIteration);
        }
        overlay_ = graph_->disk_changes_.lower_bound({s, s ? p : 0, s && p ? o : 0});
    }
    bool inserted;
    while (overlay_->next(triple, inserted)) {
        if (s && triple[0] != s) break;
        if (s && p && triple[1] != p) break;
        if (s && p && o && triple[2] != o) break;
        if (!inserted || (p && triple[1] != p) || (o && triple[2] != o)) continue;
        if (stats_) ++stats_->rows;
        return true;
    }
    return false;
}

}  // namespace triplebit::detail
