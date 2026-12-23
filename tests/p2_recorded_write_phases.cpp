// Private phase probe for real coordinated recorded DATA writes at fixed WAL depth.
#include <triplebit.hpp>
#include "storage/managed_write_probe.hpp"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <functional>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <unistd.h>

namespace {
using namespace triplebit;
using Phase = detail::ManagedWritePhase;
using Clock = std::chrono::steady_clock;
namespace fs = std::filesystem;
constexpr std::size_t workspace = 64 * 1024 * 1024;
constexpr std::array<const char*, 9> names{"total", "pre_open", "open_replay", "apply",
    "stage_wal_sync", "stage_receipt_head", "lock_wait", "validate", "publish_sync"};
using Values = std::array<double,names.size()>;

void check(bool ok, const char* what) { if (!ok) throw std::runtime_error(what); }
struct Temp {
    fs::path root;
    Temp() {
        auto pattern = (fs::temp_directory_path()/"tb-recorded-phases-XXXXXX").string();
        auto* result = ::mkdtemp(pattern.data());
        if (!result) throw std::runtime_error("cannot create fixture");
        root = result;
    }
    ~Temp() { std::error_code ec; fs::remove_all(root, ec); }
};
struct Trace {
    std::array<Clock::time_point, static_cast<std::size_t>(Phase::Count)> t{};
    std::size_t seen = 0, depth = 0;
    bool duplicate = false;
    void record(Phase phase, std::size_t segments) noexcept {
        auto i = static_cast<std::size_t>(phase);
        auto bit = std::size_t{1} << i;
        duplicate |= (seen & bit) != 0;
        seen |= bit; t[i] = Clock::now();
        if (phase == Phase::OpenGraph) depth = segments;
    }
    Values get(Clock::time_point start, Clock::time_point end) {
        const Phase sequence[]{Phase::OpenGraph,Phase::OpenedGraph,Phase::StageWal,Phase::StagedWal,
            Phase::AcquireLock,Phase::AcquiredLock,Phase::Validated,Phase::Published};
        std::size_t expected = 0;
        auto prev = start;
        for (auto phase : sequence) {
            auto i=static_cast<std::size_t>(phase);
            expected |= std::size_t{1} << i;
            check(t[i]>=prev && t[i]<=end,"phase order or time changed");
            prev=t[i];
        }
        check(!duplicate && expected==seen,"unexpected or missing phase");
        auto stamp=[&](Phase phase){return t[static_cast<std::size_t>(phase)];};
        auto ms=[](auto a,auto b){return std::chrono::duration<double,std::milli>(b-a).count();};
        return {ms(start,end),ms(start,stamp(Phase::OpenGraph)),
            ms(stamp(Phase::OpenGraph),stamp(Phase::OpenedGraph)),
            ms(stamp(Phase::OpenedGraph),stamp(Phase::StageWal)),
            ms(stamp(Phase::StageWal),stamp(Phase::StagedWal)),
            ms(stamp(Phase::StagedWal),stamp(Phase::AcquireLock)),
            ms(stamp(Phase::AcquireLock),stamp(Phase::AcquiredLock)),
            ms(stamp(Phase::AcquiredLock),stamp(Phase::Validated)),
            ms(stamp(Phase::Validated),stamp(Phase::Published))};
    }
};
thread_local Trace* trace = nullptr;
struct Probe {
    Probe(Trace& value) {
        check(!trace && !detail::managed_write_probe,"probe overlap");
        trace=&value; detail::managed_write_probe=[](Phase phase,std::size_t segments) noexcept {trace->record(phase,segments);};
    }
    ~Probe(){detail::managed_write_probe=nullptr; trace=nullptr;}
};
using Rows = std::set<std::array<std::string,3>>;
std::string collision_predicate, collision_object;
void choose_collision() {
    collision_predicate="<urn:writer:collision:p>";
    const auto slot=std::hash<std::string_view>{}(collision_predicate)%32;
    for(unsigned i=0;i<4096;++i) {
        auto term="<urn:writer:collision:o:"+std::to_string(i)+">";
        if(std::hash<std::string_view>{}(term)%32==slot) {
            collision_object=std::move(term);
            return;
        }
    }
    throw std::runtime_error("could not construct colliding hot RDF terms");
}
std::array<std::string,3> toggle(int i,std::string_view epoch) {
    if(collision_object.empty())
        return {"<urn:toggle:"+std::to_string(i)+">","<urn:p>","<urn:"+std::string(epoch)+">"};
    const auto set=std::hash<std::string_view>{}(collision_predicate)%16;
    // Keep the two repeatedly looked-up keys in the colliding set; the
    // changed subject must not be a third key evicting either one.
    for(unsigned salt=0;salt<4096;++salt) {
        auto subject="<urn:toggle:"+std::string(epoch)+":"+std::to_string(i)+":"+std::to_string(salt)+">";
        if(std::hash<std::string_view>{}(subject)%16!=set)
            return {std::move(subject),collision_predicate,collision_object};
    }
    throw std::runtime_error("could not select a noncolliding changed subject");
}
Rows expected(std::size_t points,std::string epoch) {
    Rows rows;
    for (std::size_t i=0;i<points;++i)
        rows.insert({"<urn:point:"+std::to_string(i)+">","<urn:p>","<urn:value:"+std::to_string(i)+">"});
    for (int i=0;i<8;++i) rows.insert(toggle(i,epoch));
    return rows;
}
std::string triples(const Rows& rows) {
    std::string out;
    for(const auto& row:rows) out += row[0]+" "+row[1]+" "+row[2]+" .\n";
    return out;
}
std::string edit(std::string_view from,std::string_view to) {
    Rows removed,inserted;
    for(int i=0;i<8;++i) {
        removed.insert(toggle(i,from));
        inserted.insert(toggle(i,to));
    }
    return "DELETE DATA { GRAPH <urn:hot> { "+triples(removed)+" } }; INSERT DATA { GRAPH <urn:hot> { "+triples(inserted)+" } }";
}
void verify(const fs::path& path,const Rows& wanted) {
    auto dataset=DatasetStore::open(path);
    std::istringstream text("SELECT ?s ?p ?o { GRAPH <urn:hot> { ?s ?p ?o } }");
    Rows observed;
    dataset.select(parse_query(text),[&](const Store::Row& row){check(row.size()==3,"unexpected result width");check(observed.insert({std::string(row[0]),std::string(row[1]),std::string(row[2])}).second,"duplicate RDF");});
    check(observed==wanted,"reopened exact RDF mismatch");
}
void run(std::size_t points,std::size_t samples,const std::vector<std::size_t>& depths, std::size_t prior_receipts,
         const fs::path& fixture) {
    Temp tmp;
    const auto seed=fixture.empty()?tmp.root/"seed":fixture;
    auto initial=expected(points,"a");
    const std::string request_id(32,'a'), digest(64,'b');
    std::string first_version;
    std::size_t grown=0;
    if(!fixture.empty() && fs::exists(seed)) {
        check(depths.size()==1 && DatasetStore::health(seed).wal_segments==depths.front(),
              "existing shared seed has the wrong depth");
        check(DatasetStore::write_receipt_usage(seed).used==prior_receipts,"shared seed receipt count");
        if(prior_receipts) {
            auto prior=DatasetStore::recorded_write(seed,std::string(32,'0'));
            check(prior && prior->digest==digest,"shared seed prior receipt");
            first_version=prior->committed_version;
        }
        grown=depths.front();
    } else {
        std::istringstream data(triples(initial));
        Dataset dataset(Store{});
        dataset.add_graph("<urn:hot>",Store::build(data));
        DatasetStore::create(seed,dataset);
        for (std::size_t i=0;i<prior_receipts;++i) {
            std::ostringstream id;
            id << std::hex << std::setw(32) << std::setfill('0') << i;
            auto tx=DatasetStore::begin(seed);
            auto receipt=tx.commit_recorded(id.str(),digest);
            check(receipt.changes.inserted==0 && receipt.changes.deleted==0,"seed receipt changed graph");
            if(i==0) first_version=receipt.committed_version;
        }
    }
    for(auto depth:depths) {
        while(grown<depth) {
            const auto from=grown%2?"b":"a",to=grown%2?"a":"b";
            Store::UpdateResult result;
            if(fixture.empty()) {
                std::istringstream input(edit(from,to));
                auto tx=DatasetStore::begin(seed);
                tx.apply_sparql(input);
                result=tx.commit();
            } else {
                // Build the shared seed once using durable bounded graph edits.
                // This is setup, outside all measured logical writes.
                Rows removed,inserted;
                for(int i=0;i<8;++i) {removed.insert(toggle(i,from));inserted.insert(toggle(i,to));}
                std::istringstream deletions(triples(removed)), insertions(triples(inserted));
                auto tx=DatasetStore::begin_graph_edits(seed,workspace);
                tx.apply("<urn:hot>",deletions,Store::Edit::Delete);
                tx.apply("<urn:hot>",insertions,Store::Edit::Insert);
                result=tx.commit();
            }
            check(result.inserted==8 && result.deleted==8,"seed write change count");
            ++grown;
        }
        check(depth%2==0,"odd depth changes seed RDF");
        verify(seed,initial);
        std::vector<Values> measurements;
        for(std::size_t i=0;i<samples;++i) {
            const auto target=tmp.root/"sample";
            fs::copy(seed,target,fs::copy_options::recursive);
            std::istringstream input(edit("a","done"));
            Trace sample;
            auto started=Clock::now();
            DatasetStore::RecordedWrite receipt;
            {
                Probe guard(sample);
                receipt=DatasetStore::update_recorded(target,input,request_id,digest,std::chrono::milliseconds(15000),workspace);
            }
            auto ended=Clock::now();
            check(sample.depth==depth,"incorrect measured starting WAL depth");
            check(receipt.changes.inserted==8 && receipt.changes.deleted==8,"receipt counts");
            check(receipt.previous_version!=receipt.committed_version,"receipt version");
            measurements.push_back(sample.get(started,ended));
            auto reopened=DatasetStore::recorded_write(target,request_id);
            check(reopened && reopened->digest==digest && reopened->previous_version==receipt.previous_version &&
                  reopened->committed_version==receipt.committed_version &&
                  reopened->changes.inserted==8 && reopened->changes.deleted==8,"reopened exact receipt");
            if (prior_receipts) {
                auto prior=DatasetStore::recorded_write(target,std::string(32,'0'));
                check(prior && prior->digest==digest && prior->committed_version==first_version,
                      "prior receipt changed");
            }
            verify(target,expected(points,"done"));
            fs::remove_all(target);
        }
        verify(seed,initial);
        std::cout<<"{\"depth\":"<<depth<<",\"samples\":"<<samples<<",\"points\":"<<points<<",\"prior_receipts\":"<<prior_receipts;
        if(!collision_object.empty())
            std::cout<<",\"collision_predicate\":\""<<collision_predicate<<"\",\"collision_object\":\""<<collision_object<<"\"";
        std::cout<<",\"phases\":{";
        for(std::size_t k=0;k<names.size();++k) {
            std::vector<double> sorted;for(const auto& v:measurements)sorted.push_back(v[k]);
            std::sort(sorted.begin(),sorted.end());
            if(k)std::cout<<',';
            std::cout<<'\"'<<names[k]<<"\":{\"p50_ms\":"<<std::fixed<<std::setprecision(4)<<sorted[(samples-1)/2]
                <<",\"p95_ms\":"<<sorted[(samples*95+99)/100-1]<<"}";
        }
        std::cout<<"}}\n"<<std::flush;
    }
}
} // namespace
int main(int argc,char** argv) {
    try {
        bool smoke=false,paged=false,collision=false;
        std::size_t samples=100;
        std::vector<std::size_t> selected;
        fs::path fixture;
        for(int i=1;i<argc;++i) {
            const std::string_view arg(argv[i]);
            if(arg=="--smoke" && !smoke) smoke=true;
            else if(arg=="--paged" && !paged) paged=true;
            else if(arg=="--collision" && !collision) collision=true;
            else if(arg=="--samples=48") samples=48;
            else if(arg.starts_with("--fixture=") && fixture.empty()) fixture=std::string(arg.substr(10));
            else if(arg=="--depth=0" || arg=="--depth=8" || arg=="--depth=32" || arg=="--depth=64" || arg=="--depth=256") {
                if(!selected.empty()) throw std::invalid_argument("one --depth allowed");
                selected.push_back(static_cast<std::size_t>(std::stoul(std::string(arg.substr(8)))));
            }
            else throw std::invalid_argument("use --smoke, --paged, --collision, --samples=48, --fixture=PATH and/or --depth=0|8|32|64|256");
        }
        if(smoke && !selected.empty()) throw std::invalid_argument("smoke uses its own depths");
        if(!fixture.empty() && (smoke || selected.size()!=1)) throw std::invalid_argument("shared fixture requires one explicit depth");
        if(selected.empty()) selected=smoke?std::vector<std::size_t>{0,2}:std::vector<std::size_t>{0,8,32,64};
        if(collision) choose_collision();
        run(smoke?64:16384,smoke?3:samples,selected,
            paged?32:0,fixture);
    } catch(const std::exception& error) {std::cerr<<error.what()<<'\n';return 1;}
}
