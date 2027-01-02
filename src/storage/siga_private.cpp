#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS == 1
#include "disk.hpp"
#include "memory_session.hpp"
#include "rdf/rdf_value.hpp"
#include "sparql/syntax.hpp"

#include <algorithm>
#include <array>
#include <istream>
#include <iterator>
#include <limits>
#include <memory>
#include <ostream>
#include <stdexcept>
#include <string_view>
#include <utility>

namespace triplebit::detail {


#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS == 1
std::uint64_t Graph::apply_changes_impl(std::istream& triples, Store::Edit edit, std::ostream* journal,
                                        const BlankEncoder& encode, SigaDelta* delta) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    if (frozen_endpoints_) throw std::logic_error("cannot mutate frozen endpoint index");
#endif
    const auto groups = read_triples(triples, edit, encode);
#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS == 1
    if (delta) {
        if (delta->witnessed || journal || encode || edit != delta->action)
            throw std::logic_error("SIGA exact DATA callback invariant");
        std::size_t index = 0;
        for (const auto& [p, rows] : groups) {
            for (const auto& [s, o] : rows) {
                if (index >= delta->expected_count ||
                    delta->expected[index++] != SigaDelta::Key{p, s, o})
                    throw std::logic_error("SIGA exact grouped DATA witness");
            }
        }
        if (index != delta->expected_count)
            throw std::logic_error("SIGA exact grouped DATA count");
        delta->witnessed = true;
    }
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
#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS == 1
        if (delta && !delta->overflow) {
            const auto n = edit == Store::Edit::Insert
                ? merged.size() - existing.size() : existing.size() - merged.size();
            if (n > delta->actual.size() - delta->actual_count) {
                // The original mutation remains authoritative. Abandon only
                // the index projection; no private posting has been written.
                delta->overflow = true;
                delta->actual_count = 0;
            } else {
                const auto start = delta->actual_count;
                for (const auto& [subject, object] : changes) {
                    const bool present = std::binary_search(existing.begin(), existing.end(), Pair{subject, object});
                    if (present == (edit == Store::Edit::Delete)) {
                        if (delta->actual_count == delta->actual.size())
                            throw std::logic_error("SIGA semantic delta bounds");
                        delta->actual[delta->actual_count++] = {predicate, subject, object};
                    }
                }
                if (delta->actual_count - start != n)
                    throw std::logic_error("SIGA exact semantic delta count");
            }
        }
#endif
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
#endif

#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS == 1
bool Graph::project_endpoint_postings(const Graph& base, const SigaDelta& delta,
                                      std::stop_token stop) {
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
    // The incoming-only existing frozen endpoint root has a different
    // ownership contract. Never compose those paths in this candidate.
    return false;
#else
    constexpr std::size_t fixed_delta_cap = 8, fixed_endpoint_cap = 2 * fixed_delta_cap;
    constexpr std::size_t fixed_old_fanout = 16, fixed_new_fanout = fixed_old_fanout + fixed_delta_cap;
    if (delta.overflow || !delta.actual_count || delta.actual_count > fixed_delta_cap)
        return false;
    const auto need = [](bool ok, const char* msg) { if (!ok) throw std::logic_error(msg); };
    const auto check = [&] { if (stop.stop_requested()) throw std::runtime_error("query cancelled"); };
    check();
    need(delta.witnessed && !on_disk() && !base.on_disk() &&
         !has_dataset_blanks() && !base.has_dataset_blanks() &&
         canonical_terms_ && base.canonical_terms_ &&
         outgoing_.empty() && incoming_.empty(), "SIGA private endpoint index invariant");
    struct FixedPosting {
        bool incoming = false;
        Id endpoint = 0;
        const Posting* old_owner = nullptr;
        std::array<Pair, fixed_new_fanout> entries{};
        std::size_t count = 0;
        std::uint64_t total = 0;
    };
    std::array<FixedPosting, fixed_endpoint_cap> rows{};
    static_assert(sizeof(rows) <= 8192, "SIGA bounded projection stack");
    std::size_t count = 0;
    // Complete the eligibility proof for every affected endpoint before
    // allocating or installing any alternate index member.
    for (std::size_t i = 0; i < delta.actual_count; ++i) {
        const auto& key = delta.actual[i];
        need(key[0] && key[1] && key[2] && (!i || delta.actual[i-1] < key),
             "SIGA unique ordered actual delta");
        for (bool incoming : {false, true}) {
            const auto endpoint = key[incoming ? 2 : 1];
            auto found = std::find_if(rows.begin(), rows.begin() + count, [&](const auto& row) {
                return row.incoming == incoming && row.endpoint == endpoint;
            });
            if (found != rows.begin() + count) continue;
            need(count < rows.size(), "SIGA fixed endpoint cap");
            auto& row = rows[count++];
            row.incoming = incoming; row.endpoint = endpoint;
            row.old_owner = base.posting(incoming ? base.incoming_ : base.outgoing_, endpoint);
            if (row.old_owner && row.old_owner->size() > fixed_old_fanout) return false;
        }
    }
    const auto order = [](const auto& row) { return std::pair{row.incoming, row.endpoint}; };
    std::sort(rows.begin(), rows.begin() + count, [&](const auto& a, const auto& b) {
        return order(a) < order(b);
    });
    const auto fixed_decode = [&](const Posting* source, FixedPosting& out) {
        need(!out.count&&!out.total,"SIGA fixed fresh destination");
        if(!source)return;
        need(source->size()>0&&source->size()<=fixed_new_fanout,"SIGA fixed fanout");
        Id prev=0;
        const auto emit=[&](std::uint64_t key,Id n){
            need(key>prev&&key<=std::numeric_limits<Id>::max()&&n&&out.count<out.entries.size()&&
                 n<=std::numeric_limits<std::uint64_t>::max()-out.total,"SIGA fixed ordered rank");
            prev=static_cast<Id>(key);out.entries[out.count++]={prev,n};out.total+=n;
        };
        if(source->bits.empty()){
            need(source->counts.empty()&&source->first_group==0,"SIGA fixed sparse shape");
            for(auto [p,n]:source->entries)emit(p,n);
        }else{
            need(source->entries.empty()&&source->counts.size()>=8&&
                 source->bits.size()<source->counts.size()*sizeof(Id),"SIGA fixed packed shape");
            constexpr auto max_group=std::uint64_t{std::numeric_limits<Id>::max()}/7;
            std::uint64_t group=source->first_group;std::size_t rank=0;
            const auto literal=[&](unsigned bits){
                need(bits&&group<=max_group,"SIGA fixed literal group");
                for(unsigned bit=0;bit<7;++bit)if(bits&(1u<<bit)){
                    need(rank<source->counts.size(),"SIGA fixed rank bound");
                    emit(group*7+bit,source->counts[rank++]);
                }
                ++group;
            };
            for(unsigned code:source->bits){
                if(code<0x80u)literal(code);
                else{
                    const auto run=code&0x3fu;
                    need(run&&group<=max_group&&run<=max_group+1-group,"SIGA fixed fill bound");
                    if(code&0x40u){
                        need(std::size_t(run)*7<=source->counts.size()-rank,"SIGA fixed one fill rank");
                        for(unsigned i=0;i<run;++i)literal(127);
                    }else group+=run;
                }
            }
            need(rank==source->counts.size(),"SIGA fixed consumed rank");
        }
        need(out.count==source->size()&&out.total==source->total,"SIGA fixed exact total");
    };
    const auto fixed_edit = [&](FixedPosting& out, Id predicate, bool insert) {
        const auto last=out.entries.begin()+out.count;
        const auto pos=std::lower_bound(out.entries.begin(),last,predicate,
            [](const Pair& item,Id key){return item.first<key;});
        if(insert){
            need(out.total<std::numeric_limits<std::uint64_t>::max(),"SIGA fixed total overflow");
            if(pos!=last&&pos->first==predicate){
                need(pos->second<std::numeric_limits<Id>::max(),"SIGA fixed degree overflow");
                ++pos->second;
            }else{
                need(out.count<out.entries.size(),"SIGA fixed entry cap");
                std::move_backward(pos,last,last+1);*pos={predicate,1};++out.count;
            }
            ++out.total;
        }else{
            need(pos!=last&&pos->first==predicate&&pos->second&&out.total,"SIGA fixed exact delete");
            if(--pos->second==0){std::move(pos+1,last,pos);--out.count;}
            --out.total;
        }
    };

    for (std::size_t i = 0; i < count; ++i) {
        check();auto& row = rows[i];
        fixed_decode(row.old_owner, row);
        for (std::size_t j = 0; j < delta.actual_count; ++j) {
            const auto& key = delta.actual[j];
            if (key[row.incoming ? 2 : 1] == row.endpoint)
                fixed_edit(row, key[0], delta.action == Store::Edit::Insert);
        }
    }
    // From this point an error or cancellation discards the entire private
    // generation; never retry the edit or silently rebuild a partial index.
    // Each Graph still owns a complete eager map. No shared posting root,
    // refcount topology, reader lookup, or cross-generation retention changes.
    const auto copy_direction = [&](bool incoming, const Postings& old, Postings& next) {
        std::size_t observed = 0;
        for (const auto& [id, posting] : old) {
            if ((observed++ & 255u) == 0) check();
            const auto key = std::pair{incoming, id};
            const auto pos = std::lower_bound(rows.begin(), rows.begin() + count, key,
                [&](const FixedPosting& row, const auto& k) { return order(row) < k; });
            if (pos != rows.begin() + count && order(*pos) == key) {
                need(pos->old_owner == &posting, "SIGA exact old posting identity");
                continue;
            }
            // Untouched sealed postings copy raw representation; no bucket
            // rows, WAH decode or encoder calls for them.
            need(next.emplace(id, posting).second, "SIGA duplicate untouched posting");
        }
        for (std::size_t i = 0; i < count; ++i) {
            const auto& row = rows[i];if (row.incoming != incoming) continue;
            check();
            if (!row.count) { need(!row.total, "SIGA exact endpoint removal"); continue; }
            Posting fresh;fresh.total = row.total;
            fresh.entries.assign(row.entries.begin(), row.entries.begin() + row.count);
            fresh.seal();
            FixedPosting verified;
            fixed_decode(&fresh, verified);
            need(verified.count == row.count && verified.total == row.total &&
                 std::equal(verified.entries.begin(), verified.entries.begin() + verified.count,
                            row.entries.begin()), "SIGA exact sealed posting projection");
            need(next.emplace(row.endpoint, std::move(fresh)).second, "SIGA duplicate projected posting");
        }
    };
    copy_direction(false, base.outgoing_, outgoing_);
    copy_direction(true, base.incoming_, incoming_);
    check();
    return true;
#endif
}
#endif


}  // namespace triplebit::detail

#if !defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) && !defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION)
namespace triplebit::experimental {

#if defined(__GNUC__) || defined(__clang__)
__attribute__((noinline))
#elif defined(_MSC_VER)
__declspec(noinline)
#endif
std::optional<MemorySession::Staged> MemorySession::try_siga_stage(
    const Store& current, const std::vector<detail::UpdateOperation>& operations,
    const std::stop_token& stop) {
    constexpr std::size_t workspace = 4 * 1024 * 1024;
    const auto& base = *current.graph_;
    const auto check = [&] {
        if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    };
    detail::Graph::SigaDelta siga_delta;
    const bool siga_admitted = [&] {
        if (!base.canonical_terms_ || operations.size() != 1) return false;
        const auto& op = operations.front();
        if (op.scope != detail::UpdateOperation::Scope::Graph || op.silent) return false;
        const auto& block = op.writes.begin()->second;
        if (block.insert.empty() == block.remove.empty()) return false;
        const auto& patterns = block.insert.empty() ? block.remove : block.insert;
        if (patterns.size() > siga_delta.expected.size()) return false;
        siga_delta.action = block.insert.empty() ? Store::Edit::Delete : Store::Edit::Insert;
        const auto exact_id = [&](const Query::Term& term) -> Id {
            const std::string_view text = term.text;
            if (term.variable || text.size() < 3 || text.size() > 256 ||
                text.front() != '<' || text.back() != '>') return 0;
            const auto body = text.substr(1, text.size() - 2);
            if (std::any_of(body.begin(), body.end(), [](unsigned char ch) {
                return ch <= 32 || ch >= 127 || ch == '<' || ch == '>' || ch == 0x22 ||
                    ch == '{' || ch == '}' || ch == '|' || ch == '^' || ch == 0x60 || ch == 0x5c;
            }) || detail::rdf_value(text).kind != detail::RdfKind::Iri) return 0;
            const auto id = base.lookup(text);
            return id && id < base.dictionary_view().size() && base.term(id) == text ? id : 0;
        };
        for (const auto& pat : patterns) {
            check();
            const auto p = exact_id(pat.predicate), s = exact_id(pat.subject), o = exact_id(pat.object);
            if (!p || !s || !o) return false;
            siga_delta.expected[siga_delta.expected_count++] = {p, s, o};
        }
        auto last = siga_delta.expected.begin() + siga_delta.expected_count;
        std::sort(siga_delta.expected.begin(), last);
        siga_delta.expected_count = static_cast<std::size_t>(
            std::unique(siga_delta.expected.begin(), last) - siga_delta.expected.begin());
        return siga_delta.expected_count != 0;
    }();
    if (!siga_admitted) return std::nullopt;

    // A single unique requested key cannot have a projected changed
    // endpoint if either old fanout exceeds the original cap. The no-op
    // alternative returns the same Store in the authoritative generic path.
    if (siga_delta.expected_count == 1) {
        const auto& key = siga_delta.expected.front();
        const auto* s = base.posting(base.outgoing_, key[1]);
        const auto* o = base.posting(base.incoming_, key[2]);
        if ((s && s->size() > 16) || (o && o->size() > 16))
            return std::nullopt;
    }

    // Only when more than eight unique keys are requested: prove at
    // least nine semantic changes before cloning. Exact SO full-pair probes
    // on at most four candidate blocks per key and 16 keys; unknown keeps the old
    // authoritative admitted path. The immutable original is never changed.
    if (siga_delta.expected_count > siga_delta.actual.size()) {
        const auto contains = [&](const detail::Graph::SigaDelta::Key& key)
                -> std::optional<bool> {
            const auto it = base.buckets_.find(key[0]);
            if (it == base.buckets_.end()) return false;
            const auto& dir = it->second.so;
            const auto bounds = dir.chunk_range(key[1]);
            if (bounds.first > bounds.second || bounds.second > dir.blocks.size() ||
                bounds.second - bounds.first > 4)
                return std::nullopt;
            const Pair target{key[1], key[2]};
            for (std::size_t i = bounds.first; i < bounds.second; ++i) {
                check();
                const auto& block = dir.blocks[i];
                if (!block.size || block.size > detail::Graph::block_rows ||
                    block.object_first)
                    return std::nullopt;
                std::size_t lo = 0, hi = block.size;
                while (lo < hi) {
                    const auto mid = lo + (hi - lo) / 2;
                    if (block.at(mid) < target) lo = mid + 1;
                    else hi = mid;
                }
                if (lo < block.size && block.at(lo) == target) return true;
            }
            return false;
        };
        std::size_t proven = 0;
        const auto probe_count = std::min(siga_delta.expected_count, 2 * siga_delta.actual.size());
        for (std::size_t i = 0; i < probe_count; ++i) {
            check();
            const auto present = contains(siga_delta.expected[i]);
            if (!present) break;  // Uncertain: keep the original witnessed route.
            if (*present == (siga_delta.action == Store::Edit::Delete) &&
                ++proven > siga_delta.actual.size())
                return std::nullopt;
        }
    }
    auto next = std::make_shared<detail::Graph>();
    next->visible_blanks_ = base.visible_blanks_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    // The owner is immutable and lives as long as any Store/reader pin
    // or private next stage retains it. Stage never changes a shared term.
    if (base.frozen_dictionary_) {
        next->frozen_dictionary_ = base.frozen_dictionary_;
        next->dictionary_.clear();
    } else {
#endif
        next->dictionary_ = base.dictionary_;
        next->ids_ = base.ids_;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    }
#endif
    next->buckets_ = base.buckets_;
    next->triple_count_ = base.triple_count_;
    next->canonical_terms_ = base.canonical_terms_;
    next->disk_ = base.disk_;
    next->memory_budget_ = base.memory_budget_;
    next->wal_terms_ = base.wal_terms_;
    next->disk_changes_ = base.disk_changes_;
    next->disk_insertions_ = base.disk_insertions_;
    next->overlay_estimates_ = base.overlay_estimates_;
    const auto result = detail::apply_updates(operations, false,
        [&](const std::string&, const Query&, const auto&) {
            throw std::logic_error("unexpected memory update WHERE");
        },
        [&](const std::string& graph_name, std::istream& triples, Store::Edit action) {
            check();
            if (!graph_name.empty() || siga_delta.witnessed || action != siga_delta.action)
                throw std::logic_error("SIGA exact private stage callback");
            const auto changed = next->apply_changes_impl(triples, action, nullptr, {}, &siga_delta);
            if (next->dictionary_view().size() != base.dictionary_view().size())
                throw std::logic_error("SIGA known dictionary size invariant");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
            if (base.frozen_dictionary_ && (next->frozen_dictionary_ != base.frozen_dictionary_ ||
                !next->dictionary_.empty() || !next->ids_.empty()))
                throw std::logic_error("SIGA frozen dictionary ownership invariant");
#endif
            return changed;
        }, detail::UpdateTargets::SingleGraph, workspace);
    check();
    const auto adding = siga_delta.action == Store::Edit::Insert;
    const auto actual = adding ? result.inserted : result.deleted;
    const auto opposite = adding ? result.deleted : result.inserted;
    if (!siga_delta.witnessed || opposite || actual > siga_delta.expected_count ||
        (siga_delta.overflow ? actual <= siga_delta.actual.size() : actual != siga_delta.actual_count) ||
        (adding ? (next->triple_count_ < base.triple_count_ || next->triple_count_ - base.triple_count_ != actual)
                : (base.triple_count_ < next->triple_count_ || base.triple_count_ - next->triple_count_ != actual)))
        throw std::logic_error("SIGA exact authoritative stage result");
    if (!result.inserted && !result.deleted) return Staged{current, result};
    next->statistics_.clear();
    // Keep the existing hash capacity hint without copying posting nodes or
    // their encoded payload. The full rebuild below remains authoritative.
    const auto prepare = [](auto& scratch, const auto& previous) {
        scratch.max_load_factor(previous.max_load_factor());
        if (previous.bucket_count() > 1) scratch.rehash(previous.bucket_count());
    };
    prepare(next->outgoing_, base.outgoing_);
    prepare(next->incoming_, base.incoming_);
    if (!next->project_endpoint_postings(base, siga_delta, stop))
        next->rebuild_postings();
    check();
#ifdef TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY
    // Experimental fixed threshold (includes reserved ID 0), not an
    // asserted optimum. W0's 16,386-slot dictionary crosses it on the
    // final successful seed. Small volatile graphs remain inline.
    constexpr std::size_t frozen_minimum_slots = 16384;
    if (!next->frozen_dictionary_ && next->dictionary_view().size() >= frozen_minimum_slots)
        next->freeze_inline_dictionary();
    check();
#endif
    return Staged{Store(std::move(next)), result};
}

}  // namespace triplebit::experimental
#endif
#endif
