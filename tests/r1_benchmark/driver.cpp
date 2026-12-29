// Private measurement of the same M1 owner API with/without an outer mutex.
// Fixed synthetic read/write attempts; no durable, CLI or transport exercise.
#include "storage/memory_generation.hpp"
#include "sparql/syntax.hpp"

#include <algorithm>
#include <array>
#include <atomic>
#include <barrier>
#include <bitset>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <exception>
#include <iostream>
#include <latch>
#include <mutex>
#include <optional>
#include <set>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <tuple>
#include <vector>

namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    static bool writer_free(MemoryGenerationOwner& owner) {
        std::unique_lock lock(owner.writer_,std::try_to_lock);
        return lock.owns_lock();
    }
};
}
namespace {
using Owner=triplebit::experimental::MemoryGenerationOwner;
using Clock=std::chrono::steady_clock;
using Version=Owner::Version;
using Triple=std::tuple<std::string,std::string,std::string>;
constexpr unsigned chains=4096,waves=16,reads_wave=16,writes_wave=4;
constexpr unsigned read_count=waves*reads_wave,write_count=waves*writes_wave;
constexpr std::uint64_t graph_size=2*chains+2;
constexpr std::size_t seed_chunk=256,seed_term_max=32,seed_workspace=4*1024*1024;
constexpr std::uint64_t seed_revision=(graph_size+seed_chunk-1)/seed_chunk;
// Exact parser charges for one flat default INSERT DATA of full absolute IRIs.
constexpr std::size_t seed_fixed_charge=4*sizeof(triplebit::detail::UpdateOperation)+
    4*(sizeof(triplebit::Query::Group)+sizeof(triplebit::Query::Step))+2*sizeof(triplebit::detail::UpdateTemplate);
constexpr std::size_t seed_row_charge=4*sizeof(triplebit::Query::Step)+16*seed_term_max;
constexpr std::size_t seed_request_max=16+seed_chunk*(3*seed_term_max+5);
static_assert(seed_revision==33&&64*seed_request_max+seed_fixed_charge+seed_chunk*seed_row_charge<seed_workspace);
constexpr std::string_view p="<urn:m1:p>",q="<urn:m1:q>",state="<urn:m1:state>",w0="<urn:m1:witness:0>",w1="<urn:m1:witness:1>";
constexpr std::string_view seed_state="<urn:m1:state:seed>";
void need(bool ok,const char* why){if(!ok)throw std::runtime_error(why);}
std::uint64_t ns(Clock::time_point a,Clock::time_point b){
    return static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count());
}
std::string term(char type,unsigned index){return "<urn:m1:chain:"+std::string(1,type)+":"+std::to_string(index)+">";}
std::string event_state(unsigned event){return "<urn:m1:state:event:"+std::to_string(event)+">";}
std::string triple(std::string_view a,std::string_view b,std::string_view c){return std::string(a)+" "+std::string(b)+" "+std::string(c)+" .\n";}
std::string witnesses(std::string_view value){return triple(w0,state,value)+triple(w1,state,value);}
Version seed_graph(Owner& owner){
    // Seed commits are untimed and have no retained ReadPins. Do not exceed
    // the parser's 4 MiB accounting workspace (64 charge bytes per input byte
    // plus exact structural charges). Keep identical RDF/insert order.
    const auto zero=owner.version();need(zero.revision==0,"new owner must be unseeded");
    auto latest=zero;std::size_t count=0,total=0;
    std::string body="INSERT DATA {\n";
    auto flush=[&]{
        if(!count)return;
        body+='}';need(body.size()<=seed_request_max&&64*body.size()+seed_fixed_charge+count*seed_row_charge<seed_workspace,"seed parser workspace bound");
        const auto ack=owner.update(body,latest);
        need(ack.previous==latest&&ack.current.epoch==zero.epoch&&ack.current.revision==latest.revision+1&&ack.changes.inserted==count&&!ack.changes.deleted,"seed chunk ACK mismatch");
        latest=ack.current;total+=count;count=0;body="INSERT DATA {\n";
    };
    auto add=[&](std::string_view a,std::string_view pred,std::string_view z){
        need(a.size()<=seed_term_max&&pred.size()<=seed_term_max&&z.size()<=seed_term_max,"seed term bound");
        body+=triple(a,pred,z);if(++count==seed_chunk)flush();
    };
    for(unsigned i=0;i<chains;++i){add(term('a',i),p,term('b',i));add(term('b',i),q,term('c',i));}
    add(w0,state,seed_state);add(w1,state,seed_state);flush();
    need(total==graph_size&&latest.revision==seed_revision&&owner.version()==latest,"cumulative seed receipt chain");
    return latest;
}
std::string update_body(std::string_view previous,std::string_view next){return "DELETE DATA {\n"+witnesses(previous)+"}; INSERT DATA {\n"+witnesses(next)+"}";}
struct Lexicon {
    std::array<std::string,chains> a,c;
    Lexicon(){for(unsigned i=0;i<chains;++i){a[i]=term('a',i);c[i]=term('c',i);}}
};
unsigned lexical_index(std::string_view x,const Lexicon& terms){
    constexpr std::string_view prefix="<urn:m1:chain:a:";
    need(x.starts_with(prefix)&&x.ends_with('>'),"incorrect chain term shape");
    auto digits=x.substr(prefix.size(),x.size()-prefix.size()-1);unsigned n=0;
    auto result=std::from_chars(digits.data(),digits.data()+digits.size(),n);
    need(result.ec==std::errc{}&&result.ptr==digits.data()+digits.size()&&n<chains&&x==terms.a[n],"incorrect chain term ordinal");return n;
}

struct ReadCase { unsigned event,index; bool broad; std::string query; };
std::vector<ReadCase> trace(){
    std::vector<ReadCase> out;out.reserve(read_count);
    for(unsigned event=0;event<read_count;++event){
        // Each wave has eight broad and eight selective chain queries.
        // Rotating parity prevents using only one query shape on a fixed worker.
        const auto wave=event/reads_wave,local=event%reads_wave;
        const bool broad=(local+wave)%2==0;
        const unsigned index=(event*73+17)%chains;
        std::string text=broad?"SELECT ?a ?c ?v ?w WHERE { ?a ":"SELECT ?c ?v ?w WHERE { "+term('a',index)+" ";
        text+=std::string(p)+" ?b . ?b "+std::string(q)+" ?c . "+std::string(w0)+" "+std::string(state)+" ?v . "+std::string(w1)+" "+std::string(state)+" ?w . }";
        out.push_back({event,index,broad,std::move(text)});
    }
    return out;
}

struct ReadProof {
    Version version{};std::string witness;std::uint64_t rows=0;
    Clock::time_point pin_acquired{},query_end{},pin_release_begin{},pin_destroy_end{};
};
ReadProof read_exact(Owner& owner,const ReadCase& item,const Lexicon& terms){
    ReadProof result;
    {
    auto pin=owner.pin();result.pin_acquired=Clock::now();result.version=pin.version();need(pin.size()==graph_size,"pinned graph size");
    std::bitset<chains> seen;
    pin.select(item.query,[&](const triplebit::Store::Row& row){
        const unsigned shift=item.broad?1:0;
        need(row.size()==3+shift,"incorrect query row shape");
        unsigned index=item.broad?lexical_index(row[0],terms):item.index;
        need(row[shift]==terms.c[index],"cross-chain or incorrect endpoint");
        need(!seen.test(index),"duplicate result row");seen.set(index);
        const auto value=row[1+shift],other=row[2+shift];
        need(value==other,"torn witness pair");
        if(!result.rows)result.witness=std::string(value);
        else need(result.witness==value,"mixed witnesses within pinned cursor");
        ++result.rows;
    });
    result.query_end=Clock::now();
    need(pin.version()==result.version,"pin version changed");
    need(result.rows==(item.broad?chains:1)&&seen.count()==result.rows,"missing chain rows");
    result.pin_release_begin=Clock::now();
    } // Drop the strong graph reference and reader permit within this operation.
    result.pin_destroy_end=Clock::now();
    return result;
}

struct Timing {std::uint64_t queue=0,execution=0,total=0,submit=0,begin=0,end=0;};
struct ReadEvent {bool done=false,busy=false;unsigned thread=0;ReadProof proof;Timing time;std::string refusal;};
struct WriteEvent {bool done=false,busy=false;Version previous{},current{};std::uint64_t inserted=0,deleted=0,api_return=0;Timing time;std::string refusal;};

std::set<Triple> verify_final(Owner& owner,std::string_view last,Version ack){
    std::set<Triple> expected;
    for(unsigned i=0;i<chains;++i){expected.emplace(term('a',i),std::string(p),term('b',i));expected.emplace(term('b',i),std::string(q),term('c',i));}
    expected.emplace(std::string(w0),std::string(state),std::string(last));expected.emplace(std::string(w1),std::string(state),std::string(last));
    auto pin=owner.pin();need(pin.version()==ack&&pin.size()==graph_size,"final version/size mismatch");
    std::set<Triple> actual;std::uint64_t rows=0;
    pin.select("SELECT ?s ?p ?o WHERE { ?s ?p ?o }",[&](const triplebit::Store::Row& row){
        need(row.size()==3,"final row shape");actual.emplace(std::string(row[0]),std::string(row[1]),std::string(row[2]));++rows;
    });
    need(rows==graph_size&&actual.size()==graph_size&&actual==expected,"final full RDF set or multiplicity differs from ACKs");
    return actual;
}

std::uint64_t quantile(std::vector<std::uint64_t> values,unsigned pct){
    if(values.empty())return 0;
    std::sort(values.begin(),values.end());return values[(pct*values.size()+99)/100-1];
}
void metrics(std::string_view kind,const std::vector<Timing>& times){
    std::vector<std::uint64_t> queue,execution,total;queue.reserve(times.size());execution.reserve(times.size());total.reserve(times.size());
    for(auto t:times){queue.push_back(t.queue);execution.push_back(t.execution);total.push_back(t.total);}
    std::cout<<"METRIC "<<kind<<" n="<<times.size();
    if(!times.empty())std::cout<<" queue_p50_ns="<<quantile(queue,50)<<" queue_p95_ns="<<quantile(queue,95)
        <<" exec_p50_ns="<<quantile(execution,50)<<" exec_p95_ns="<<quantile(execution,95)
        <<" total_p50_ns="<<quantile(total,50)<<" total_p95_ns="<<quantile(total,95);
    std::cout<<'\n';
}


struct R1Event {
    bool issued=false, accepted=false;
    std::uint64_t submit=0,begin=0,end=0,previous=0,current=0,inserted=0,deleted=0,probes=0;
};
constexpr unsigned warm=8, measured=64;
void r1(std::string_view policy,std::string_view work){
    Owner::Limits limits{2,3,graph_size,16*1024*1024};
#ifdef R1_CANDIDATE
    need(policy=="inline"||policy=="tracked","invalid policy");
    limits.reclamation=policy=="tracked"?Owner::Reclamation::AfterUnlockTracked:Owner::Reclamation::Inline;
#else
    need(policy=="stock","invalid stock policy");
#endif
    need(work=="serial"||work=="handoff","invalid work");
    Owner owner(limits);auto base=seed_graph(owner);verify_final(owner,seed_state,base);
    std::array<std::string,warm+measured> requests;
    for(unsigned i=0;i<requests.size();++i)
        requests[i]=update_body(i==0?std::string(seed_state):event_state(i-1),event_state(i));
    auto check_ack=[&](const Owner::Commit& ack,Version expected){
        need(ack.previous==expected&&ack.current.epoch==expected.epoch&&
             ack.current.revision==expected.revision+1&&ack.changes.inserted==2&&ack.changes.deleted==2,"R1 ACK mismatch");};
    for(unsigned i=0;i<warm;++i){const auto ack=owner.update(requests[i],base);check_ack(ack,base);base=ack.current;}
    verify_final(owner,event_state(warm-1),base);
    std::array<R1Event,measured> events{};std::atomic<bool> abort{false};
    std::array<std::exception_ptr,2> errors{};const bool handoff=work=="handoff";
    std::latch ready(handoff?2:1),start(1);Clock::time_point origin;
    auto worker=[&](unsigned t){
        ready.count_down();start.wait();
        try{for(unsigned i=t;i<measured&&!abort.load();i+=handoff?2:1){
            auto& e=events[i];e.submit=ns(origin,Clock::now());auto expected=base;expected.revision+=i;
            if(handoff){
                const auto deadline=Clock::now()+std::chrono::seconds(2);
                for(;;){
                    if(abort.load())return;
                    auto current=owner.version();
                    need(current.epoch==expected.epoch&&current.revision<=expected.revision,"unexpected handoff revision");
                    if(current==expected){
                        ++e.probes;
                        if(triplebit::experimental::MemoryGenerationTestAccess::writer_free(owner))break;
                    }
                    need(Clock::now()<deadline,"handoff gate timeout");
                    std::this_thread::sleep_for(std::chrono::microseconds(50));
                }
            }
            e.begin=ns(origin,Clock::now());e.issued=true;e.previous=expected.revision;
            const auto ack=owner.update(requests[warm+i],expected);
            e.end=ns(origin,Clock::now());check_ack(ack,expected);
            e.current=ack.current.revision;e.inserted=ack.changes.inserted;e.deleted=ack.changes.deleted;e.accepted=true;
        }}catch(...){errors[t]=std::current_exception();abort.store(true);}
    };
    std::vector<std::jthread> workers;workers.reserve(2);
    try{workers.emplace_back(worker,0);if(handoff)workers.emplace_back(worker,1);}
    catch(...){abort.store(true);start.count_down();for(auto& x:workers)x.join();throw;}
    ready.wait();origin=Clock::now();start.count_down();for(auto& x:workers)x.join();
    const auto elapsed=ns(origin,Clock::now());
    unsigned issued=0,accepted=0,overlap=0;
    for(unsigned i=0;i<measured;++i){
        const auto& e=events[i];issued+=e.issued;accepted+=e.accepted;
        if(i&&e.accepted&&events[i-1].accepted) overlap+=e.begin<events[i-1].end;
        std::cout<<"EVENT id="<<i<<" issued="<<e.issued<<" accepted="<<e.accepted<<" previous="<<e.previous
        <<" current="<<e.current<<" inserted="<<e.inserted<<" deleted="<<e.deleted<<" submit_ns="<<e.submit
        <<" begin_ns="<<e.begin<<" end_ns="<<e.end<<" probes="<<e.probes<<'\n';
    }
    std::cout<<"SUMMARY policy="<<policy<<" workload="<<work<<" attempted="<<measured<<" issued="<<issued<<" accepted="<<accepted
        <<" overlap="<<overlap<<" elapsed_ns="<<elapsed<<" base_revision="<<base.revision<<" final_revision="<<owner.version().revision<<'\n'<<std::flush;
    for(const auto& err:errors)if(err)std::rethrow_exception(err);
    need(!abort.load()&&accepted==measured&&issued==measured&&elapsed>0,"incomplete work");
    need(handoff||overlap==0,"unexpected serial overlap");
    auto final=base;final.revision+=measured;
    for(const auto& [a,b,c]:verify_final(owner,event_state(warm+measured-1),final))
        std::cout<<"TRIPLE "<<a<<' '<<b<<' '<<c<<'\n';
    std::cout<<"PASS exact R1 workload\n";
}
}
int main(int argc,char** argv){
    try{
        std::array<char,6> word{};
        need(static_cast<bool>(std::cin.read(word.data(),word.size()))&&std::string_view(word.data(),word.size())=="START\n","expected START");
        std::cout<<"READY r1-concurrency-v1\n"<<std::flush;
        need(argc==3,"usage: r1 stock|inline|tracked serial|handoff");
        r1(argv[1],argv[2]);return 0;
    }catch(const Owner::Busy& e){std::cerr<<"R1 Busy: "<<e.what()<<'\n';return 1;}
    catch(const Owner::Stale& e){std::cerr<<"R1 Stale: "<<e.what()<<'\n';return 1;}
    catch(const std::exception& e){std::cerr<<"R1 HOLD: "<<e.what()<<'\n';return 1;}
}
