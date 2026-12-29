#include "disk.hpp"
#include "recovery_test.hpp"
#include "rdf/rdf_value.hpp"
#include "sparql/syntax.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#include <iterator>
#include <limits>
#include <stdexcept>
#include <tuple>

namespace triplebit::detail {

namespace {

void append_id(std::vector<std::uint8_t>& bytes, std::uint64_t value, unsigned role) {
    do {
        bytes.push_back(static_cast<std::uint8_t>((value & 0x7fU) | role));
        value >>= 7;
    } while (value != 0);
}

std::uint64_t read_id(const std::vector<std::uint8_t>& bytes, std::size_t& offset, unsigned role) {
    std::uint64_t value = 0;
    unsigned shift = 0;
    unsigned digit;
    do {
        if (offset == bytes.size() || (bytes[offset] & 0x80U) != role || shift == 35) {
            throw std::runtime_error("invalid Triple Matrix ID encoding");
        }
        digit = bytes[offset++] & 0x7fU;
        value |= std::uint64_t{digit} << shift;
        shift += 7;
    } while (offset < bytes.size() && (bytes[offset] & 0x80U) == role);
    if (shift > 7 && digit == 0) {
        throw std::runtime_error("invalid Triple Matrix ID value");
    }
    return value;
}

}  // namespace

Pair Graph::Block::decode(std::size_t& offset) const {
    const auto key_role = object_first ? 0x80U : 0U;
    const auto key = read_id(bytes, offset, key_role);
    const auto encoded_delta = read_id(bytes, offset, key_role ^ 0x80U);
    constexpr auto max_id = std::numeric_limits<Id>::max();
    if (key == 0 || key > max_id || encoded_delta > 2 * std::uint64_t{max_id}) {
        throw std::runtime_error("invalid Triple Matrix ID value");
    }
    const auto magnitude = static_cast<std::int64_t>(encoded_delta >> 1);
    const auto delta = (encoded_delta & 1U) != 0 ? -magnitude - 1 : magnitude;
    const auto value = static_cast<std::int64_t>(key) + delta;
    if (value <= 0 || value > max_id) throw std::runtime_error("invalid Triple Matrix ID delta");
    return {static_cast<Id>(key), static_cast<Id>(value)};
}

Pair Graph::Block::at(std::size_t row, QueryProfile::Scan* stats) const {
    const auto start = restarts[row / restart_interval];
    std::size_t offset = start;
    for (std::size_t i = 0; i < row % restart_interval; ++i) decode(offset);
    const auto pair = decode(offset);
    if (stats) stats->decoded_bytes += offset - start;
    return pair;
}

double Graph::ChunkIndex::Segment::predict(double key) const {
    return std::clamp(std::fma(slope, key - origin, intercept),
                      0.0, static_cast<double>(end - first));
}

void Graph::ChunkIndex::build(const std::vector<Block>& blocks, bool max_key) {
    const auto boundary = max_key ? &Block::max_key : &Block::min_key;
    count = std::min(segment_count, blocks.size());
    const auto length = blocks.size() / count;
    const auto extra = blocks.size() % count;
    std::size_t first = 0;
    for (std::size_t part = 0; part < count; ++part) {
        auto& segment = segments[part];
        segment = Segment{};
        segment.first = first;
        segment.end = first + length + (part < extra);
        segment.last_key = blocks[segment.end - 1].*boundary;
        segment.origin = blocks[first].*boundary;
        double mean_key = 0, mean_row = 0, variance = 0, covariance = 0;
        for (auto i = first; i < segment.end; ++i) {
            const double key = blocks[i].*boundary - segment.origin;
            const double row = static_cast<double>(i - first);
            const double samples = row + 1;
            const double delta_key = key - mean_key;
            mean_key += delta_key / samples;
            mean_row += (row - mean_row) / samples;
            variance += delta_key * (key - mean_key);
            covariance += delta_key * (row - mean_row);
        }
        if (variance > 0) segment.slope = covariance / variance;
        segment.intercept = mean_row - segment.slope * mean_key;

        // The exact lower bound is constant between consecutive boundary IDs.
        // Include both ends of each interval to cover gaps and duplicate IDs.
        std::uint64_t next = first == 0 ? 1 : std::uint64_t{blocks[first - 1].*boundary} + 1;
        for (auto i = first; i < segment.end; ++i) {
            const auto key = blocks[i].*boundary;
            if (key < next) continue;
            const auto row = static_cast<double>(i - first);
            const auto low_error = row - segment.predict(static_cast<double>(next));
            const auto high_error = row - segment.predict(key);
            segment.min_error = std::min({segment.min_error, low_error, high_error});
            segment.max_error = std::max({segment.max_error, low_error, high_error});
            next = std::uint64_t{key} + 1;
        }
        first = segment.end;
    }
}

std::size_t Graph::ChunkIndex::lower_bound(const std::vector<Block>& blocks,
                                           std::uint64_t key, bool max_key) const {
    const auto boundary = max_key ? &Block::max_key : &Block::min_key;
    const auto end = segments.begin() + count;
    const auto segment = std::lower_bound(segments.begin(), end, key,
        [](const Segment& part, std::uint64_t value) { return part.last_key < value; });
    if (segment == end) return blocks.size();
    const auto predicted = segment->predict(static_cast<double>(key));
    const auto length = static_cast<double>(segment->end - segment->first);
    const auto low = std::clamp(std::floor(predicted + segment->min_error) - 1, 0.0, length);
    const auto high = std::clamp(std::ceil(predicted + segment->max_error) + 1, 0.0, length);
    const auto first = blocks.begin() + segment->first;
    const auto found = std::lower_bound(first + static_cast<std::size_t>(low),
        first + static_cast<std::size_t>(high), key,
        [boundary](const Block& block, std::uint64_t value) { return block.*boundary < value; });
    return static_cast<std::size_t>(found - blocks.begin());
}

void Graph::Direction::build_index() {
    if (blocks.size() < 8 || blocks.size() > std::numeric_limits<Id>::max()) return;
    index.resize(2);
    index[0].build(blocks, true);
    index[1].build(blocks, false);
}

std::pair<std::size_t, std::size_t> Graph::Direction::chunk_range(Id key) const {
    if (!index.empty()) {
        return {index[0].lower_bound(blocks, key, true),
                index[1].lower_bound(blocks, std::uint64_t{key} + 1, false)};
    }
    const auto first = std::lower_bound(blocks.begin(), blocks.end(), key,
        [](const Block& block, Id value) { return block.max_key < value; });
    const auto last = std::upper_bound(first, blocks.end(), key,
        [](Id value, const Block& block) { return value < block.min_key; });
    return {static_cast<std::size_t>(first - blocks.begin()),
            static_cast<std::size_t>(last - blocks.begin())};
}

Graph Graph::build(std::istream& triples) {
    Graph graph;
    auto groups = graph.read_triples(triples, Store::Edit::Insert);
    for (auto& [predicate, pairs] : groups) graph.add_bucket(predicate, std::move(pairs), {});
    graph.seal_indexes();
    return graph;
}

Graph::TripleGroups Graph::read_triples(std::istream& triples, Store::Edit edit, const BlankEncoder& encode) {
    TripleGroups groups;
    const auto resolve = [&](const std::string& input) {
        std::string encoded;
        if (encode && input.starts_with("_:")) encoded = encode(std::string_view(input).substr(2));
        const auto& text = encoded.empty() ? input : encoded;
        if (edit == Store::Edit::Delete) return lookup(text);
        if (canonical_terms_) {
            if (const auto normalized = canonical_term(text)) return intern(*normalized);
        }
        return intern(text);
    };
    parse_triples(triples, [&](const LexicalTriple& triple) {
        const auto subject = resolve(triple[0]);
        const auto predicate = resolve(triple[1]);
        const auto object = resolve(triple[2]);
        if (subject != 0 && predicate != 0 && object != 0) groups[predicate].emplace_back(subject, object);
    });
    for (auto& [predicate, pairs] : groups) {
        std::sort(pairs.begin(), pairs.end());
        pairs.erase(std::unique(pairs.begin(), pairs.end()), pairs.end());
    }
    return groups;
}

Id Graph::lookup(std::string_view term) const {
    const auto normalized = canonical_terms_ ? canonical_term(term) : std::nullopt;
    if (normalized) term = *normalized;
    if (disk_) {
        std::string physical;
        if (visible_blanks_ && term.starts_with("_:")) {
            const auto label = term.substr(2);
            if (!label.starts_with(visible_blanks_->origin) && visible_blanks_->escape.empty()) return 0;
            physical = visible_blanks_->storage(label);
            term = physical;
        }
        if (const auto local = wal_terms_.find(term)) return static_cast<Id>(disk_->count(Disk::Terms) + local);
        return disk_->lookup(term);
    }
    const auto found = ids_.find(term);
    return found == ids_.end() ? 0 : found->second;
}

void Graph::translate_blanks(const BlankEncoder& encode) {
    // Remove old keys before installing new ones: an input label can itself look
    // like the encoded spelling of another label. Triple IDs do not change.
    std::vector<Id> changed;
    for (std::size_t i = 1; i < dictionary_.size(); ++i) {
        if (!dictionary_[i].starts_with("_:")) continue;
        ids_.erase(dictionary_[i]);
        dictionary_[i] = encode(std::string_view(dictionary_[i]).substr(2));
        changed.push_back(static_cast<Id>(i));
    }
    for (const Id id : changed) {
        if (!ids_.emplace(dictionary_[id], id).second) throw std::runtime_error("duplicate dataset blank identity");
    }
}

void Graph::normalize_terms() {
    if (canonical_terms_) return;
    canonical_terms_ = true;
    Graph normalized;
    std::vector<Id> remap(dictionary_.size());
    bool aliases = false;
    for (std::size_t i = 1; i < dictionary_.size(); ++i) {
        const auto value = canonical_term(dictionary_[i]);
        remap[i] = normalized.intern(value ? *value : dictionary_[i]);
        aliases |= remap[i] != i;
    }
    dictionary_ = std::move(normalized.dictionary_);
    ids_ = std::move(normalized.ids_);
    if (!aliases) return;
    TripleGroups groups;
    for (const auto& [predicate, bucket] : buckets_) {
        auto& rows = groups[remap[predicate]];
        for (const auto& block : bucket.so.blocks) {
            std::size_t offset = 0;
            for (std::size_t row = 0; row < block.size; ++row) {
                const auto [s, o] = block.decode(offset);
                rows.emplace_back(remap[s], remap[o]);
            }
        }
    }
    buckets_.clear();
    outgoing_.clear();
    incoming_.clear();
    triple_count_ = 0;
    for (auto& [predicate, rows] : groups) {
        std::sort(rows.begin(), rows.end());
        rows.erase(std::unique(rows.begin(), rows.end()), rows.end());
        add_bucket(predicate, std::move(rows), {}, false);
    }
}

void Graph::read_term(Id id, std::pmr::string& term, TermPages* pages) const {
    const auto base = disk_->count(Disk::Terms);
    if (id <= base) disk_->read_term(id, term, std::numeric_limits<std::size_t>::max(), pages);
    else wal_terms_.read(static_cast<Id>(id - base), term);
    if (visible_blanks_ && term.starts_with("_:"))
        term.assign(visible_blanks_->visible(std::string_view(term).substr(2)));
}

Id Graph::intern(const std::string& term) {
    const auto existing = ids_.find(term);
    if (existing != ids_.end()) return existing->second;
    if (dictionary_.size() > std::numeric_limits<Id>::max()) {
        throw std::length_error("32-bit dictionary ID space exhausted");
    }
    const auto id = static_cast<Id>(dictionary_.size());
    dictionary_.push_back(term);
    ids_.emplace(term, id);
    return id;
}

Graph::Direction Graph::encode(const std::vector<Pair>& pairs, bool object_first) {
    Direction result;
    result.blocks.reserve(pairs.size() / block_rows + (pairs.size() % block_rows != 0));
    for (std::size_t first = 0; first < pairs.size();) {
        const auto last = first + std::min(block_rows, pairs.size() - first);
        Block block;
        block.min_key = pairs[first].first;
        block.max_key = pairs[last - 1].first;
        block.size = last - first;
        block.object_first = object_first;
        const auto key_role = object_first ? 0x80U : 0U;
        for (auto row = first; row < last; ++row) {
            if ((row - first) % Block::restart_interval == 0) {
                block.restarts.push_back(static_cast<std::uint16_t>(block.bytes.size()));
            }
            const auto [key, value] = pairs[row];
            append_id(block.bytes, key, key_role);
            const auto delta = std::int64_t{value} - key;
            const auto encoded_delta = delta < 0 ? -2 * delta - 1 : 2 * delta;
            append_id(block.bytes, static_cast<std::uint64_t>(encoded_delta), key_role ^ 0x80U);
        }
        result.blocks.push_back(std::move(block));
        first = last;
    }
    result.build_index();
    return result;
}

void Graph::index_direction(Id predicate, const std::vector<Pair>& pairs, Postings& postings) {
    for (std::size_t first = 0; first < pairs.size();) {
        const auto key = pairs[first].first;
        auto end = first + 1;
        while (end < pairs.size() && pairs[end].first == key) ++end;
        auto& posting = postings[key];
        const auto count = static_cast<Id>(end - first);  // One row per distinct opposite endpoint.
        posting.total += count;
        posting.entries.emplace_back(predicate, count);
        first = end;
    }
}

void Graph::add_bucket(Id predicate, std::vector<Pair> pairs, Direction primary, bool index) {
    if (index) index_direction(predicate, pairs, outgoing_);
    auto bucket = make_bucket(pairs, std::move(primary));
    if (index) index_direction(predicate, pairs, incoming_);
    register_bucket(predicate, std::move(bucket));
}

Graph::Bucket Graph::make_bucket(std::vector<Pair>& pairs, Direction primary) {
    if (primary.blocks.empty()) primary = encode(pairs, false);
    for (auto& [subject, object] : pairs) std::swap(subject, object);
    std::sort(pairs.begin(), pairs.end());
    return {std::move(primary), encode(pairs, true), pairs.size()};
}

void Graph::PostingDelta::collect(Id predicate, const std::vector<Pair>& existing,
    const std::vector<Pair>& changes, Store::Edit edit, std::size_t changed) {
    if (!eligible) return;
    // Bound candidate lookups, not merely actual changes.
    if (changes.size() > max_pairs - requested) {
        eligible = false;
        return;
    }
    requested += changes.size();
    const auto before = size;
    for (const auto& pair : changes) {
        const bool present = std::binary_search(existing.begin(), existing.end(), pair);
        if (present != (edit == Store::Edit::Delete)) continue;
        if (size > entries.size() - 2) throw std::logic_error("posting delta bound invariant");
        const std::int32_t sign = edit == Store::Edit::Insert ? 1 : -1;
        entries[size++] = {false, pair.first, predicate, sign};
        entries[size++] = {true, pair.second, predicate, sign};
    }
    if (size - before != 2 * changed) throw std::logic_error("posting delta cardinality mismatch");
}

std::uint64_t Graph::apply_changes(std::istream& triples, Store::Edit edit, std::ostream* journal,
                                  const BlankEncoder& encode, PostingDelta* delta) {
    const auto groups = read_triples(triples, edit, encode);
    std::uint64_t changed = 0;
    for (const auto& [predicate, changes] : groups) {
        const auto current = buckets_.find(predicate);
        if (edit == Store::Edit::Delete && current == buckets_.end()) continue;

        std::vector<Pair> existing;
        if (current != buckets_.end()) {
            existing.reserve(static_cast<std::size_t>(current->second.size));
            for (const auto& block : current->second.so.blocks) {
                std::size_t offset = 0;
                for (std::size_t row = 0; row < block.size; ++row) {
                    existing.push_back(block.decode(offset));
                }
            }
        }
        std::vector<Pair> merged;
        if (edit == Store::Edit::Insert) {
            merged.reserve(std::max(existing.size(), changes.size()));
            std::set_union(existing.begin(), existing.end(), changes.begin(), changes.end(),
                           std::back_inserter(merged));
            changed += merged.size() - existing.size();
        } else {
            merged.reserve(existing.size());
            std::set_difference(existing.begin(), existing.end(), changes.begin(), changes.end(),
                                std::back_inserter(merged));
            changed += existing.size() - merged.size();
        }
        if (merged.size() == existing.size()) continue;
        if (delta)
            delta->collect(predicate, existing, changes, edit,
                           edit == Store::Edit::Insert ? merged.size() - existing.size() :
                                                        existing.size() - merged.size());
        if (journal) {
            for (const auto& [subject, object] : changes) {
                const bool present = std::binary_search(existing.begin(), existing.end(), Pair{subject, object});
                if (present == (edit == Store::Edit::Delete)) {
                    *journal << term(subject) << ' ' << term(predicate) << ' ' << term(object) << " .\n";
                }
            }
        }
        if (merged.empty()) buckets_.erase(current);
        else buckets_.insert_or_assign(predicate, make_bucket(merged, {}));
    }
    if (changed == 0) return 0;
    if (edit == Store::Edit::Insert) {
        if (changed > std::numeric_limits<std::uint64_t>::max() - triple_count_) {
            throw std::length_error("triple count overflow");
        }
        triple_count_ += changed;
    } else {
        triple_count_ -= changed;
    }

    return changed;
}

bool Graph::apply_posting_delta(PostingDelta& delta, std::stop_token stop) {
    if (!delta.eligible) return false;
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    check();
    auto& edits = delta.entries;
    const auto key = [](const PostingDelta::Entry& e) {
        return std::tie(e.incoming, e.endpoint, e.predicate);
    };
    std::sort(edits.begin(), edits.begin() + delta.size,
              [&](const auto& a, const auto& b) { return key(a) < key(b); });
    // Compact signed deltas in place; at most max_pairs terms in any sum.
    std::size_t compact = 0;
    for (std::size_t first = 0; first < delta.size;) {
        auto end = first + 1;
        std::int64_t sum = edits[first].change;
        while (end < delta.size && key(edits[end]) == key(edits[first])) sum += edits[end++].change;
        if (sum) {
            edits[compact] = edits[first];
            edits[compact++].change = static_cast<std::int32_t>(sum);
        }
        first = end;
    }
    const auto group_end = [&](std::size_t first) {
        auto end = first + 1;
        while (end < compact && edits[end].incoming == edits[first].incoming &&
               edits[end].endpoint == edits[first].endpoint) ++end;
        return end;
    };
    // Deterministic cap preflight before modifying any posting.
    for (std::size_t first = 0; first < compact; first = group_end(first)) {
        check();
        const auto& map = edits[first].incoming ? incoming_ : outgoing_;
        const auto pos = map.find(edits[first].endpoint);
        if (pos != map.end()) {
            const auto old_size = pos->second.size();
            if (old_size > PostingDelta::max_old_entries - delta.old_entries) return false;
            delta.old_entries += old_size;
        }
    }
    for (std::size_t first = 0; first < compact;) {
        check();
        const auto end = group_end(first);
        auto& map = edits[first].incoming ? incoming_ : outgoing_;
        const auto endpoint = edits[first].endpoint;
        const auto pos = map.find(endpoint);
        const Posting* old = pos == map.end() ? nullptr : &pos->second;
        const auto old_size = old ? old->size() : 0;
#ifndef TRIPLEBIT_PRIVATE_MEMORY_POSTING_DEGREE_ONLY
        Posting next;
        next.entries.reserve(old_size + end - first);
#endif
        Posting::Iterator iterator;
        Id old_pred = 0, old_degree = 0, previous = 0;
        std::size_t rank = 0;
        std::uint64_t old_total = 0;
        const auto advance = [&] {
            old_pred = old ? iterator.next(*old) : 0;
            if (!old_pred) {
                if (rank != old_size || (old && old_total != old->total))
                    throw std::logic_error("posting delta old total mismatch");
                old_degree = 0;
                return;
            }
            if (rank >= old_size || old_pred <= previous)
                throw std::logic_error("posting delta old ordering mismatch");
            old_degree = old->bits.empty() ? old->entries[rank].second : old->counts[rank];
            if (!old_degree || old_degree > std::numeric_limits<std::uint64_t>::max() - old_total)
                throw std::logic_error("posting delta old degree mismatch");
            old_total += old_degree;
            previous = old_pred;
            ++rank;
        };
        advance();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_POSTING_DEGREE_ONLY
        // One signed change to the first existing predicate, with a strictly
        // positive degree after the edit, leaves all encoded predicate ranks
        // unchanged. Most singleton-predicate postings satisfy this shape.
        // Reuse the original validating iterator exactly once; no extra scan
        // or candidate lookup, and no mutation until the old total is proved.
        if (old && end - first == 1 && old_pred == edits[first].predicate) {
            const auto before = old_degree;
            const auto updated = static_cast<std::int64_t>(before) + edits[first].change;
            if (updated > 0 && updated <= std::numeric_limits<Id>::max()) {
                while (old_pred) advance();
                const auto remainder = old_total - before;
                if (static_cast<std::uint64_t>(updated) >
                    std::numeric_limits<std::uint64_t>::max() - remainder)
                    throw std::logic_error("posting delta total overflow");
                auto& posting = pos->second;
                if (posting.bits.empty())
                    posting.entries.front().second = static_cast<Id>(updated);
                else
                    posting.counts.front() = static_cast<Id>(updated);
                posting.total = remainder + static_cast<std::uint64_t>(updated);
                first = end;
                continue;
            }
        }
        // All other shapes run the original merge, starting with the already
        // validated first entry. Membership/degree-zero changes still reseal.
        Posting next;
        next.entries.reserve(old_size + end - first);
#endif
        std::size_t i = first;
        while (old_pred || i < end) {
            const auto predicate = !old_pred ? edits[i].predicate :
                i == end ? old_pred : std::min(old_pred, edits[i].predicate);
            const auto degree = old_pred == predicate ? old_degree : Id{0};
            const auto change = i < end && edits[i].predicate == predicate ? edits[i++].change : 0;
            const auto updated = static_cast<std::int64_t>(degree) + change;
            if (updated < 0 || updated > std::numeric_limits<Id>::max())
                throw std::logic_error("posting delta degree overflow");
            if (updated) {
                if (static_cast<std::uint64_t>(updated) > std::numeric_limits<std::uint64_t>::max() - next.total)
                    throw std::logic_error("posting delta total overflow");
                next.total += static_cast<std::uint64_t>(updated);
                next.entries.emplace_back(predicate, static_cast<Id>(updated));
            }
            if (old_pred == predicate) advance();
        }
        if (next.entries.empty()) {
            if (old) map.erase(pos);
        } else {
            next.seal();
            map.insert_or_assign(endpoint, std::move(next));
        }
        first = end;
    }
    check();
    return true;
}

void Graph::rebuild_postings() {
    outgoing_.clear();
    incoming_.clear();
    for (const auto& [predicate, bucket] : buckets_) {
        const auto build = [&](const Direction& direction, Postings& postings) {
            Id previous = 0;
            for (const auto& block : direction.blocks) {
                std::size_t offset = 0;
                for (std::size_t row = 0; row < block.size; ++row) {
                    const auto id = block.decode(offset).first;
                    auto& posting = postings[id];
                    if (id != previous) posting.entries.emplace_back(predicate, 0);
                    ++posting.total;
                    ++posting.entries.back().second;
                    previous = id;
                }
            }
        };
        build(bucket.so, outgoing_);
        build(bucket.os, incoming_);
    }
    seal_indexes();
}

void Graph::register_bucket(Id predicate, Bucket bucket) {
    if (bucket.size > std::numeric_limits<std::uint64_t>::max() - triple_count_) {
        throw std::length_error("triple count overflow");
    }
    triple_count_ += bucket.size;
    buckets_.emplace(predicate, std::move(bucket));
}

const Graph::Posting* Graph::posting(const Postings& postings, Id key) const {
    const auto entry = postings.find(key);
    return entry == postings.end() ? nullptr : &entry->second;
}

void Graph::Posting::seal() {
    if (entries.size() < 8) return;

    // A literal encodes one 7-bit group. A fill encodes 1–63 repeated
    // all-zero or all-one groups. Leading and trailing zero groups are implicit.
    std::vector<std::uint8_t> encoded;
    const auto append_fill = [&](unsigned marker, std::uint64_t length) {
        while (length != 0) {
            if (!encoded.empty() && (encoded.back() & 0xc0U) == marker) {
                const auto extra = std::min<std::uint64_t>(length, 63 - (encoded.back() & 0x3fU));
                encoded.back() += static_cast<std::uint8_t>(extra);
                length -= extra;
                if (length == 0) return;
            }
            const auto run = std::min<std::uint64_t>(length, 63);
            encoded.push_back(static_cast<std::uint8_t>(marker | run));
            length -= run;
        }
    };
    const auto start = entries.front().first / 7U;
    std::uint64_t group = start;
    const auto budget = entries.size() * sizeof(Id);
    for (std::size_t i = 0; i < entries.size();) {
        const auto next = entries[i].first / 7U;
        const auto gap = next - group;
        if (gap / 63 >= budget - encoded.size()) return;
        append_fill(0x80U, gap);
        unsigned literal = 0;
        do {
            literal |= 1U << (entries[i].first % 7U);
            ++i;
        } while (i < entries.size() && entries[i].first / 7U == next);
        if (literal == 0x7fU) append_fill(0xc0U, 1);
        else encoded.push_back(static_cast<std::uint8_t>(literal));
        if (encoded.size() >= budget) return;
        group = next + 1;
    }
    counts.reserve(entries.size());
    for (const auto& [predicate, count] : entries) counts.push_back(count);
    first_group = start;
    bits = std::move(encoded);
    std::vector<std::pair<Id, Id>>{}.swap(entries);
}

Id Graph::Posting::degree(Id predicate) const {
    if (bits.empty()) {
        const auto entry = std::lower_bound(entries.begin(), entries.end(), predicate,
            [](const auto& item, Id id) { return item.first < id; });
        return entry == entries.end() || entry->first != predicate ? 0 : entry->second;
    }
    const std::uint64_t target = predicate / 7U;
    const auto bit = predicate % 7U;
    if (target < first_group) return 0;
    auto group = first_group;
    std::size_t rank = 0;
    for (const unsigned byte : bits) {
        if (byte < 0x80U) {
            if (target == group) {
                const auto mask = 1U << bit;
                return (byte & mask) == 0 ? 0 : counts[rank + std::popcount(byte & (mask - 1))];
            }
            rank += std::popcount(byte);
            ++group;
        } else {
            const auto run = byte & 0x3fU;
            const auto set = (byte & 0x40U) != 0;
            if (target < group + run) {
                return set ? counts[rank + (target - group) * 7 + bit] : 0;
            }
            if (set) rank += run * 7;
            group += run;
        }
    }
    return 0;
}

Id Graph::Posting::Iterator::next(const Posting& posting) {
    if (posting.bits.empty()) {
        return entry == posting.entries.size() ? 0 : posting.entries[entry++].first;
    }
    if (byte == 0) group = posting.first_group;
    for (;;) {
        if (literal != 0) {
            const auto bit = std::countr_zero(literal);
            literal &= literal - 1;
            return static_cast<Id>((group - 1) * 7 + bit);
        }
        if (group < ones_end) {
            ++group;
            literal = 0x7fU;
        } else if (byte < posting.bits.size()) {
            const auto code = posting.bits[byte++];
            if (code < 0x80U) {
                literal = code;
                ++group;
            } else if ((code & 0x40U) != 0) {
                ones_end = group + (code & 0x3fU);
            } else {
                group += code & 0x3fU;
            }
        } else {
            return 0;
        }
    }
}

void Graph::seal_indexes() {
    for (auto* index : {&outgoing_, &incoming_}) {
        for (auto& [key, posting] : *index) posting.seal();
    }
}

std::vector<Graph::PredicateStats> Graph::collect_statistics(std::stop_token stop) const {
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    check();
    const auto summarize = [&](const Direction& direction) {
        EndpointStats stats;
        Id previous = 0, frequency = 0;
        for (const auto& block : direction.blocks) {
            observe_recovery_stage(RecoveryStage::DatasetStatisticsCollectBlock);
            check();
            std::size_t offset = 0;
            for (std::size_t row = 0; row < block.size; ++row) {
                const auto key = block.decode(offset).first;
                if (key != previous) {
                    ++stats.distinct;
                    previous = key;
                    frequency = 0;
                }
                if (++frequency > stats.peak) {
                    stats.mode = key;
                    stats.peak = frequency;
                }
            }
        }
        return stats;
    };
    std::vector<PredicateStats> result;
    result.reserve(buckets_.size());
    for (const auto& [predicate, bucket] : buckets_) {
        check();
        result.push_back({predicate, bucket.size, summarize(bucket.so), summarize(bucket.os)});
    }
    check();
    return result;
}

const Graph::PredicateStats* Graph::statistics(Id predicate) const {
    const auto pos = std::lower_bound(statistics_.begin(), statistics_.end(), predicate,
        [](const PredicateStats& entry, Id value) { return entry.predicate < value; });
    return pos != statistics_.end() && pos->predicate == predicate ? &*pos : nullptr;
}

std::uint64_t Graph::disk_base_predicate_rows(Id predicate) const {
    return disk_->bucket(predicate)[1];
}

std::uint64_t Graph::checked_disk_degree(bool incoming, Id endpoint, Id predicate,
                                         DegreeCache* degrees, bool cursor_probe) const {
    if (!degrees) return disk_->degree(incoming, endpoint, predicate);
    if (degrees->owner != this) {
        *degrees = DegreeCache{};
        degrees->owner = this;
    }
    auto& entries = degrees->direction[incoming ? 1 : 0];
    // Mix both exact ID keys before selecting a slot, not the result.
    const auto hash = (std::uint64_t{endpoint} * 0x9e3779b1ULL) ^
        (std::uint64_t{predicate} * 0x85ebca77ULL);
    auto& entry = entries[(hash ^ (hash >> 16)) % entries.size()];
    if (entry.endpoint == endpoint && entry.predicate == predicate) {
        if (cursor_probe) observe_recovery_stage(RecoveryStage::DiskScanDegreeReuse);
        return entry.rows;
    }
    const auto rows = disk_->degree(incoming, endpoint, predicate, &degrees->prefix[incoming ? 1 : 0]);
    entry = {endpoint, predicate, rows};
    return rows;
}

std::uint64_t Graph::eager_count(Id subject, Id predicate, Id object) const {
    if (disk_ || (subject && object)) throw std::logic_error("invalid eager metadata count scope");
    if (subject || object) {
        const auto* entry = subject ? posting(outgoing_, subject) : posting(incoming_, object);
        if (!entry) return 0;
        return predicate ? entry->degree(predicate) : entry->total;
    }
    if (!predicate) return triple_count_;
    const auto entry = buckets_.find(predicate);
    return entry == buckets_.end() ? 0 : entry->second.size;
}

std::size_t Graph::eager_predicate_count_bound(Id subject, Id object) const {
    if (disk_ || (subject && object)) throw std::logic_error("invalid eager metadata group scope");
    if (!subject && !object) return buckets_.size();
    const auto* entry = subject ? posting(outgoing_, subject) : posting(incoming_, object);
    return entry ? entry->size() : 0;
}

std::vector<std::pair<Id, std::uint64_t>> Graph::eager_predicate_counts(
    Id subject, Id object, std::size_t max_groups, std::stop_token stop) const {
    const auto groups = eager_predicate_count_bound(subject, object);
    if (groups > max_groups) throw std::logic_error("eager metadata group limit exceeded");
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    check();
    std::vector<std::pair<Id, std::uint64_t>> result;
    result.reserve(groups);
    if (!subject && !object) {
        for (const auto& [predicate, bucket] : buckets_) {
            check();
            if (bucket.size) result.emplace_back(predicate, bucket.size);
        }
    } else if (const auto* entries = subject ? posting(outgoing_, subject) : posting(incoming_, object)) {
        // Posting::seal stores counts in the same ascending predicate order
        // as Iterator::next, so compressed postings need just one pass.
        Posting::Iterator iterator;
        std::size_t index = 0;
        for (Id predicate = iterator.next(*entries); predicate; predicate = iterator.next(*entries), ++index) {
            check();
            const auto rows = entries->bits.empty() ? entries->entries.at(index).second : entries->counts.at(index);
            if (rows) result.emplace_back(predicate, rows);
        }
    }
    return result;
}

std::uint64_t Graph::estimate(Id subject, Id predicate, Id object,
                              std::optional<std::uint64_t> base_predicate_rows) const {
    return estimate(subject, predicate, object, base_predicate_rows, nullptr);
}

std::uint64_t Graph::estimate(Id subject, Id predicate, Id object,
                              std::optional<std::uint64_t> base_predicate_rows,
                              DegreeCache* degrees) const {
    if (disk_) {
        const auto degree = [&](bool incoming, Id endpoint) {
            return checked_disk_degree(incoming, endpoint, predicate, degrees);
        };
        const auto conservative = [&](std::uint64_t base) {
            if (base >= triple_count_ || disk_insertions_ >= triple_count_ - base) return triple_count_;
            return base + disk_insertions_;
        };
        // The summary is exact only for a slot that has never collided.
        // An unknown or inconsistent delta reverts to the existing safe
        // global insertion bound. Keep an originally nonzero bound
        // nonzero even when a planning hint reaches zero, so a hint can
        // never introduce new zero-pruning behavior.
        const auto adjusted = [&](std::uint64_t base, std::optional<std::int64_t> delta) {
            const auto fallback = conservative(base);
            if (!delta) return fallback;
            std::uint64_t rows;
            if (*delta < 0) {
                const auto removed = static_cast<std::uint64_t>(-*delta);
                if (removed > base) return fallback;
                rows = base - removed;
            } else {
                const auto added = static_cast<std::uint64_t>(*delta);
                if (base > triple_count_ || added > triple_count_ - base) return fallback;
                rows = base + added;
            }
            if (rows > triple_count_ || rows > fallback) return fallback;
            return rows == 0 && fallback != 0 ? std::uint64_t{1} : rows;
        };
        if (predicate != 0) {
            const auto base = base_predicate_rows ? *base_predicate_rows : disk_base_predicate_rows(predicate);
            auto count = adjusted(base, overlay_estimates_ ? overlay_estimates_->predicate(predicate) : std::nullopt);
            if (subject != 0) count = std::min(count, adjusted(degree(false, subject),
                overlay_estimates_ ? overlay_estimates_->degree(false, predicate, subject) : std::nullopt));
            if (object != 0) count = std::min(count, adjusted(degree(true, object),
                overlay_estimates_ ? overlay_estimates_->degree(true, predicate, object) : std::nullopt));
            return count;
        }
        auto count = disk_->triples;
        if (predicate == 0 && subject != 0) {
            const auto [first, last] = disk_->postings(false, subject);
            if (first == last) count = 0;
            if (last - first == 1) count = std::min(count, disk_->record(Disk::Outgoing, first)[2]);
        }
        if (predicate == 0 && object != 0) {
            const auto [first, last] = disk_->postings(true, object);
            if (first == last) count = 0;
            if (last - first == 1) count = std::min(count, disk_->record(Disk::Incoming, first)[2]);
        }
        return conservative(count);
    }
    auto count = triple_count_;
    if (predicate != 0) {
        const auto entry = buckets_.find(predicate);
        if (entry == buckets_.end()) return 0;
        count = entry->second.size;
    }
    const auto bound = [&](const Postings& index, Id id) -> std::uint64_t {
        const auto* entries = posting(index, id);
        if (entries == nullptr) return 0;
        return predicate != 0 ? entries->degree(predicate) : entries->total;
    };
    if (subject != 0) count = std::min(count, bound(outgoing_, subject));
    if (object != 0) count = std::min(count, bound(incoming_, object));
    return count;
}

}  // namespace triplebit::detail

namespace triplebit {

Store::Store() : Store(std::make_shared<detail::Graph>()) {}

Store::Store(std::shared_ptr<const detail::Graph> graph) : graph_(std::move(graph)) {}

Store Store::build(std::istream& triples) {
    return Store(std::make_shared<detail::Graph>(detail::Graph::build(triples)));
}

std::uint64_t Store::size() const {
    return graph_->size();
}

}  // namespace triplebit
