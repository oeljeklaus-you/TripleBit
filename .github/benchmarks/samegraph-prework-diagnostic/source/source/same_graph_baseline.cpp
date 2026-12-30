// Private one-owner volatile same-graph baseline. No durable/API/product changes.
// Qualification only by default; times are raw API observations, not proof of
// performance on shared CI runners. Every offered operation is attempted once.
#include "storage/memory_generation.hpp"

#include <cerrno>
#include <unistd.h>
#include <algorithm>
#include <array>
#include <cstdint>
#include <atomic>
#include <barrier>
#include <chrono>
#include <exception>
#include <iostream>
#include <latch>
#include <new>
#include <optional>
#include <set>
#include <string>
#include <thread>
#include <tuple>
#include <vector>

namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    template<class Hook>
    static auto update(MemoryGenerationOwner& owner, std::string_view body,
                       MemoryGenerationOwner::Version expected, std::stop_token stop, Hook hook) {
        return owner.update_impl(body, expected, stop, std::move(hook));
    }
};
}

namespace {
using Owner = triplebit::experimental::MemoryGenerationOwner;
using Access = triplebit::experimental::MemoryGenerationTestAccess;
using Triple = std::tuple<std::string,std::string,std::string>;
using Rows = std::set<Triple>;
using Clock = std::chrono::steady_clock;
constexpr size_t scopes=8, per_scope=64, offers=scopes*per_scope;
constexpr size_t seed_chunk=64;
constexpr size_t max_body=8192;
constexpr auto query="SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
static_assert(offers==512);
void need(bool x,const char* message) { if(!x) throw std::runtime_error(message); }
std::string iri(std::string_view role,size_t a,size_t b=0) {
    return "<urn:sg:"+std::string(role)+":"+std::to_string(a)+":"+std::to_string(b)+">";
}
std::string line(const Triple& t) {
    const auto& [s,p,o]=t;
    return s+" "+p+" "+o+" . ";
}
Triple before(size_t i) { const auto s=i%scopes,r=i/scopes; return {iri("subject",s,r),iri("predicate",s),iri("old",s,r)}; }
Triple after(size_t i) { const auto s=i%scopes,r=i/scopes; return {iri("subject",s,r),iri("predicate",s),iri("new",s)}; }
std::string change(size_t i) { return "DELETE DATA { "+line(before(i))+"}; INSERT DATA { "+line(after(i))+"}"; }
struct Fixture {
    std::vector<Triple> ordered;
    Rows all;
    std::array<std::string,offers> bodies;
};
Fixture fixture(size_t fillers) {
    need(fillers==512||fillers==1024,"exact bounded shape");
    const size_t seed_rows=scopes*(per_scope+fillers+1);
    Fixture f;
    for(size_t s=0;s<scopes;++s) {
        // Same fixed predicate; new object already exists before every update.
        f.ordered.emplace_back(iri("anchor",s),iri("predicate",s),iri("new",s));
        for(size_t r=0;r<per_scope;++r)f.ordered.push_back(before(r*scopes+s));
        for(size_t r=0;r<fillers;++r)f.ordered.emplace_back(iri("filler-s",s,r),iri("predicate",s),iri("filler-o",s,r));
    }
    f.all.insert(f.ordered.begin(),f.ordered.end());
    need(f.all.size()==seed_rows && f.ordered.size()==seed_rows,"seed exact unique rows");
    for(size_t i=0;i<offers;++i) {
        f.bodies[i]=change(i); need(f.bodies[i].size()<=max_body,"bounded write body");
        need(f.all.contains(before(i))&&!f.all.contains(after(i)),"initial change inventory");
    }
    return f;
}
Rows all(const Owner::ReadPin& pin) {
    Rows rows;size_t n=0;
    pin.select(query,[&](const triplebit::Store::Row& row) {
        need(row.size()==3,"query row schema");
        need(rows.emplace(std::string(row[0]),std::string(row[1]),std::string(row[2])).second,"duplicate row");
        ++n;
    });
    need(n==rows.size()&&n==pin.size(),"query size/count");
    return rows;
}
Owner::Version seed(Owner& owner,const Fixture& f) {
    auto v=owner.version();need(v.revision==0,"fresh owner");
    for(size_t off=0;off<f.ordered.size();off+=seed_chunk) {
        std::string body="INSERT DATA { ";
        auto end=std::min(off+seed_chunk,f.ordered.size());
        for(size_t i=off;i<end;++i)body+=line(f.ordered[i]);
        body+="}";
        need(body.size()<=max_body,"bounded seed body");
        auto r=owner.update(body,v);
        need(r.previous==v&&r.current.epoch==v.epoch&&r.current.revision==v.revision+1&&r.changes.inserted==end-off&&!r.changes.deleted,"exact seed ACK/version");
        v=r.current;
    }
    need(v.revision==(f.all.size()+seed_chunk-1)/seed_chunk&&all(owner.pin())==f.all,"seed full bag");
    return v;
}
enum class Outcome { None, Accepted, WriterBusy, Stale, RetentionBusy, InputBusy, TripleBusy, Cancelled, Oom, Other };
const char* name(Outcome c) {
    switch(c) {
    case Outcome::None:return "none";case Outcome::Accepted:return "accepted";
    case Outcome::WriterBusy:return "writer_busy";case Outcome::Stale:return "stale";
    case Outcome::RetentionBusy:return "retention_busy";case Outcome::InputBusy:return "input_busy";
    case Outcome::TripleBusy:return "triple_busy";case Outcome::Cancelled:return "cancelled";
    case Outcome::Oom:return "oom";case Outcome::Other:return "other";
    }
    return "unknown";
}
Outcome busy(std::string_view s) {
    if(s=="memory writer admission full")return Outcome::WriterBusy;
    if(s=="memory retained generation limit reached")return Outcome::RetentionBusy;
    if(s=="memory committed input budget reached")return Outcome::InputBusy;
    if(s=="memory graph triple limit reached")return Outcome::TripleBusy;
    return Outcome::Other;
}
struct Attempt {
    Outcome outcome=Outcome::None;
    Owner::Version expected{};
    std::optional<Owner::Commit> commit;
    std::exception_ptr unexpected;
    std::uint64_t latency_ns=0;
};
template<class Call>
Attempt attempt(Owner::Version expected,Call call) {
    Attempt a;a.expected=expected;
    auto begin=Clock::now();
    try { a.commit=call();a.outcome=Outcome::Accepted; }
    catch(const Owner::Busy& e) { a.outcome=busy(e.what());if(a.outcome==Outcome::Other)a.unexpected=std::current_exception(); }
    catch(const Owner::Stale& e) {
        a.outcome=std::string_view(e.what())=="stale memory generation"?Outcome::Stale:Outcome::Other;
        if(a.outcome==Outcome::Other)a.unexpected=std::current_exception();
    }
    catch(const std::bad_alloc&) { a.outcome=Outcome::Oom; }
    catch(const std::runtime_error& e) {
        a.outcome=std::string_view(e.what())=="query cancelled"?Outcome::Cancelled:Outcome::Other;
        if(a.outcome==Outcome::Other)a.unexpected=std::current_exception();
    }
    catch(...) { a.outcome=Outcome::Other;a.unexpected=std::current_exception(); }
    a.latency_ns=std::max<std::uint64_t>(1,std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-begin).count());
    return a;
}
void accept(const Attempt& a,const Owner::Version& expected) {
    need(a.outcome==Outcome::Accepted&&a.commit.has_value(),"accepted outcome/receipt");
    const auto& r=*a.commit;
    need(a.expected==expected&&r.previous==expected&&r.current.epoch==expected.epoch&&r.current.revision==expected.revision+1&&r.changes.inserted==1&&r.changes.deleted==1,"exact update receipt");
}
void apply_oracle(Rows& rows,size_t i) {
    need(rows.erase(before(i))==1&&rows.insert(after(i)).second,"independent accepted edit replay");
}
void emit_attempt(size_t n,size_t i,const Attempt& a) {
    std::cout<<"OFFER "<<n<<" "<<i<<" "<<i%scopes<<" "<<a.expected.revision<<" "<<name(a.outcome)<<" "<<a.latency_ns;
    if(a.commit)std::cout<<" "<<a.commit->previous.revision<<" "<<a.commit->current.revision<<" "<<a.commit->changes.inserted<<" "<<a.commit->changes.deleted;
    std::cout<<"\n";
}
struct StartGate {
    std::latch open{1};
    std::atomic<bool> abort{false};
    void release(bool failed) {abort.store(failed,std::memory_order_release);open.count_down();}
};
void offered_grid(size_t n,const Fixture& f) {
    need(n==1||n==2||n==4||n==8,"fixed offered concurrency");
    Owner owner({8,3,f.all.size()+64,16*1024*1024});
    auto initial=seed(owner,f);auto old=owner.pin();
    need(old.version()==initial&&all(old)==f.all,"fresh pinned old snapshot");
    std::array<Attempt,offers> results{};
    std::array<Owner::Version,offers> snapshots{};
    // Warm persistent workers with start gate; launch failures cannot strand
    // a partially populated barrier. Every attempt shares exact round Version.
    std::barrier phase(static_cast<std::ptrdiff_t>(n+1));
    std::latch ready(static_cast<std::ptrdiff_t>(n));StartGate start;
    std::vector<std::jthread> workers;workers.reserve(n);
    Owner::Version expected{};
    try {
        for(size_t j=0;j<n;++j)workers.emplace_back([&,j] {
            ready.count_down();start.open.wait();
            if(start.abort.load(std::memory_order_acquire))return;
            for(size_t r=0;r<offers/n;++r) {
                phase.arrive_and_wait();
                const size_t i=r*n+j;
                results[i]=attempt(expected,[&]{return owner.update(f.bodies[i],expected);});
                phase.arrive_and_wait();
            }
        });
    } catch(...) {start.release(true);throw;}
    ready.wait();start.release(false);
    auto wall_start=Clock::now();
    for(size_t r=0;r<offers/n;++r) {
        expected=owner.version();snapshots[r]=expected;
        phase.arrive_and_wait();phase.arrive_and_wait();
    }
    auto elapsed=std::max<std::uint64_t>(1,std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-wall_start).count());
    for(auto& w:workers)w.join();
    // Validation deliberately outside timed windows. Every offered result
    // survives, even if later semantic validation requires a HOLD.
    Rows oracle=f.all;auto current=initial;std::array<size_t,10> counts{};
    for(size_t i=0;i<offers;++i) {emit_attempt(n,i,results[i]);++counts[static_cast<size_t>(results[i].outcome)];}
    std::cout<<"GRID "<<n<<" "<<offers<<" "<<counts[static_cast<size_t>(Outcome::Accepted)]<<" "<<elapsed<<"\n"<<std::flush;
    for(size_t r=0;r<offers/n;++r) {
        need(snapshots[r]==current,"single round shared exact snapshot");
        size_t accepted=0;
        for(size_t j=0;j<n;++j) {
            const size_t i=r*n+j;const auto& a=results[i];
            need(a.expected==snapshots[r]&&a.latency_ns>0,"exact offered token and nonzero latency");
            if(a.unexpected)std::rethrow_exception(a.unexpected);
            if(a.outcome==Outcome::Accepted) {
                accept(a,snapshots[r]);apply_oracle(oracle,i);current=a.commit->current;++accepted;
            } else {
                need(!a.commit&&(a.outcome==Outcome::WriterBusy||a.outcome==Outcome::Stale),"unexpected refusal/HOLD");
            }
        }
        // All disjoint writes are meaningful and root is adequately admitted.
        // With exact same global token exactly one successful write per round.
        need(accepted==1,"legacy shared-token serialization violated");
    }
    need(owner.version()==current&&current.revision==initial.revision+offers/n,"final exact version chain");
    need(old.version()==initial&&all(old)==f.all&&all(owner.pin())==oracle,"same logical graph old and new exact bags");
    std::cout<<"PASS GRID "<<n<<" old/new exact "<<oracle.size()<<" accepted "<<offers/n<<"\n"<<std::flush;
}
void serial_equal_work(const Fixture& f,const std::vector<size_t>& ids) {
    // Separate equal-accepted oracle control, never retries the offered cohort.
    // A caller supplies exactly the accepted ID set of a completed comparator;
    // execute once each in global acceptance order using fresh explicit token.
    Owner owner({8,3,f.all.size()+64,16*1024*1024});auto v=seed(owner,f);
    auto old=owner.pin();Rows oracle=f.all;std::set<size_t> unique;
    for(auto i:ids) need(i<offers&&unique.insert(i).second,"equal accepted script unique IDs");
    std::vector<Attempt> samples;samples.reserve(ids.size());
    auto start=Clock::now();
    for(auto i:ids) {
        auto a=attempt(v,[&]{return owner.update(f.bodies[i],v);});samples.push_back(a);
        if(a.outcome!=Outcome::Accepted||!a.commit)break;
        v=a.commit->current;
    }
    auto wall=std::max<std::uint64_t>(1,std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count());
    for(size_t k=0;k<samples.size();++k)emit_attempt(1,ids[k],samples[k]);
    std::cout<<std::flush;
    need(samples.size()==ids.size(),"equal work incomplete/HOLD");
    auto prior=old.version();
    for(size_t k=0;k<ids.size();++k){accept(samples[k],prior);prior=samples[k].commit->current;apply_oracle(oracle,ids[k]);}
    need(prior==v,"equal work version chain");
    need(all(owner.pin())==oracle&&all(old)==f.all&&owner.version()==v,"serial equal accepted work exact");
    std::cout<<"EQUAL_WORK "<<ids.size()<<" "<<wall<<"\n";
}
void forced_controls(const Fixture& f) {
    // One owner, two retained old generations pinned under cap3. Check exact
    // retention diagnostic without confusing it with a concurrent writer.
    Owner owner({8,3,f.all.size()+64,16*1024*1024});
    auto v1=seed(owner,f);std::optional<Owner::ReadPin> p1(owner.pin());
    auto a=attempt(v1,[&]{return owner.update(f.bodies[0],v1);});accept(a,v1);
    auto v2=a.commit->current;auto p2=owner.pin();
    auto b=attempt(v2,[&]{return owner.update(f.bodies[1],v2);});accept(b,v2);
    auto v3=b.commit->current;Rows oracle=f.all;apply_oracle(oracle,0);apply_oracle(oracle,1);
    auto c=attempt(v3,[&]{return owner.update(f.bodies[2],v3);});
    need(c.outcome==Outcome::RetentionBusy&&!c.commit&&owner.version()==v3&&all(owner.pin())==oracle,"typed retention/no change");
    p1.reset();
    // Hold actual writer_ after staging, verify concurrent refusal with same
    // snapshot. Abort by throwing via test seam; preserve original graph.
    struct Gate {std::latch staged{1},release{1};bool opened=false;void open(){if(!opened){release.count_down();opened=true;}}~Gate(){open();}};
    Gate gate;std::exception_ptr failure;bool entered=false;
    std::vector<std::jthread> worker;worker.reserve(1);
    // Ensure gate destroyed before joining on exceptions.
    struct Release {Gate& gate;~Release(){gate.open();}} release{gate};
    worker.emplace_back([&] {
        try {
            Access::update(owner,f.bodies[2],v3,{},[&] {entered=true;gate.staged.count_down();gate.release.wait();throw std::logic_error("explicit fixture abort");});
        } catch(...) {failure=std::current_exception();}
        if(!entered)gate.staged.count_down();
    });
    gate.staged.wait();
    need(entered,"actual writer staged hook");
    auto d=attempt(v3,[&]{return owner.update(f.bodies[3],v3);});
    need(d.outcome==Outcome::WriterBusy&&!d.commit&&all(owner.pin())==oracle,"typed writer Busy/no change");
    gate.open();worker[0].join();
    need(failure!=nullptr,"explicit staged abort");
    try{std::rethrow_exception(failure);}catch(const std::logic_error& e){need(std::string_view(e.what())=="explicit fixture abort","expected abort");}
    need(owner.version()==v3&&all(owner.pin())==oracle,"abort unchanged");
    auto st=attempt(v2,[&]{return owner.update(f.bodies[4],v2);});need(st.outcome==Outcome::Stale&&!st.commit,"typed stale");
    auto stop=std::stop_source{};stop.request_stop();auto can=attempt(v3,[&]{return owner.update(f.bodies[4],v3,stop.get_token());});need(can.outcome==Outcome::Cancelled&&!can.commit,"typed cancellation");
    auto e=attempt(v3,[&]{return owner.update(f.bodies[2],v3);});accept(e,v3);apply_oracle(oracle,2);
    Rows old2=f.all;apply_oracle(old2,0);
    need(all(p2)==old2&&all(owner.pin())==oracle,"retention release and exact old/new");
    const auto tiny="INSERT DATA { <urn:a> <urn:p> <urn:b> . }";
    const auto tiny2="INSERT DATA { <urn:b> <urn:p> <urn:a> . }";
    Owner limited_input({1,3,8,std::string_view(tiny).size()});
    auto vi=limited_input.update(tiny,limited_input.version()).current;
    const auto ib=attempt(vi,[&]{return limited_input.update(tiny2,vi);});
    need(ib.outcome==Outcome::InputBusy&&!ib.commit&&limited_input.version()==vi&&all(limited_input.pin()).size()==1,"typed input budget/no change");
    Owner limited_triples({1,3,1,1024});
    auto vt=limited_triples.update(tiny,limited_triples.version()).current;
    const auto tb=attempt(vt,[&]{return limited_triples.update(tiny2,vt);});
    need(tb.outcome==Outcome::TripleBusy&&!tb.commit&&limited_triples.version()==vt&&all(limited_triples.pin()).size()==1,"typed triple budget/no change");
    for(const auto* x:std::array<const Attempt*,6>{&c,&d,&st,&can,&ib,&tb})std::cout<<"CONTROL "<<name(x->outcome)<<" "<<x->expected.revision<<" "<<x->latency_ns<<"\n";
    std::cout<<"PASS CONTROLS retention writer_busy stale cancelled staged_abort input_budget triple_budget old/new exact\n"<<std::flush;
}
}
// Source-pinned CI-only pre-work protocol; no argument parsing, fixture,
// graph, worker, seed or timed operation before exact G followed by EOF.
static bool prework_barrier() noexcept {
    constexpr char ready[]="SG_WORKLOAD_READY_V1\n";
    unsigned char grant=0,extra=0;
    ssize_t k;
    do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
    if(k!=0)return false;
    do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
    if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
    do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
    if(k!=1||grant!='G')return false;
    do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
    return k==0;
}
int main(int argc,char** argv) {
    if(!prework_barrier())return 2;
    try {
        need(argc>=3,"shape and operation required");
        const std::string_view shape=argv[1],operation=argv[2];
        need(shape=="below"||shape=="above","exact frozen threshold shape");
        auto f=fixture(shape=="below"?512:1024);
        // No native until external reviewed guarded launch. Same binary
        // supports two separate fixed shapes and exact 1/2/4/8 offered.
        if(argc==3&&operation=="controls")forced_controls(f);
        else if(argc==3&&(operation=="1"||operation=="2"||operation=="4"||operation=="8"))offered_grid(std::stoul(argv[2]),f);
        else if(argc>3&&operation=="equal-work") {
            std::vector<size_t> ids;need(argc-3<=static_cast<int>(offers),"bounded equal work");
            for(int j=3;j<argc;++j) {
                std::string s=argv[j];need(!s.empty()&&s.size()<=3&&s.find_first_not_of("0123456789")==std::string::npos,"exact numeric ID");
                ids.push_back(std::stoul(s));
            }
            serial_equal_work(f,ids);
        } else throw std::invalid_argument("below|above controls|1|2|4|8|equal-work <ids>");
        return 0;
    } catch(const std::exception& e){std::cerr<<"HOLD "<<e.what()<<"\n";return 1;}
}
