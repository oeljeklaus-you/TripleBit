// Common focused correctness helper for the private COUNT scan diagnostic.
// Reuses the exact-pair replay fixture and validates both ordinary eager/disk
// paths, live WAL suppression and resident direct cursor byte counters.
// Role identity and exact expected decode delta are checked by paired receiver; no timing.
#include <triplebit.hpp>
#include "storage/graph.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cerrno>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <optional>
#include <random>
#include <set>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <system_error>
#include <utility>
#include <vector>
#include <sys/stat.h>

using triplebit::Store;
namespace fs=std::filesystem;
namespace {
constexpr std::size_t workspace=64*1024*1024;
using LexPair=std::pair<std::string,std::string>;
using Rows=std::vector<LexPair>;
void need(bool value,const char* what){if(!value)throw std::runtime_error(what);}
struct Temp {
    fs::path dir;
    Temp(){
        std::random_device random;
        const auto parent=fs::temp_directory_path();
        for(unsigned attempt=0;attempt<32;++attempt){
            const auto name=parent/("triplebit-exact-pair-"+std::to_string(random())+"-"+std::to_string(random()));
            if(::mkdir(name.c_str(),0700)==0){dir=name;return;}
            const int error=errno;
            if(error!=EEXIST)throw std::system_error(error,std::generic_category(),"create test directory");
        }
        throw std::runtime_error("cannot create unique test directory");
    }
    Temp(const Temp&)=delete;
    Temp& operator=(const Temp&)=delete;
    ~Temp(){std::error_code error;fs::remove_all(dir,error);}
};
std::string iri(std::string_view type,unsigned n){return "<urn:pair-replay:"+std::string(type)+":"+std::to_string(n)+">";}
std::string triple(const LexPair& x,const std::string& p){return x.first+" "+p+" "+x.second+" .\n";}
triplebit::Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
std::string bytes(const fs::path& p){
    std::ifstream in(p,std::ios::binary);need(bool(in),"snapshot open");
    return {std::istreambuf_iterator<char>(in),std::istreambuf_iterator<char>()};
}
void write_new(const fs::path& p,const std::string& data){
    need(!fs::exists(p),"new fixture file only");
    std::ofstream out(p,std::ios::binary);out.write(data.data(),data.size());out.close();need(bool(out),"fixture write");
}
std::uint64_t get64(const std::string& data,std::size_t p){
    std::uint64_t v=0;
    for(unsigned i=0;i<8;++i)v|=std::uint64_t(static_cast<unsigned char>(data.at(p+i)))<<(8*i);
    return v;
}
void put(std::string& data,std::size_t p,std::uint64_t v,unsigned width){
    for(unsigned i=0;i<width;++i)data.at(p+i)=static_cast<char>((v>>(8*i))&255U);
}
// Independent scalar IEEE CRC32, not product decoder/checksum.
std::uint32_t crc(std::string_view data){
    std::uint32_t state=0xffffffffU;
    for(unsigned char b:data){
        state^=b;
        for(unsigned i=0;i<8;++i)state=(state>>1)^((state&1U)?0xedb88320U:0U);
    }
    return ~state;
}
void ask(const Store& store,const LexPair& value,const std::string& p,bool truth,const std::string& name){
    const auto q=parse("ASK { "+triple(value,p)+" }");
    need(store.ask(q)==truth,"ordinary ASK oracle mismatch");
    auto result=store.profile(q,[](const auto&){});
    if(result.output_rows!=static_cast<unsigned>(truth))throw std::runtime_error(name+": profile ASK mismatch");
    if(name.starts_with("WAL-")){
        need(result.plan.patterns.size()==1&&result.patterns.size()==1,"WAL ASK actual plan/profile");
        const auto& plan=result.plan.patterns.front();const auto& probe=result.patterns.front().probe;
        if(name.starts_with("WAL-disk-OS-"))
            need(plan.so_chunks==0&&plan.os_chunks>0&&probe.opens==1&&probe.chunks>0,"actual reversed resident-base WAL probe");
        std::cout<<"wal "<<name<<" "<<result.output_rows<<" "<<plan.so_chunks<<" "<<plan.os_chunks<<" "<<probe.opens<<" "<<probe.rows<<" "<<probe.chunks<<" "<<probe.decoded_bytes<<" "<<probe.disk_reads<<" "<<probe.disk_hits<<"\n";
    }
}

using triplebit::Id;
using triplebit::Pair;
using triplebit::detail::Graph;
using triplebit::detail::Triple;
// Exact independent encoded byte count for replay of a verified pair.
// Uses fixture IDs only, not product Block bytes or decoder.
unsigned varint_length(std::uint64_t value){
    unsigned n=1;while(value>=128){value/=128;++n;}return n;
}
std::uint64_t pair_bytes(Pair p){
    auto delta=std::int64_t(p.second)-p.first;
    auto zig=delta<0?2*std::uint64_t(-delta)-1:2*std::uint64_t(delta);
    return varint_length(p.first)+varint_length(zig);
}
void resident_cursor(const Graph& graph,const std::string& predicate,
                     const std::set<LexPair>& reference,const std::string& tag,bool hit_reverse){
    const auto pred=graph.lookup(predicate);need(pred!=0,"fixture fixed predicate");
    std::vector<Pair> so,os;
    for(const auto& [s,o]:reference){
        auto a=graph.lookup(s),b=graph.lookup(o);need(a&&b,"fixture exact dictionary IDs");
        so.emplace_back(a,b);os.emplace_back(b,a);
    }
    std::sort(so.begin(),so.end());std::sort(os.begin(),os.end());
    need(std::adjacent_find(so.begin(),so.end())==so.end()&&
         std::adjacent_find(os.begin(),os.end())==os.end(),"unique fixture pairs");
    const auto degree=[](const std::vector<Pair>& order,Id key){
        return std::count_if(order.begin(),order.end(),[&](Pair p){return p.first==key;});
    };
    const auto run=[&](const std::string& label,Id subject,Id object,bool prefer_object){
        const auto sd=subject?degree(so,subject):0;
        const auto od=object?degree(os,object):0;
        const bool reverse=subject==0&&object==0?prefer_object:
            object!=0&&(subject==0||od<sd);
        const auto& order=reverse?os:so;
        const auto key=reverse?object:subject;
        Rows expected;std::uint64_t extra=0;std::size_t chunks=0;
        // Expected scan blocks from independent sorted-ID range geometry.
        // A fixed bound endpoint can only intersect a block whose key
        // min/max contains it, even if the exact pair is absent.
        for(std::size_t first=0;first<order.size();first+=1024){
            auto last=std::min(first+1024,order.size());
            if((subject&&!sd)||(object&&!od))continue;
            if(key&&!(order[first].first<=key&&key<=order[last-1].first))continue;
            ++chunks;
        }
        for(std::size_t i=0;i<order.size();++i){
            const auto [k,v]=order[i];const auto a=reverse?v:k,b=reverse?k:v;
            if((subject&&a!=subject)||(object&&b!=object))continue;
            expected.emplace_back(graph.term(a),graph.term(b));
            if(subject&&object){
                const auto block=i/1024*1024;
                const auto restart=block+(i-block)/8*8;
                for(auto j=restart;j<=i;++j)extra+=pair_bytes(order[j]);
            }
        }
        Graph::Cursor describe;
        describe.reset(graph,{subject,pred,object},prefer_object);
        const auto plan=std::move(describe).describe();
        need((reverse?plan.so_chunks:plan.os_chunks)==0&&
             (reverse?plan.os_chunks:plan.so_chunks)==chunks,"exact candidate direction/chunks");
        triplebit::QueryProfile::Scan stats{};
        Graph::Cursor cursor;
        cursor.reset(graph,{subject,pred,object},prefer_object,&stats);
        Triple row{};Rows actual;
        while(cursor.next(row)){
            need(row[1]==pred,"exact fixed predicate");
            actual.emplace_back(graph.term(row[0]),graph.term(row[2]));
        }
        need(actual==expected,"exact independent lexical cursor rows and order");
        need(stats.opens==1&&stats.rows==expected.size()&&stats.chunks==chunks&&
             stats.disk_reads==0&&stats.disk_hits==0,"exact resident cursor counts");
        if(subject&&object&&!expected.empty())need(expected.size()==1&&extra>0,"exact pair replay witness");
        else need(extra==0,"no both-bound positive extra");
        std::cout<<"cursor "<<tag<<"-"<<label<<" "<<(reverse?"OS":"SO")<<" "<<stats.rows<<" "<<stats.opens<<" "<<stats.chunks<<" "<<stats.decoded_bytes<<" "<<extra<<"\n";
    };
    run("broad-so",0,0,false);run("broad-os",0,0,true);
    const auto hs=graph.lookup(iri("s",0)),ho=graph.lookup(iri("o",0));
    run("subject",hs,0,false);run("object",0,ho,false);
    const auto& ordered=hit_reverse?os:so;
    const std::array<std::size_t,8> indices{0,7,8,1023,1024,2047,2048,ordered.size()-1};
    for(std::size_t i=0;i<indices.size();++i){
        const auto [k,v]=ordered.at(indices[i]);const auto a=hit_reverse?v:k,b=hit_reverse?k:v;
        const auto sd=degree(so,a),od=degree(os,b);
        need((od<sd)==hit_reverse,"fixture precise pair direction");
        run("hit"+std::to_string(i),a,b,false);
    }
    run("miss",hs,graph.lookup(iri("o",7)),false);
}

void join(const Store& store,const std::string& pred,const std::string& seed,
          const std::set<LexPair>& data,const std::set<LexPair>& seeds,const std::string& name){
    Rows expected;
    for(auto& x:seeds)if(data.contains(x))expected.push_back(x);
    const auto q=parse("SELECT ?s ?o { ?s "+seed+" ?o . ?s "+pred+" ?o . }");
    Rows actual;
    const auto profile=store.profile_join(q,Store::JoinAlgorithm::Indexed,[&](const Store::Row& row){
        need(row.size()==2,"join row width");
        actual.emplace_back(row[0],row[1]);
    });
    std::sort(actual.begin(),actual.end());
    need(actual==expected,"repeated both-bound join exact rows");
    Rows ordinary;
    store.select(q,[&](const Store::Row& row){
        need(row.size()==2,"ordinary join row width");
        ordinary.emplace_back(row[0],row[1]);
    });
    std::sort(ordinary.begin(),ordinary.end());
    need(ordinary==expected,"ordinary both-bound join exact rows");
    need(profile.output_rows==expected.size(),"join profile output mismatch");
    need(profile.plan.first_pattern&&*profile.plan.first_pattern==0,"fixture seed precondition");
    need(profile.plan.strategy==triplebit::QueryPlan::Strategy::IndexedJoin,"fixture indexed join precondition");
    if(profile.patterns.size()!=2||profile.patterns[1].probe.opens<=1)
        throw std::runtime_error(name+": repeated exact probe fixture not exercised");
}
std::uint64_t chunk_first(const std::string& data,std::uint64_t predicate_rows,bool reverse){
    need(data.size()>124,"snapshot too small");
    const auto footer=data.size()-124;
    const auto buckets=get64(data,footer+16+2*16);
    const auto count=get64(data,footer+24+2*16);
    std::optional<std::uint64_t> first;
    for(std::uint64_t i=0;i<count;++i){
        const auto pos=buckets+i*36;
        if(get64(data,pos+8)==predicate_rows){
            need(!first,"fixture target bucket ambiguous");
            first=get64(data,pos+(reverse?24:16));
        }
    }
    need(first.has_value(),"snapshot bucket not found");
    return *first;
}
void crc_controls(const std::string& original,const fs::path& root,
                  const std::string& pred,const LexPair& hit,std::uint64_t count,bool reverse,
                  const std::string& tag){
    const auto first=chunk_first(original,count,reverse);
    const auto chunks=get64(original,original.size()-124+16+3*16);
    const auto total=(count+1023)/1024;
    need(total>1,"distant block fixture precondition");
    const auto damage=[&](std::uint64_t idx,int mode,const fs::path& path){
        auto data=original;
        const auto entry=chunks+idx*52;
        const auto pos=get64(data,entry+16),length=get64(data,entry+24);
        need(pos+length<=data.size()&&length>=6,"fixture block extents");
        if(mode==1)data.at(entry+51)^=1; // invalid descriptor checksum
        else if(mode==0)data.at(pos)^=1; // invalid payload checksum
        else {
            // Valid payload AND descriptor CRC, deliberately invalid codec.
            // First role byte flipped, or overlong six-byte ID of same role.
            if(mode==2)data.at(pos)^=static_cast<char>(0x80U);
            else {
                const auto role=static_cast<unsigned char>(data.at(pos))&0x80U;
                for(unsigned i=0;i<6;++i)data.at(pos+i)=static_cast<char>(role|0x7fU);
            }
            put(data,entry+32,crc(std::string_view(data).substr(pos,length)),8);
            put(data,entry+48,crc(std::string_view(data).substr(entry,48)),4);
        }
        write_new(path,data);
    };
    const auto distant=root/(tag+"-distant.tb");
    damage(first+total-1,0,distant);
    ask(Store::open_disk(distant,workspace),hit,pred,true,tag+"-distant-scope");
    for(int m:{0,1,2,3}){
        const auto bad=root/(tag+"-bad-"+std::to_string(m)+".tb");
        damage(first,m,bad);
        bool refused=false;
        std::string message;
        try{(void)Store::open_disk(bad,workspace).ask(parse("ASK { "+triple(hit,pred)+" }"));}
        catch(const std::runtime_error& ex){
            message=ex.what();
            if(m==0)refused=message.find("disk chunk checksum mismatch")!=std::string::npos;
            else if(m==1)refused=message.find("disk index checksum mismatch")!=std::string::npos;
            else refused=message.find("invalid Triple Matrix ID")!=std::string::npos;
        }
        need(refused,"touched corrupt chunk/descriptor/valid-CRC codec refusal");
    }
}
}
int main(){
    try{
        Temp temp;const auto& root=temp.dir;
        // A one-row SO block has key and delta in one byte each. The
        // exact lower bound examines its one restart anchor and at(0)
        // verifies the selected row: 2 * 2 bytes, not the former 3 * 2.
        {
            std::istringstream input("<urn:s> <urn:p> <urn:o> .\n");
            const auto eager=Store::build(input);const auto path=root/"tiny.tb";
            eager.save(path);const auto disk=Store::open_disk(path,workspace);
            const auto q=parse("ASK { <urn:s> <urn:p> <urn:o> }");
            for(const auto* store:{&eager,&disk}){
                const auto profile=store->profile(q,[](const auto&){});
                need(profile.output_rows==1&&profile.patterns.size()==1,"one-row exact ASK");
                const auto& probe=profile.patterns[0].probe;
                need(probe.opens==1&&probe.rows==1&&probe.chunks==1,"one-row exact scan work");
                need(probe.decoded_bytes==4||probe.decoded_bytes==6,"only two verified decoder work modes");
                std::cout<<"tiny "<<(store==&disk?"disk":"eager")<<" "<<probe.decoded_bytes<<"\n";
                need(probe.disk_reads==static_cast<unsigned>(store==&disk)&&probe.disk_hits==0,"one-row disk read work");
            }
        }
        const std::string pso="<urn:pair-replay:p-so>",pos="<urn:pair-replay:p-os>";
        const std::string qso="<urn:pair-replay:q-so>",qos="<urn:pair-replay:q-os>";
        {
            constexpr unsigned n=2048;
            std::set<LexPair> so,os,seed_so,seed_os;
            std::ostringstream nt;
            // Both selected SO and OS directions; enough rows for distinct
            // multi-block corruption targets, 4096 and 6144 predicate counts.
            for(unsigned i=0;i<n;++i){
                const auto s=iri("s",i),o=iri("o",i),next=iri("o",(i+1)%n);
                for(auto x: {LexPair{s,o},LexPair{s,next}}){so.insert(x);nt<<triple(x,pso);}
            }
            for(unsigned i=0;i<n;++i){
                const auto s=iri("s",i),o=iri("o",i),next=iri("o",(i+1)%n),extra=iri("extra",i);
                for(auto x:{LexPair{s,o},LexPair{s,next},LexPair{s,extra}}){os.insert(x);nt<<triple(x,pos);}
            }
            for(unsigned i=0;i<64;++i){
                const auto s=iri("s",i*31),o=iri("o",(i*31+(i%3==0?7:0))%n);
                LexPair x{s,o};seed_so.insert(x);seed_os.insert(x);nt<<triple(x,qso)<<triple(x,qos);
            }
            need(so.size()==4096&&os.size()==6144&&seed_so.size()==64,"fixture cardinality");
            std::istringstream graph_input(nt.str());
            const auto graph=Graph::build(graph_input);
            resident_cursor(graph,pso,so,"SO",false);
            resident_cursor(graph,pos,os,"OS",true);
        }
        // Under the unchanged 64 KiB per-file cap, retain the full resident
        // fixture above but use a separate compact disk graph. Both distinct
        // buckets still exceed the real 1024-row block size, with positive
        // endpoint degrees even on a miss. SO degrees are balanced; OS
        // subject degree 40 always exceeds object degree at most 32.
        std::set<LexPair> so,os,seed_so,seed_os;
        std::ostringstream nt;
        for(unsigned i=0;i<48;++i){
            const auto s=iri("s",i);
            for(unsigned j=0;j<24;++j){
                const auto off=j==0?0:j+7;
                LexPair x{s,iri("o",(i+off)%48)};
                so.insert(x);nt<<triple(x,pso);
            }
        }
        for(unsigned i=0;i<32;++i){
            const auto s=iri("s",i);
            for(unsigned j=0;j<40;++j){
                const auto off=j==0?0:j+7;
                LexPair x{s,iri("o",(i+off)%64)};
                os.insert(x);nt<<triple(x,pos);
            }
        }
        for(unsigned i=0;i<64;++i){
            const auto s=i%32;
            LexPair x{iri("s",s),iri("o",s+(i<32?0:7))};
            seed_so.insert(x);seed_os.insert(x);nt<<triple(x,qso)<<triple(x,qos);
        }
        need(so.size()==1152&&os.size()==1280&&seed_so.size()==64&&seed_os.size()==64,
             "compact distinct multi-block fixture cardinality");
        std::istringstream input(nt.str());
        const auto eager=Store::build(input);
        const auto path=root/"good.tb";eager.save(path);
        const auto original=bytes(path);
        need(original.size()<65536,"compact snapshot fits unchanged per-file limit");
        const auto pinned=Store::open_disk(path,workspace);
        const LexPair hit{iri("s",0),iri("o",0)};
        const LexPair miss{iri("s",0),iri("o",7)};
        for(const auto& mode:std::array{std::pair{"eager",&eager},std::pair{"disk",&pinned}}){
            const std::string name=mode.first;
            ask(*mode.second,hit,pso,true,name+"-SO-hit");
            ask(*mode.second,hit,pos,true,name+"-OS-hit");
            ask(*mode.second,miss,pso,false,name+"-SO-miss");
            ask(*mode.second,miss,pos,false,name+"-OS-miss");
            join(*mode.second,pso,qso,so,seed_so,name+"-SO-repeat");
            join(*mode.second,pos,qos,os,seed_os,name+"-OS-repeat");
        }
        crc_controls(original,root,pso,hit,so.size(),false,"SO");
        crc_controls(original,root,pos,hit,os.size(),true,"OS");
        need(bytes(path)==original,"read-only good snapshot invariant");
        // A valid live WAL deletion must not make a damaged touched base
        // block acceptable. Corrupt only a dedicated clone after commit.
        const auto overlay_bad=root/"overlay-touched-corrupt.tb";
        write_new(overlay_bad,original);
        {
            std::istringstream d(triple(hit,pso)), i(triple(miss,pso));
            auto c=Store::update_snapshot(overlay_bad,d,i,workspace);
            need(c.deleted==1&&c.inserted==1,"corrupt live fixture WAL delta");
        }
        need(bytes(overlay_bad)==original,"live fixture must retain original base before corruption");
        {
            const auto first=chunk_first(original,so.size(),false);
            const auto chunks=get64(original,original.size()-124+16+3*16);
            const auto position=get64(original,chunks+first*52+16);
            std::fstream file(overlay_bad,std::ios::in|std::ios::out|std::ios::binary);
            need(bool(file),"open dedicated corrupted base");
            file.seekp(static_cast<std::streamoff>(position));
            file.put(static_cast<char>(original.at(position)^1));
            file.close();need(bool(file),"write corrupted base");
        }
        bool live_refused=false;
        try{(void)Store::open_disk(overlay_bad,workspace).ask(parse("ASK { "+triple(hit,pso)+" }"));}
        catch(const std::runtime_error& ex){
            live_refused=std::string_view(ex.what()).find("disk chunk checksum mismatch")!=std::string_view::npos;
        }
        need(live_refused,"live WAL suppression must not bypass touched corrupt base");
        // Both endpoint degrees remain nonzero after deletion. A checked
        // base hit must be suppressed by live WAL; missing base pair in WAL
        // becomes one overlay result. Old pinned immutable view remains exact.
        std::istringstream del(triple(hit,pso)+triple(hit,pos));
        std::istringstream ins(triple(miss,pso)+triple(miss,pos));
        auto change=Store::update_snapshot(path,del,ins,workspace);
        need(change.deleted==2&&change.inserted==2,"live WAL exact delta");
        auto live=Store::open_disk(path,workspace);
        auto live_eager=Store::open(path);
        auto so_now=so;auto os_now=os;so_now.erase(hit);os_now.erase(hit);
        so_now.insert(miss);os_now.insert(miss);
        for(const auto& mode:std::array{std::pair{"WAL-disk",&live},std::pair{"WAL-eager",&live_eager}}){
            const std::string name=mode.first;
            ask(*mode.second,hit,pso,false,name+"-SO-deleted");
            ask(*mode.second,hit,pos,false,name+"-OS-deleted");
            ask(*mode.second,miss,pso,true,name+"-SO-inserted");
            ask(*mode.second,miss,pos,true,name+"-OS-inserted");
            join(*mode.second,pso,qso,so_now,seed_so,name+"-SO-repeat");
            join(*mode.second,pos,qos,os_now,seed_os,name+"-OS-repeat");
        }
        ask(pinned,hit,pso,true,"old-pin-SO-hit");
        ask(pinned,hit,pos,true,"old-pin-OS-hit");
        ask(pinned,miss,pso,false,"old-pin-SO-miss");
        ask(pinned,miss,pos,false,"old-pin-OS-miss");
        // Callback cancellation must not emit a second row through a reused cursor.
        std::stop_source stop;unsigned count=0;bool cancelled=false;
        try{live.select_parallel(parse("SELECT ?s ?o { ?s "+qso+" ?o . ?s "+pso+" ?o }"),
            [&](const auto&){++count;stop.request_stop();},1,stop.get_token());}
        catch(const std::runtime_error& ex){cancelled=std::string_view(ex.what())=="query cancelled";}
        need(cancelled&&count==1,"callback cancellation");
        // Checkpoint round trip: old view, live logical rows and reopened state.
        Store::checkpoint(path,workspace);
        need(fs::file_size(path)<65536,"compact checkpoint fits unchanged per-file limit");
        auto reopened=Store::open_disk(path,workspace);
        ask(reopened,hit,pso,false,"checkpoint-SO-deleted");
        ask(reopened,miss,pos,true,"checkpoint-OS-inserted");
        join(reopened,pso,qso,so_now,seed_so,"checkpoint-SO-repeat");
        join(reopened,pos,qos,os_now,seed_os,"checkpoint-OS-repeat");
        ask(pinned,hit,pso,true,"checkpoint-old-pin-SO-hit");
        std::cout<<"Exact pair replay: counters, repeated probes, WAL, CRC, cancellation and checkpoint passed\n";
        return 0;
    }catch(const std::exception& ex){std::cerr<<"pair replay failed: "<<ex.what()<<'\n';return 1;}
}
