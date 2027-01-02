#include "disk.hpp"
#include "recovery_test.hpp"
#include "rdf/rdf_value.hpp"
#include "sparql/syntax.hpp"

#include <algorithm>
#include <bit>
#include <cmath>
#ifndef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
#include <cstring>
#endif
#include <iterator>
#include <limits>
#include <stdexcept>

namespace triplebit::detail {

namespace {

void append_id(std::vector<std::uint8_t>& bytes, std::uint64_t value, unsigned role) {
    do {
        bytes.push_back(static_cast<std::uint8_t>((value & 0x7fU) | role));
        value >>= 7;
    } while (value != 0);
}

std::uint64_t read_id(const std::vector<std::uint8_t>& bytes, std::size_t& offset, unsigned role) {
#ifndef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
    // The high bit changes role between adjacent key/delta IDs. With eight
    // readable bytes, find the first other-role byte in one integer word,
    // then compact the low seven bits of each of at most five ID bytes.
    // No vector ISA or alignment assumption; unsupported endian order,
    // short tails, malformed and noncanonical encodings use the exact
    // original decoder (including its exception and offset behavior).
    if constexpr (std::endian::native == std::endian::little) {
        if ((role == 0 || role == 0x80U) && offset <= bytes.size() && bytes.size() - offset >= 8) {
            static_assert(sizeof(std::uint64_t) == 8);
            constexpr std::uint64_t roles = 0x8080808080808080ULL;
            std::uint64_t word;
            std::memcpy(&word, bytes.data() + offset, sizeof(word));
            const auto changed = (word ^ (role == 0x80U ? roles : 0ULL)) & roles;
            const auto length = static_cast<unsigned>(std::countr_zero(changed)) / 8U;
            if (length >= 1 && length <= 5 &&
                (length == 1 || ((word >> ((length - 1) * 8)) & 0x7fU) != 0)) {
                const auto packed = (word & 0x000000000000007fULL) |
                    ((word & 0x0000000000007f00ULL) >> 1) |
                    ((word & 0x00000000007f0000ULL) >> 2) |
                    ((word & 0x000000007f000000ULL) >> 3) |
                    ((word & 0x0000007f00000000ULL) >> 4);
                offset += length;
                return packed & ((std::uint64_t{1} << (length * 7)) - 1);
            }
        }
    }
#endif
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

bool Graph::Block::word_decoder_enabled() noexcept {
#ifndef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
    return std::endian::native == std::endian::little;
#else
    return false;
#endif
}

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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    if (frozen_dictionary_) {
        const auto& index = frozen_dictionary_->ids;
        const auto found = index.find(term);
        return found == index.end() ? 0 : found->second;
    }
#endif
    const auto found = ids_.find(term);
    return found == ids_.end() ? 0 : found->second;
}

void Graph::translate_blanks(const BlankEncoder& encode) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    materialize_inline_dictionary();
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot remap frozen endpoint IDs");
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    materialize_inline_dictionary();
#endif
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

#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
void Graph::freeze_inline_dictionary() {
    if (frozen_dictionary_) return;
    if (disk_ || visible_blanks_ || dictionary_.empty() || !dictionary_.front().empty() ||
        ids_.size() != dictionary_.size() - 1)
        throw std::logic_error("invalid inline volatile dictionary");
    // Move existing containers without reconstructing, renumbering or
    // duplicating lexical entries. Allocate only the owner first; until
    // it is installed the creating stage remains private.
    auto owner = std::make_shared<FrozenDictionary>();
    owner->terms.swap(dictionary_);
    owner->ids.swap(ids_);
    frozen_dictionary_ = std::move(owner);
}

void Graph::materialize_inline_dictionary() {
    if (!frozen_dictionary_) return;
    // Complete both allocating copies before mutating the private graph.
    // On failure the old immutable owner and both inline fields stay intact.
    auto terms = frozen_dictionary_->terms;
    auto index = frozen_dictionary_->ids;
    dictionary_.swap(terms);
    ids_.swap(index);
    frozen_dictionary_.reset();
}
#endif

Id Graph::intern(const std::string& term) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    if (frozen_dictionary_) {
        const auto& index = frozen_dictionary_->ids;
        const auto found = index.find(term);
        if (found != index.end()) return found->second;
        materialize_inline_dictionary();
    }
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot mutate frozen endpoint index");
#endif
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

std::uint64_t Graph::apply_changes(std::istream& triples, Store::Edit edit, std::ostream* journal, const BlankEncoder& encode) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot mutate frozen endpoint index");
#endif
    const auto groups = read_triples(triples, edit, encode);
#if defined(TRIPLEBIT_PRIVATE_MEMORY_DSS_SUFFIX_SPLICE) && TRIPLEBIT_PRIVATE_MEMORY_DSS_SUFFIX_SPLICE
    return apply_parsed_changes(groups, edit, journal);
}

std::uint64_t Graph::apply_parsed_changes(const TripleGroups& groups, Store::Edit edit, std::ostream* journal) {
#endif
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

#if defined(TRIPLEBIT_PRIVATE_MEMORY_DSS_SUFFIX_SPLICE) && TRIPLEBIT_PRIVATE_MEMORY_DSS_SUFFIX_SPLICE
std::uint64_t Graph::apply_volatile_suffix(std::istream& triples, Store::Edit edit,
                                            const Graph& base, std::stop_token stop) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot mutate frozen endpoint index");
#endif
    if (this == &base || disk_ || base.disk_ || visible_blanks_ || base.visible_blanks_ ||
        !canonical_terms_ || !base.canonical_terms_ || triple_count_ != base.triple_count_)
        throw std::logic_error("DSS private eager graph invariant");
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    const auto base_slots = base.dictionary_view().size();
    // Authoritative resolution/deduplication once, including canonical aliases.
    // Declines always continue through the unchanged parsed-groups loop.
    const auto groups = read_triples(triples, edit);
    const auto fallback = [&] { return apply_parsed_changes(groups, edit, nullptr); };
    if (groups.size() != 1 || dictionary_view().size() != base_slots) return fallback();
    const auto& [predicate, changes] = *groups.begin();
    constexpr std::size_t max_edits = 64;
    constexpr std::size_t max_tail_blocks = 4;
    if (changes.empty() || changes.size() > max_edits) return fallback();
    const auto current = buckets_.find(predicate);
    const auto original = base.buckets_.find(predicate);
    if (original == base.buckets_.end()) return fallback();
    if (current == buckets_.end() || current->second.size != original->second.size)
        throw std::logic_error("DSS private bucket invariant");
    auto& bucket = current->second;
    const auto old_count = bucket.size;
    if (old_count < 16 * block_rows || old_count > std::vector<Pair>{}.max_size()) return fallback();
    const auto count = static_cast<std::size_t>(old_count);
    if (edit == Store::Edit::Insert && changes.size() > std::vector<Pair>{}.max_size() - count)
        return fallback();
    const auto blocks_for = [](std::size_t n) {
        return n ? (n - 1) / block_rows + 1 : std::size_t{0};
    };
    const auto valid_id = [&](Id id) {
        return id != 0 && static_cast<std::uint64_t>(id) < base_slots;
    };
    const auto valid_pair = [&](Pair pair) {
        return valid_id(pair.first) && valid_id(pair.second);
    };
    if (!valid_id(predicate) || !std::all_of(changes.begin(), changes.end(), valid_pair) ||
        std::adjacent_find(changes.begin(), changes.end(), std::greater_equal<>{}) != changes.end())
        throw std::logic_error("DSS exact parsed ID invariant");

    struct Fence {
        std::size_t first;
        Pair predecessor;
    };
    struct Suffix {
        std::size_t first;
        std::size_t changed;
        std::uint64_t affected;
        std::vector<Pair> rows;
    };
    constexpr auto interval = Block::restart_interval;
    const auto metadata = [&](const Direction& direction, std::size_t i, bool object_first) -> const Block& {
        if (i > (count - 1) / block_rows) throw std::logic_error("DSS block rank invariant");
        const auto& block = direction.blocks.at(i);
        const auto expected = std::min(block_rows, count - i * block_rows);
        if (!expected || block.size != expected || block.object_first != object_first ||
            !valid_id(block.min_key) || !valid_id(block.max_key) || block.min_key > block.max_key ||
            block.bytes.size() < 2 * expected || block.bytes.size() > 10 * expected ||
            block.restarts.size() != (expected - 1) / interval + 1 ||
            block.restarts.empty() || block.restarts.front() != 0 ||
            block.restarts.back() >= block.bytes.size() ||
            std::adjacent_find(block.restarts.begin(), block.restarts.end(),
                               std::greater_equal<>{}) != block.restarts.end())
            throw std::logic_error("DSS block metadata invariant");
        return block;
    };
    const auto fence = [&](const Direction& direction, const std::vector<Pair>& edits,
                           bool object_first) -> std::optional<Fence> {
        const auto& blocks = direction.blocks;
        if (blocks.size() != blocks_for(count))
            throw std::logic_error("DSS block partition invariant");
        const auto floor = blocks.size() - max_tail_blocks;
        const auto last_pair = [&](std::size_t i) {
            const auto& block = metadata(direction, i, object_first);
            const auto pair = block.at(block.size - 1);
            if (!valid_pair(pair) || pair.first != block.max_key)
                throw std::logic_error("DSS full-pair fence invariant");
            return pair;
        };
        // One predecessor and up to four suffix fences, full (key,value)
        // rather than key-only: equal keys may span block boundaries.
        auto predecessor = last_pair(floor - 1);
        if (!(predecessor < edits.front())) return std::nullopt;
        auto first = floor;
        auto before_last = predecessor;
        for (; first < blocks.size(); ++first) {
            const auto last = last_pair(first);
            if (!(predecessor < last)) throw std::logic_error("DSS fence ordering invariant");
            if (!(last < edits.front())) break;
            before_last = predecessor;
            predecessor = last;
        }
        // An append after a partial block must re-encode that block.
        if (first == blocks.size() && count % block_rows != 0) {
            --first;
            predecessor = before_last;
        }
        if (first > count / block_rows) throw std::logic_error("DSS full prefix invariant");
        const auto prefix = first * block_rows;
        if (count - prefix > max_tail_blocks * block_rows)
            throw std::logic_error("DSS prefix row invariant");
        return Fence{first, predecessor};
    };
    const auto plan = [&](const Direction& direction, const std::vector<Pair>& edits,
                          bool object_first, Fence rank) -> Suffix {
        check();
        const auto& blocks = direction.blocks;
        const auto first = rank.first;
        const auto predecessor = rank.predecessor;
        const auto prefix = first * block_rows;
        std::vector<Pair> tail;
        tail.reserve(count - prefix);
        auto prev = predecessor;
        for (auto i = first; i < blocks.size(); ++i) {
            const auto& block = metadata(direction, i, object_first);
            std::size_t offset = 0;
            for (std::size_t row = 0; row < block.size; ++row) {
                if (row % interval == 0 && block.restarts[row / interval] != offset)
                    throw std::logic_error("DSS restart invariant");
                const auto pair = block.decode(offset);
                if (!valid_pair(pair) || !(prev < pair) ||
                    (row == 0 && pair.first != block.min_key) ||
                    (row + 1 == block.size && pair.first != block.max_key))
                    throw std::logic_error("DSS suffix ordering invariant");
                tail.push_back(pair);
                prev = pair;
            }
            if (offset != block.bytes.size())
                throw std::logic_error("DSS suffix encoding invariant");
        }
        if (tail.size() != count - prefix || !(predecessor < edits.front()))
            throw std::logic_error("DSS complete suffix invariant");
        check();
        std::vector<Pair> merged;
        if (edit == Store::Edit::Insert) {
            merged.reserve(tail.size() + edits.size());  // <= 4096 + 64
            std::set_union(tail.begin(), tail.end(), edits.begin(), edits.end(),
                           std::back_inserter(merged));
        } else {
            merged.reserve(tail.size());
            std::set_difference(tail.begin(), tail.end(), edits.begin(), edits.end(),
                                std::back_inserter(merged));
        }
        if ((!merged.empty() && !(predecessor < merged.front())) ||
            std::adjacent_find(merged.begin(), merged.end(), std::greater_equal<>{}) != merged.end() ||
            (edit == Store::Edit::Insert ? merged.size() < tail.size() : merged.size() > tail.size()))
            throw std::logic_error("DSS replacement ordering invariant");
        const auto changed = edit == Store::Edit::Insert ?
            merged.size() - tail.size() : tail.size() - merged.size();
        // Independently certify the exact affected edit IDs, not merely a
        // cardinality that could conceal an SO/OS disagreement.
        std::uint64_t affected = 0;
        for (std::size_t i = 0; i < edits.size(); ++i) {
            const auto present = std::binary_search(tail.begin(), tail.end(), edits[i]);
            if (present == (edit == Store::Edit::Delete)) affected |= std::uint64_t{1} << i;
        }
        if (changed > edits.size() || static_cast<std::size_t>(std::popcount(affected)) != changed)
            throw std::logic_error("DSS replacement count invariant");
        check();
        return Suffix{first, changed, affected, std::move(merged)};
    };

    // Prove both physical rank fences before decoding or allocating a suffix.
    // A one-direction decline never retains a candidate row buffer on fallback.
    const auto so_fence = fence(bucket.so, changes, false);
    if (!so_fence) return fallback();
    std::vector<Pair> transpose;
    transpose.reserve(changes.size());
    for (const auto& [s, o] : changes) transpose.emplace_back(o, s);
    std::sort(transpose.begin(), transpose.end());
    const auto os_fence = fence(bucket.os, transpose, true);
    if (!os_fence) {
        std::vector<Pair>().swap(transpose);
        return fallback();
    }
    auto so = plan(bucket.so, changes, false, *so_fence);
    auto os = plan(bucket.os, transpose, true, *os_fence);
    if (so.changed != os.changed) throw std::logic_error("DSS dual count invariant");
    for (std::size_t i = 0; i < transpose.size(); ++i) {
        const auto& [o, s] = transpose[i];
        const Pair forward{s, o};
        const auto it = std::lower_bound(changes.begin(), changes.end(), forward);
        if (it == changes.end() || *it != forward ||
            ((os.affected >> i) & 1U) != ((so.affected >> (it - changes.begin())) & 1U))
            throw std::logic_error("DSS dual affected-pair invariant");
    }
    std::vector<Pair>().swap(transpose);
    const auto changed = so.changed;
    if (changed == 0) return 0;
    if (edit == Store::Edit::Insert && changed > std::numeric_limits<std::uint64_t>::max() - triple_count_)
        throw std::length_error("triple count overflow");
    if (edit == Store::Edit::Delete && (changed > old_count || changed > triple_count_))
        throw std::logic_error("DSS deletion count invariant");
    const auto new_count = edit == Store::Edit::Insert ? count + changed : count - changed;
    if (new_count == 0 || so.first > new_count / block_rows ||
        os.first > new_count / block_rows ||
        so.rows.size() != new_count - so.first * block_rows ||
        os.rows.size() != new_count - os.first * block_rows ||
        blocks_for(new_count) > std::vector<Block>{}.max_size())
        throw std::logic_error("DSS exact new size invariant");
    const auto encode_tail = [&](Suffix& suffix, bool object_first) {
        check();
        auto result = encode(suffix.rows, object_first);
        if (result.blocks.size() != blocks_for(suffix.rows.size()) ||
            suffix.first + result.blocks.size() != blocks_for(new_count) ||
            !result.index.empty())
            throw std::logic_error("DSS replacement encoding invariant");
        // Release logical row buffers before final full-size metadata vectors.
        std::vector<Pair>().swap(suffix.rows);
        return result;
    };
    auto replacement_so = encode_tail(so, false);
    auto replacement_os = encode_tail(os, true);
    check();
    // Reconstruct the same fresh final vector reserve path as Graph::encode,
    // avoiding geometric append growth or retained oversized delete capacity.
    Direction final_so, final_os;
    final_so.blocks.reserve(blocks_for(new_count));
    final_os.blocks.reserve(blocks_for(new_count));
    const auto install = [&](Direction& result, Direction& old, Direction& tail, std::size_t first) {
        for (std::size_t i = 0; i < first; ++i)
            result.blocks.push_back(std::move(old.blocks[i]));
        for (auto& block : tail.blocks) result.blocks.push_back(std::move(block));
        if (result.blocks.size() != blocks_for(new_count))
            throw std::logic_error("DSS final block invariant");
        // The destination index starts empty even when build_index() skips.
        result.build_index();
    };
    // Both tails and final metadata reserves succeeded. From here any
    // failure discards the entire unpublished stage; never retry partially.
    install(final_so, bucket.so, replacement_so, so.first);
    check();
    install(final_os, bucket.os, replacement_os, os.first);
    check();
    bucket.so = std::move(final_so);
    bucket.os = std::move(final_os);
    bucket.size = new_count;
    if (edit == Store::Edit::Insert) triple_count_ += changed;
    else triple_count_ -= changed;
    check();
    return changed;
}
#endif
void Graph::rebuild_postings() {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    frozen_endpoints_.reset();
    incoming_overrides_.clear();
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot mutate frozen endpoint index");
#endif
    if (bucket.size > std::numeric_limits<std::uint64_t>::max() - triple_count_) {
        throw std::length_error("triple count overflow");
    }
    triple_count_ += bucket.size;
    buckets_.emplace(predicate, std::move(bucket));
}

#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
void Graph::freeze_inline_endpoints() {
    if (frozen_endpoints_ || !canonical_terms_ || on_disk() || has_dataset_blanks() ||
        buckets_.size() != 1 || triple_count_ < 4096 || triple_count_ > 65536 ||
        outgoing_.size() + incoming_.size() < 4096) return;
    auto owner = std::make_shared<FrozenEndpoints>();
    owner->outgoing.swap(outgoing_);
    owner->incoming.swap(incoming_);
    frozen_endpoints_ = std::move(owner);
}

bool Graph::stage_endpoint_swap(const Graph& base, Id predicate, Id removed, Id inserted) {
    // Called only after the unchanged DATA parser and original private
    // bucket mutations have reported an exact one-delete/one-insert receipt.
    // No publication or queries against this private Graph have occurred.
    if (!base.frozen_endpoints_ || !canonical_terms_ || on_disk() || has_dataset_blanks() ||
        buckets_.size() != 1 || buckets_.begin()->first != predicate ||
        triple_count_ != base.triple_count_ || removed == inserted) return false;
    if (frozen_endpoints_ || !outgoing_.empty() || !incoming_.empty() ||
        !incoming_overrides_.empty() || base.incoming_overrides_.size() > endpoint_override_cap)
        throw std::logic_error("invalid endpoint staging state");
    const auto degree = [&](const Posting* posting) -> std::uint64_t {
        if (!posting) return 0;
        if (!posting->bits.empty() || posting->entries.size() != 1 ||
            posting->entries.front().first != predicate ||
            posting->entries.front().second != posting->total ||
            posting->total == 0 || posting->total > triple_count_)
            throw std::logic_error("invalid single-predicate endpoint posting");
        return posting->total;
    };
    const auto& root = base.frozen_endpoints_->incoming;
    const auto root_degree = [&](Id id) {
        const auto it = root.find(id);
        return degree(it == root.end() ? nullptr : &it->second);
    };
    const auto lower = [](auto& records, Id id) {
        return std::lower_bound(records.begin(), records.end(), id,
            [](const IncomingOverride& record, Id key) { return record.first < key; });
    };
    const auto old_count = degree(base.posting(base.incoming_, removed));
    const auto new_count = degree(base.posting(base.incoming_, inserted));
    if (!old_count || new_count >= triple_count_)
        throw std::logic_error("invalid endpoint replacement degrees");
    const std::array<Id, 2> keys{removed, inserted};
    const std::array<std::uint64_t, 2> counts{old_count - 1, new_count + 1};
    std::array<bool, 2> needed{};
    std::array<bool, 2> existing{};
    auto projected = base.incoming_overrides_.size();
    for (std::size_t i = 0; i < keys.size(); ++i) {
        needed[i] = counts[i] != root_degree(keys[i]);
        const auto it = lower(base.incoming_overrides_, keys[i]);
        existing[i] = it != base.incoming_overrides_.end() && it->first == keys[i];
        if (existing[i] && !needed[i]) --projected;
        if (!existing[i] && needed[i]) ++projected;
    }
    if (projected > endpoint_override_cap) return false;
    auto overrides = base.incoming_overrides_;
    // Erase inverse changes first so the private vector never temporarily
    // exceeds the configured entry cap, even for a full overlay.
    for (std::size_t i = 0; i < keys.size(); ++i)
        if (existing[i] && !needed[i]) overrides.erase(lower(overrides, keys[i]));
    for (std::size_t i = 0; i < keys.size(); ++i) {
        if (!needed[i]) continue;
        std::shared_ptr<const Posting> value;
        if (counts[i]) {
            auto entry = std::make_shared<Posting>();
            entry->total = counts[i];
            entry->entries.emplace_back(predicate, static_cast<Id>(counts[i]));
            value = std::move(entry);
        }
        const auto it = lower(overrides, keys[i]);
        if (it != overrides.end() && it->first == keys[i]) it->second = std::move(value);
        else overrides.insert(it, IncomingOverride{keys[i], std::move(value)});
    }
    if (overrides.size() != projected) throw std::logic_error("endpoint override cardinality mismatch");
    frozen_endpoints_ = base.frozen_endpoints_;
    incoming_overrides_ = std::move(overrides);
    return true;
}

#endif
const Graph::Posting* Graph::posting(const Postings& postings, Id key) const {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) {
        if (&postings == &outgoing_) {
            const auto entry = frozen_endpoints_->outgoing.find(key);
            return entry == frozen_endpoints_->outgoing.end() ? nullptr : &entry->second;
        }
        if (&postings != &incoming_) throw std::logic_error("unknown frozen posting direction");
        const auto found = std::lower_bound(incoming_overrides_.begin(), incoming_overrides_.end(), key,
            [](const IncomingOverride& record, Id id) { return record.first < id; });
        if (found != incoming_overrides_.end() && found->first == key) return found->second.get();
        const auto entry = frozen_endpoints_->incoming.find(key);
        return entry == frozen_endpoints_->incoming.end() ? nullptr : &entry->second;
    }
#endif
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
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot mutate frozen endpoint index");
#endif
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
