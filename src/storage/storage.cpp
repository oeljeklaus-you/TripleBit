#include "disk.hpp"
#include "recovery_test.hpp"
#include "rdf/rdf_value.hpp"
#include "sparql/syntax.hpp"
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
#include "dsdm_focused_diagnostic.hpp"
#endif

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

#if defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1
// Existing SO merge stays authoritative. The old OS order is an invariant of
// eager graph construction, verified eager snapshot loading, and each private
// bucket publication. Merge only the exact effective changed pairs in OS order.
std::optional<Graph::Bucket> Graph::stage_dual_direction_bucket(const Bucket& before,
        std::vector<Pair>& existing, const std::vector<Pair>& merged,
        const std::vector<Pair>& changes, Store::Edit edit) {
    if (existing.size() != before.size || changes.empty() || changes.size() > 4 ||
        before.size < 4096 || before.size > 65536 || merged.empty() ||
        existing.size() == merged.size()) return std::nullopt;
    // Conservative zero-storage selection only. Exact eager sorted block
    // headers bound the number of distinct endpoint IDs in each direction.
    // A span at most floor(N/16) is a sufficient compactness hint, not a
    // correctness substitute. Reject scattered IDs and leave legacy intact.
    const auto compact = [limit = before.size / 16](const Direction& direction) {
        if (direction.blocks.empty()) return false;
        const auto lo = std::uint64_t{direction.blocks.front().min_key};
        const auto hi = std::uint64_t{direction.blocks.back().max_key};
        return lo > 0 && hi >= lo && hi - lo < limit;
    };
    if (!compact(before.so) || !compact(before.os)) return std::nullopt;
    const bool insertion = edit == Store::Edit::Insert;
    if ((insertion && merged.size() < existing.size()) ||
        (!insertion && merged.size() > existing.size())) return std::nullopt;
    const auto delta_count = insertion ? merged.size() - existing.size()
                                       : existing.size() - merged.size();
    std::vector<Pair> delta;
    delta.reserve(changes.size());
    for (const auto& pair : changes) {
        const bool present = std::binary_search(existing.begin(), existing.end(), pair);
        if (present != insertion) delta.emplace_back(pair.second, pair.first);
    }
    if (delta.empty() || delta.size() != delta_count) return std::nullopt;
    std::sort(delta.begin(), delta.end());
    if (std::adjacent_find(delta.begin(), delta.end()) != delta.end()) return std::nullopt;

    // The authoritative fallback needs only merged (not existing) from here.
    // Release its old SO scratch before allocating the streamed OS result.
    std::vector<Pair>{}.swap(existing);
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
    if (auto* witness = dsdm_focused::active) {
        ++witness->scratch_released;
        if (witness->fault == dsdm_focused::Fault::AfterScratchRelease) {
            ++witness->injected_faults;
            throw std::bad_alloc{};
        }
    }
#endif
    std::vector<Pair> objects;
    objects.reserve(merged.size());
    std::size_t position = 0, rows_seen = 0;
    Pair previous{};
    bool have_previous = false;
    const auto& blocks = before.os.blocks;
    if (blocks.size() != (before.size + block_rows - 1) / block_rows) return std::nullopt;
    for (const auto& block : blocks) {
        const auto expected = std::min<std::uint64_t>(block_rows, before.size - rows_seen);
        if (!expected || block.size != expected || !block.object_first ||
            block.restarts.size() != (expected + Block::restart_interval - 1) / Block::restart_interval)
            return std::nullopt;
        std::size_t offset = 0;
        for (std::size_t row = 0; row < block.size; ++row) {
            if (row % Block::restart_interval == 0 &&
                block.restarts[row / Block::restart_interval] != offset) return std::nullopt;
            Pair pair;
            try { pair = block.decode(offset); }
            catch (const std::runtime_error&) { return std::nullopt; }
            if ((have_previous && !(previous < pair)) ||
                (row == 0 && pair.first != block.min_key) ||
                (row + 1 == block.size && pair.first != block.max_key)) return std::nullopt;
            previous = pair;
            have_previous = true;
            ++rows_seen;
            if (insertion) {
                while (position < delta.size() && delta[position] < pair)
                    objects.push_back(delta[position++]);
                if (position < delta.size() && delta[position] == pair) return std::nullopt;
            } else {
                if (position < delta.size() && delta[position] < pair) return std::nullopt;
                if (position < delta.size() && delta[position] == pair) {
                    ++position;
                    continue;
                }
            }
            objects.push_back(pair);
        }
        if (offset != block.bytes.size()) return std::nullopt;
    }
    if (insertion) {
        while (position < delta.size()) objects.push_back(delta[position++]);
    }
    if (rows_seen != before.size || position != delta.size() || objects.size() != merged.size())
        return std::nullopt;

    // Graph::encode remains the sole format implementation. Both complete
    // orientations are made privately before the caller installs the bucket.
    auto so = encode(merged, false);
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
    if (auto* witness = dsdm_focused::active) {
        ++witness->so_encoded;
        if (witness->fault == dsdm_focused::Fault::AfterSOEncode) {
            ++witness->injected_faults;
            throw std::bad_alloc{};
        }
    }
#endif
    auto os = encode(objects, true);
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
    if (auto* witness = dsdm_focused::active) ++witness->both_encoded;
#endif
    return Bucket{std::move(so), std::move(os), merged.size()};
}

std::uint64_t Graph::apply_changes(std::istream& triples, Store::Edit edit, std::ostream* journal, const BlankEncoder& encode) {
    return apply_changes_impl(triples, edit, journal, encode, false);
}

std::uint64_t Graph::apply_stage_changes(std::istream& triples, Store::Edit edit) {
    return apply_changes_impl(triples, edit, nullptr, {}, true);
}

std::uint64_t Graph::apply_changes_impl(std::istream& triples, Store::Edit edit, std::ostream* journal,
                                         const BlankEncoder& encode, bool private_stage) {
#else
std::uint64_t Graph::apply_changes(std::istream& triples, Store::Edit edit, std::ostream* journal, const BlankEncoder& encode) {
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot mutate frozen endpoint index");
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1
    const bool dual_stage = private_stage && journal == nullptr && !encode &&
                            canonical_terms_ && !on_disk() && !has_dataset_blanks();
    const auto old_slots = dual_stage ? dictionary_view().size() : 0;
#endif
    const auto groups = read_triples(triples, edit, encode);
#if defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1
    // Novel terms, multiple predicate groups and large batches stay on the
    // original path. Parsing and term interning above are never duplicated.
    const bool dual_existing = dual_stage && dictionary_view().size() == old_slots &&
                               groups.size() == 1;
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
    if (auto* witness = dsdm_focused::active) {
        ++witness->callbacks;
        witness->private_callbacks += private_stage;
        witness->journal_callbacks += journal != nullptr;
        witness->gate_callbacks += dual_stage;
        witness->empty_groups += groups.empty();
        witness->novel_callbacks += dual_stage && dictionary_view().size() != old_slots;
        witness->multiple_callbacks += dual_stage && groups.size() > 1;
        witness->existing_callbacks += dual_existing;
    }
#endif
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
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1 && defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1
        if (merged.size() == existing.size()) {
            if (auto* witness = dsdm_focused::active) ++witness->noop_groups;
            continue;
        }
#else
        if (merged.size() == existing.size()) continue;
#endif
        if (journal) {
            for (const auto& [subject, object] : changes) {
                const bool present = std::binary_search(existing.begin(), existing.end(), Pair{subject, object});
                if (present == (edit == Store::Edit::Delete)) {
                    *journal << term(subject) << ' ' << term(predicate) << ' ' << term(object) << " .\n";
                }
            }
        }
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1 && defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1
        // Compare only actual bytes/headers/restarts/learned index fields; no
        // native query or timing is used to synthesize these route witnesses.
        const auto equal_direction = [](const Direction& a, const Direction& b) {
            if (a.blocks.size() != b.blocks.size() || a.index.size() != b.index.size()) return false;
            for (std::size_t i = 0; i < a.blocks.size(); ++i) {
                const auto& x = a.blocks[i];
                const auto& y = b.blocks[i];
                if (x.min_key != y.min_key || x.max_key != y.max_key || x.size != y.size ||
                    x.object_first != y.object_first || x.bytes != y.bytes || x.restarts != y.restarts)
                    return false;
            }
            const auto same_double = [](double x, double y) {
                return std::bit_cast<std::uint64_t>(x) == std::bit_cast<std::uint64_t>(y);
            };
            for (std::size_t i = 0; i < a.index.size(); ++i) {
                const auto& x = a.index[i];
                const auto& y = b.index[i];
                if (x.count != y.count) return false;
                for (std::size_t j = 0; j < x.segments.size(); ++j) {
                    const auto& u = x.segments[j];
                    const auto& v = y.segments[j];
                    if (u.last_key != v.last_key || u.first != v.first || u.end != v.end ||
                        !same_double(u.origin, v.origin) || !same_double(u.slope, v.slope) ||
                        !same_double(u.intercept, v.intercept) || !same_double(u.min_error, v.min_error) ||
                        !same_double(u.max_error, v.max_error)) return false;
                }
            }
            return true;
        };
        const auto equal_bucket = [&](const Bucket& a, const Bucket& b) {
            return a.size == b.size && equal_direction(a.so, b.so) && equal_direction(a.os, b.os);
        };
        std::optional<Bucket> diagnostic_expected;
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1
        if (dual_existing && current != buckets_.end()) {
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
            auto* witness = dsdm_focused::active;
            const Bucket* candidate_before = &current->second;
            std::optional<Bucket> damaged;
            if (witness) {
                ++witness->attempts;
                auto old_rows = existing;
                if (!equal_bucket(*candidate_before, make_bucket(old_rows, {})))
                    throw std::logic_error("DSDM actual old bucket bytes/index mismatch");
                ++witness->old_exact;
                auto expected_rows = merged;
                diagnostic_expected = make_bucket(expected_rows, {});
                // Corrupt only a private diagnostic copy. The SO-authoritative
                // old bucket and the original fallback remain untouched.
                if (witness->damage != dsdm_focused::Damage::None) {
                    damaged = *candidate_before;
                    auto& block = damaged->os.blocks.at(0);
                    switch (witness->damage) {
                        case dsdm_focused::Damage::Minimum: ++block.min_key; break;
                        case dsdm_focused::Damage::Maximum: ++block.max_key; break;
                        case dsdm_focused::Damage::Restart: block.restarts.at(0) = 1; break;
                        case dsdm_focused::Damage::Role: block.object_first = false; break;
                        case dsdm_focused::Damage::RowCount: ++block.size; break;
                        case dsdm_focused::Damage::TrailingByte: block.bytes.push_back(0); break;
                        case dsdm_focused::Damage::None: break;
                    }
                    candidate_before = &*damaged;
                    ++witness->damaged_copies;
                }
            }
            if (auto replacement = stage_dual_direction_bucket(*candidate_before, existing, merged, changes, edit)) {
                if (witness) {
                    if (!diagnostic_expected || !equal_bucket(*replacement, *diagnostic_expected))
                        throw std::logic_error("DSDM actual new bucket bytes/index mismatch");
                    ++witness->new_exact;
                    ++witness->admitted;
                }
#else
            if (auto replacement = stage_dual_direction_bucket(current->second, existing, merged, changes, edit)) {
#endif
                buckets_.insert_or_assign(predicate, std::move(*replacement));
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
                if (witness && witness->cancel_after_install) {
                    ++witness->stop_requests;
                    witness->cancel_after_install->request_stop();
                }
#endif
                continue;
            }
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1
            if (witness) ++witness->declined;
#endif
        }
#endif
        if (merged.empty()) buckets_.erase(current);
        else buckets_.insert_or_assign(predicate, make_bucket(merged, {}));
#if defined(TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC) && TRIPLEBIT_DSDM_FOCUSED_DIAGNOSTIC == 1 && defined(TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE) && TRIPLEBIT_PRIVATE_MEMORY_DUAL_DIRECTION_STAGE_MERGE == 1
        if (diagnostic_expected) {
            const auto installed = buckets_.find(predicate);
            if (diagnostic_expected->size == 0 ? installed != buckets_.end() :
                installed == buckets_.end() || !equal_bucket(installed->second, *diagnostic_expected))
                throw std::logic_error("DSDM actual fallback bucket bytes/index mismatch");
            ++dsdm_focused::active->fallback_exact;
        }
#endif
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
