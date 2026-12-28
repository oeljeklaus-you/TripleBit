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

void benchmark(bool serialized,bool mixed,unsigned readers){
    // Same owner limits for both arms at a given reader count. Retention
    // pressure is part of the mixed workload and may refuse writes (Busy).
    Owner owner({readers,3,graph_size,16*1024*1024});
    const auto seeded=seed_graph(owner);
    verify_final(owner,seed_state,seeded);
    const Lexicon terms;const auto cases=trace();std::array<ReadEvent,read_count> reads{};std::array<WriteEvent,write_count> writes{};
    // Identical untimed warmup before every fresh invocation.
    for(unsigned i=0;i<8;++i){const auto proof=read_exact(owner,cases[i],terms);need(proof.version==seeded&&proof.witness==seed_state,"warmup oracle");}
    Version latest=seeded;std::string latest_state(seed_state);
    std::mutex outer;
    const unsigned participants=readers+(mixed?1:0);
    std::latch ready(participants),start(1);
    std::barrier wave_barrier(static_cast<std::ptrdiff_t>(participants));
    std::atomic<bool> abort{false};std::vector<std::exception_ptr> errors(participants);
    std::vector<std::jthread> workers;workers.reserve(participants);
    Clock::time_point wall_start; // Published once by start latch release.
    auto reader=[&](unsigned thread){
        ready.count_down();start.wait();if(abort.load())return;
        for(unsigned wave=0;wave<waves;++wave){
            wave_barrier.arrive_and_wait();
            if(!abort.load())try{
                for(unsigned local=thread;local<reads_wave;local+=readers){
                    if(abort.load())break;
                    const auto i=wave*reads_wave+local;auto& result=reads[i];result.thread=thread;
                    const auto submitted=Clock::now();std::unique_lock lock(outer,std::defer_lock);if(serialized)lock.lock();const auto begin=Clock::now();
                    try{result.proof=read_exact(owner,cases[i],terms);}
                    catch(const Owner::Busy& e){result.busy=true;result.refusal=e.what();}
                    const auto finished=Clock::now();result.time={ns(submitted,begin),ns(begin,finished),ns(submitted,finished),ns(wall_start,submitted),ns(wall_start,begin),ns(wall_start,finished)};result.done=true;
                }
            }catch(...){errors[thread]=std::current_exception();abort.store(true);}
            wave_barrier.arrive_and_wait();
        }
    };
    auto writer=[&]{
        ready.count_down();start.wait();if(abort.load())return;
        for(unsigned wave=0;wave<waves;++wave){
            wave_barrier.arrive_and_wait();
            if(!abort.load())try{
                for(unsigned local=0;local<writes_wave;++local){
                    if(abort.load())break;
                    const auto i=wave*writes_wave+local;auto& result=writes[i];
                    const auto target=event_state(i);const auto body=update_body(latest_state,target);
                    // Only accepted and verified ACKs advance writer state.
                    // Busy is a recorded single attempt, never retried.
                    const auto submitted=Clock::now();std::unique_lock lock(outer,std::defer_lock);if(serialized)lock.lock();const auto begin=Clock::now();
                    result.previous=latest;
                    try{
                        const auto ack=owner.update(body,latest);
                        result.api_return=ns(wall_start,Clock::now());
                        need(ack.previous==latest&&ack.current.epoch==latest.epoch&&ack.current.revision==latest.revision+1&&ack.changes.inserted==2&&ack.changes.deleted==2,"write ACK mismatch");
                        result.current=ack.current;result.inserted=ack.changes.inserted;result.deleted=ack.changes.deleted;
                        latest=ack.current;latest_state=target;
                    }catch(const Owner::Busy& e){result.api_return=ns(wall_start,Clock::now());result.busy=true;result.refusal=e.what();result.current=latest;need(owner.version()==latest,"Busy changed revision");}
                    const auto finished=Clock::now();result.time={ns(submitted,begin),ns(begin,finished),ns(submitted,finished),ns(wall_start,submitted),ns(wall_start,begin),ns(wall_start,finished)};result.done=true;
                }
            }catch(...){errors[readers]=std::current_exception();abort.store(true);}
            wave_barrier.arrive_and_wait();
        }
    };
    try{for(unsigned i=0;i<readers;++i)workers.emplace_back(reader,i);if(mixed)workers.emplace_back(writer);}
    catch(...){abort.store(true);start.count_down();for(auto& worker:workers)worker.join();throw;}
    ready.wait();wall_start=Clock::now();start.count_down();for(auto& worker:workers)worker.join();const auto wall_end=Clock::now();
    for(const auto& error:errors)if(error)std::rethrow_exception(error);
    need(!abort.load(),"worker aborted");
    // Build independent version-to-witness history after all threads join.
    // Reader validation does not race the writer or consult an unacknowledged state.
    std::vector<std::string> states{std::string(seed_state)};
    auto ack=seeded;unsigned accepted=0,busy=0;
    std::vector<Timing> write_ok,write_busy,read_ok,read_busy;
    if(mixed)for(unsigned i=0;i<write_count;++i){
        const auto& event=writes[i];need(event.done&&event.previous==ack,"writer attempt order/ACK chain");
        if(event.busy){need(event.current==ack&&!event.inserted&&!event.deleted&&!event.refusal.empty(),"Busy ACK shape");++busy;write_busy.push_back(event.time);}
        else{need(event.current.epoch==ack.epoch&&event.current.revision==ack.revision+1&&event.inserted==2&&event.deleted==2,"accepted write ACK chain");ack=event.current;states.push_back(event_state(i));++accepted;write_ok.push_back(event.time);}
    }
    need(ack==latest&&latest_state==states.back()&&(!mixed||(accepted+busy==write_count)),"independent ACK ledger differs");
    std::uint64_t result_rows=0;unsigned read_refused=0;
    for(unsigned i=0;i<read_count;++i){const auto& event=reads[i];need(event.done,"missing read attempt");
        if(event.busy){++read_refused;read_busy.push_back(event.time);continue;}
        const auto rev=event.proof.version.revision;
        need(event.proof.version.epoch==ack.epoch&&rev>=seeded.revision&&rev-seeded.revision<states.size(),"read pinned unacknowledged revision");
        need(event.proof.witness==states[rev-seeded.revision]&&event.proof.rows==(cases[i].broad?chains:1),"read rows differ from accepted state at pinned revision");
        result_rows+=event.proof.rows;read_ok.push_back(event.time);
    }
    const auto final_graph=verify_final(owner,states.back(),ack);
    // Observe actual overlapping API intervals from the same steady clock,
    // not merely thread count or a simultaneous release barrier. Equal end
    // and start timestamps are not overlap. This is timing evidence of
    // concurrent in-flight calls, not a claim of simultaneous CPU execution.
    const auto overlaps=[](Timing a,Timing b){return a.begin<b.end&&b.begin<a.end;};
    unsigned read_overlap=0,read_write_overlap=0,max_readers=0;
    for(const auto& a:reads)if(!a.busy){
        bool concurrent_read=false,concurrent_write=false;unsigned active=0;
        for(const auto& z:reads)if(!z.busy){
            if(&a!=&z&&overlaps(a.time,z.time))concurrent_read=true;
            if(z.time.begin<=a.time.begin&&a.time.begin<z.time.end)++active;
        }
        for(const auto& z:writes)if(z.done&&!z.busy&&overlaps(a.time,z.time))concurrent_write=true;
        read_overlap+=concurrent_read;read_write_overlap+=concurrent_write;max_readers=std::max(max_readers,active);
    }
    need(!serialized||(!read_overlap&&!read_write_overlap&&max_readers==1),"serialized API intervals overlapped");
    // Preserve refused events as evidence. At most one pin per reader with
    // exactly readers permits, so a read admission refusal is a failed gate.
    // An accepted-write-rate comparison must account for different Busy counts.
    const auto elapsed=ns(wall_start,wall_end);need(elapsed>0,"nonpositive wall clock");
    std::cout<<"SUMMARY mode="<<(serialized?"serialized":"concurrent")<<" workload="<<(mixed?"mixed":"reads")<<" readers="<<readers
        <<" graph_triples="<<graph_size<<" read_attempts="<<read_count<<" read_accepted="<<read_ok.size()<<" read_busy="<<read_refused
        <<" write_attempts="<<(mixed?write_count:0)<<" write_accepted="<<accepted<<" write_busy="<<busy<<" result_rows="<<result_rows<<" elapsed_ns="<<elapsed
        <<" max_readers_in_flight="<<max_readers<<" reads_overlapping_reads="<<read_overlap<<" reads_overlapping_accepted_writes="<<read_write_overlap
        <<" seed_batches="<<seed_revision<<" base_revision="<<seeded.revision<<" final_revision="<<ack.revision<<" final_witness="<<states.back()<<" exact_final_graph=1\n";
    metrics("read_accepted",read_ok);metrics("read_busy",read_busy);metrics("write_accepted",write_ok);metrics("write_busy",write_busy);
    for(unsigned i=0;i<read_count;++i){const auto& e=reads[i];std::cout<<"READ event="<<i<<" thread="<<e.thread<<" type="<<(cases[i].broad?"broad":"selective")<<" status="<<(e.busy?"busy":"accepted")
        <<" revision="<<e.proof.version.revision<<" witness="<<(e.busy?"-":e.proof.witness)<<" rows="<<e.proof.rows<<" queue_ns="<<e.time.queue<<" exec_ns="<<e.time.execution<<" total_ns="<<e.time.total<<" submit_ns="<<e.time.submit<<" begin_ns="<<e.time.begin<<" end_ns="<<e.time.end;
        if(!e.busy)std::cout<<" pin_acquired_ns="<<ns(wall_start,e.proof.pin_acquired)<<" query_end_ns="<<ns(wall_start,e.proof.query_end)<<" pin_release_begin_ns="<<ns(wall_start,e.proof.pin_release_begin)<<" pin_destroy_end_ns="<<ns(wall_start,e.proof.pin_destroy_end);
        std::cout<<'\n';
        if(e.busy)std::cout<<"READ_BUSY event="<<i<<" reason="<<e.refusal<<'\n';}
    if(mixed)for(unsigned i=0;i<write_count;++i){const auto& e=writes[i];std::cout<<"WRITE event="<<i<<" status="<<(e.busy?"busy":"accepted")<<" previous="<<e.previous.revision<<" current="<<e.current.revision
        <<" inserted="<<e.inserted<<" deleted="<<e.deleted<<" queue_ns="<<e.time.queue<<" exec_ns="<<e.time.execution<<" total_ns="<<e.time.total<<" submit_ns="<<e.time.submit<<" begin_ns="<<e.time.begin<<" end_ns="<<e.time.end<<" api_return_ns="<<e.api_return<<'\n';
        if(e.busy)std::cout<<"WRITE_BUSY event="<<i<<" reason="<<e.refusal<<'\n';}
    // Emit the entire checked final lexical graph for a separate independent
    // supervisor oracle, outside the measured interval.
    for(const auto& [a,b,c]:final_graph)std::cout<<"TRIPLE "<<a<<' '<<b<<' '<<c<<'\n';
    need(read_refused==0&&read_ok.size()==read_count&&result_rows==128ULL*chains+128,"read admission/incomplete output gate");
    need(!serialized||!busy,"serialized single writer unexpectedly refused");
    std::cout<<"PASS exact M1 concurrency benchmark workload\n";
}

// No other clients: these diagnostics isolate possible synchronous old
// generation destruction in the writer or the last reader. One sample per
// configuration is attribution evidence, not a percentile benchmark.
void sentinel(const Owner::ReadPin& pin,Version version,std::string_view value){
    need(pin.version()==version&&pin.size()==graph_size,"diagnostic pinned version/size");unsigned seen=0;
    const std::string query="SELECT ?v ?w WHERE { "+std::string(w0)+" "+std::string(state)+" ?v . "+std::string(w1)+" "+std::string(state)+" ?w . }";
    pin.select(query,[&](const triplebit::Store::Row& row){need(++seen==1&&row.size()==2&&row[0]==value&&row[1]==value,"diagnostic exact old/new witnesses");});
    need(seen==1&&pin.version()==version,"diagnostic witness cardinality/version");
}
Version init(Owner& owner){return seed_graph(owner);}
Version publish(Owner& owner,Version old,std::string_view previous,std::string_view next,std::uint64_t& return_ns){
    const auto body=update_body(previous,next);const auto begin=Clock::now();const auto ack=owner.update(body,old);return_ns=ns(begin,Clock::now());
    need(ack.previous==old&&ack.current.epoch==old.epoch&&ack.current.revision==old.revision+1&&ack.changes.inserted==2&&ack.changes.deleted==2,"diagnostic exact publish ACK");return ack.current;
}
void release_case(unsigned retained){
    // Fresh identical graph per case, no reader/writer threads; only explicit
    // old retained pins keep the retired generation alive after return.
    Owner owner({3,3,graph_size,16*1024*1024});const auto v1=init(owner);std::optional<Owner::ReadPin> a,spare;
    if(retained){a.emplace(owner.pin());sentinel(*a,v1,seed_state);}
    if(retained==2){spare.emplace(owner.pin());sentinel(*spare,v1,seed_state);}
    std::uint64_t write_ns=0,release_a=0,release_spare=0;const auto next=event_state(0);
    const auto v2=publish(owner,v1,seed_state,next,write_ns);sentinel(owner.pin(),v2,next);
    if(a){sentinel(*a,v1,seed_state);const auto begin=Clock::now();a.reset();release_a=ns(begin,Clock::now());}
    if(spare){sentinel(*spare,v1,seed_state);const auto begin=Clock::now();spare.reset();release_spare=ns(begin,Clock::now());}
    verify_final(owner,next,v2);
    std::cout<<"RELEASE retained_old_pins="<<retained<<" writer_return_ns="<<write_ns<<" a_release_ns="<<release_a<<" spare_release_ns="<<release_spare<<" base_revision="<<v1.revision<<" final_revision="<<v2.revision<<" exact=1\n";
}
void release_diagnostic(){release_case(1);release_case(2);release_case(0);std::cout<<"PASS exact M1 last-reference diagnostic\n";}
void retention_diagnostic(){
    Owner owner({3,3,graph_size,16*1024*1024});const auto v1=init(owner);std::optional<Owner::ReadPin> a(owner.pin());sentinel(*a,v1,seed_state);
    std::uint64_t write2=0,write3=0,write4=0,release_a=0,refused_ns=0;
    const auto s2=event_state(0),s3=event_state(1),rejected=event_state(2),s4=event_state(3);
    const auto v2=publish(owner,v1,seed_state,s2,write2);auto b=owner.pin();sentinel(b,v2,s2);
    const auto v3=publish(owner,v2,s2,s3,write3);sentinel(*a,v1,seed_state);sentinel(b,v2,s2);sentinel(owner.pin(),v3,s3);
    bool refused=false;const auto rejected_body=update_body(s3,rejected);const auto before=Clock::now();
    try{(void)owner.update(rejected_body,v3);}catch(const Owner::Busy& error){refused_ns=ns(before,Clock::now());refused=std::string_view(error.what())=="memory retained generation limit reached";}
    need(refused&&owner.version()==v3,"cap-three fourth-generation refusal changed revision");sentinel(owner.pin(),v3,s3);
    const auto releasing=Clock::now();a.reset();release_a=ns(releasing,Clock::now());
    // A different unique event, not a retry of the refused request.
    const auto v4=publish(owner,v3,s3,s4,write4);sentinel(b,v2,s2);sentinel(owner.pin(),v4,s4);verify_final(owner,s4,v4);
    std::cout<<"RETENTION v1="<<v1.revision<<" v2="<<v2.revision<<" v3="<<v3.revision<<" v4="<<v4.revision
        <<" write2_return_ns="<<write2<<" write3_return_ns="<<write3<<" busy_return_ns="<<refused_ns<<" dropped_v1_ns="<<release_a<<" fresh_write4_return_ns="<<write4<<" busy=1 exact=1\n";
    std::cout<<"PASS exact M1 retention diagnostic\n";
}
}
int main(int argc,char** argv){
    try{
        // No seed, owner, diagnostics or worker activity before the direct
        // process has received the supervisor's six-byte START admission.
        std::array<char,6> start_word{};
        need(static_cast<bool>(std::cin.read(start_word.data(),start_word.size()))&&
             std::string_view(start_word.data(),start_word.size())=="START\n","expected START");
        std::cout<<"READY m1-concurrency-v1\n"<<std::flush;
        need(static_cast<bool>(std::cout),"READY write failed");
        if(argc==3&&std::string_view(argv[1])=="--diagnostic"){
            const std::string_view d=argv[2];need(d=="last-release"||d=="retention-pressure","unknown diagnostic");
            if(d=="last-release")release_diagnostic();else retention_diagnostic();return 0;
        }
        need(argc==4,"usage: m1_concurrency serialized|concurrent reads|mixed 1|2|4|8");
        const std::string_view mode=argv[1],work=argv[2],count=argv[3];
        need(mode=="serialized"||mode=="concurrent","invalid mode");need(work=="reads"||work=="mixed","invalid workload");
        need(count=="1"||count=="2"||count=="4"||count=="8","invalid reader count");
        benchmark(mode=="serialized",work=="mixed",static_cast<unsigned>(count[0]-'0'));return 0;
    }catch(const std::exception& e){std::cerr<<"M1 benchmark HOLD: "<<e.what()<<'\n';return 1;}
}
