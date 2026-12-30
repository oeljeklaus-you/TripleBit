// Ordinary fixed-predicate probes must preserve exact bags and checked scope
// when a reused immutable cursor's previously decoded chunk contains the key.
#include <triplebit.hpp>
#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include <stop_token>
#include <stdlib.h>
#include <unistd.h>

using triplebit::Store;
using Rows=std::vector<std::vector<std::string>>;

namespace {
void require(bool ok,const char* message){if(!ok)throw std::runtime_error(message);}
struct Temp {
    std::filesystem::path dir;
    Temp(){
        auto name=(std::filesystem::temp_directory_path()/"triplebit-cursor-probe-XXXXXX").string();
        if(!::mkdtemp(name.data()))throw std::runtime_error("mkdtemp");
        dir=name;
    }
    ~Temp(){std::error_code error;std::filesystem::remove_all(dir,error);}
};
triplebit::Query parse(const std::string& text){std::istringstream in(text);return triplebit::parse_query(in);}
Rows rows(const Store& store,const triplebit::Query& query){
    Rows result;store.select(query,[&](const Store::Row& row){result.emplace_back(row.begin(),row.end());});
    return result;
}
std::string read(const std::filesystem::path& path){
    std::ifstream input(path,std::ios::binary);
    require(static_cast<bool>(input),"snapshot read");
    return {std::istreambuf_iterator<char>(input),std::istreambuf_iterator<char>()};
}
void write(const std::filesystem::path& path,const std::string& bytes){
    std::ofstream out(path,std::ios::binary);
    out.write(bytes.data(),bytes.size());out.close();require(static_cast<bool>(out),"snapshot write");
}
std::string iri(const char* type,unsigned i){return "<urn:"+std::string(type)+":"+std::to_string(i)+">";}
void test(bool incoming,const std::filesystem::path& path){
    constexpr std::size_t memory=8*1024*1024;
    constexpr unsigned seeds=800,targets=8192;
    std::ostringstream data;
    Rows expected;
    unsigned target_rows=0;
    for(unsigned i=0;i<targets;++i){
        if(i<seeds&&i%7==0)continue;
        const auto key=iri("key",i);
        for(unsigned j=0;j<(i==1?1300U:1U);++j){
            const auto value=iri("value", i==1?targets+j:i);
            const auto triple=(incoming?value:key)+" <urn:target> "+(incoming?key:value)+" .\n";
            data<<triple;
            if(i==2)data<<triple; // identical RDF input is one triple
            ++target_rows;
            if(i<seeds)for(unsigned k=0;k<(i%5==0?2U:1U);++k)
                expected.push_back({key,value,iri("flag",k)});
        }
    }
    for(unsigned i=0;i<seeds;++i){
        auto key=iri("key",i);
        data<<(incoming?"<urn:hub>":key)<<" <urn:seed> "
            <<(incoming?key:"<urn:hub>")<<" .\n";
        for(unsigned k=0;k<(i%5==0?2U:1U);++k)
            data<<key<<" <urn:flag> "<<iri("flag",k)<<" .\n";
    }
    std::istringstream in(data.str());auto eager=Store::build(in);eager.save(path);
    auto disk=Store::open_disk(path,memory);
    const std::string seed=incoming?"<urn:hub> <urn:seed> ?k":"?k <urn:seed> <urn:hub>";
    const std::string target=incoming?"?v <urn:target> ?k":"?k <urn:target> ?v";
    const auto group=seed+" . "+target+" . ?k <urn:flag> ?flag";
    const auto query=parse("SELECT ?k ?v ?flag { "+group+" } ORDER BY ?k ?v ?flag");
    const auto iri_order=[](const auto& a,const auto& b){
        for(unsigned i=0;i<a.size();++i){
            const auto x=std::string_view(a[i]).substr(1,a[i].size()-2);
            const auto y=std::string_view(b[i]).substr(1,b[i].size()-2);
            if(x!=y)return x<y;
        }
        return false;
    };
    std::sort(expected.begin(),expected.end(),iri_order);
    require(expected.size()>1700,"fixture has cross-chunk repeated key and multi-valued control");
    for(const auto* store:{&eager,&disk}){
        const auto actual=rows(*store,query);
        if(actual!=expected){
            std::cerr<<"actual "<<actual.size()<<" expected "<<expected.size()<<"\n";
            for(std::size_t i=0;i<std::min(actual.size(),expected.size());++i)if(actual[i]!=expected[i]){
                std::cerr<<"first mismatch "<<i<<" "<<actual[i][0]<<" "<<actual[i][1]<<" "<<actual[i][2]<<" vs "<<expected[i][0]<<" "<<expected[i][1]<<" "<<expected[i][2]<<"\n";break;
            }
            require(false,"eager/disk exact oracle");
        }
    }
    const auto slice=parse("SELECT ?k ?v ?flag { "+group+" } ORDER BY ?k ?v ?flag LIMIT 19 OFFSET 1020");
    require(rows(disk,slice)==Rows(expected.begin()+1020,expected.begin()+1039),"ordered LIMIT/OFFSET oracle");
    require(disk.ask(parse("ASK { "+group+" }")),"early ASK");
    std::stop_source stop;unsigned emitted=0;bool cancelled=false;
    try{disk.select_parallel(parse("SELECT ?k ?v ?flag { "+group+" }"),[&](const Store::Row&){++emitted;stop.request_stop();},1,stop.get_token());}
    catch(const std::runtime_error& error){cancelled=std::string_view(error.what())=="query cancelled";}
    require(cancelled&&emitted==1,"cancellation before second row");

    // A fresh reader must still check touched chunk payload and metadata.
    // A far-away unused chunk is outside this query's selected payloads.
    const auto original=read(path);const auto damaged=path.string()+".damaged";
    const auto u64=[&](std::size_t pos){
        std::uint64_t value=0;for(unsigned i=0;i<8;++i)value|=std::uint64_t(static_cast<unsigned char>(original.at(pos+i)))<<(8*i);
        return value;
    };
    const auto footer=original.size()-124;
    const auto buckets=u64(footer+16+2*16),count=u64(footer+24+2*16),chunks=u64(footer+16+3*16);
    std::optional<std::uint64_t> first;
    for(std::uint64_t i=0;i<count;++i){
        const auto pos=buckets+i*36;
        if(u64(pos+8)==target_rows)first=u64(pos+(incoming?24:16));
    }
    require(first.has_value(),"locate unique target bucket");
    const auto corrupt=[&](std::uint64_t idx,bool descriptor){
        auto bytes=original;auto pos=chunks+idx*52;
        if(descriptor)bytes.at(pos+51)^=1;else bytes.at(u64(pos+16))^=1;
        write(damaged,bytes);
    };
    const auto total_chunks=(target_rows+1023)/1024;
    corrupt(*first+total_chunks-1,false);
    require(rows(Store::open_disk(damaged,memory),query)==expected,"untouched distant payload stays scoped");
    // Eager publication also refuses a damaged payload before any resident seek.
    corrupt(*first,false);
    bool eager_rejected=false;
    try{(void)Store::open(damaged);}catch(const std::runtime_error&){eager_rejected=true;}
    require(eager_rejected,"corrupt eager snapshot refused before resident publication");
    for(bool descriptor:{false,true}){
        corrupt(*first,descriptor);bool failure=false;
        try{(void)rows(Store::open_disk(damaged,memory),query);}
        catch(const std::runtime_error& error){
            failure=std::string_view(error.what()).find(descriptor?"disk index checksum mismatch":"disk chunk checksum mismatch")!=std::string_view::npos;
        }
        require(failure,"touched chunk/descriptor corruption refusal");
    }
    auto fresh_key=iri("key",0);const std::string fresh_value="<urn:new-value>";
    auto insert=(incoming?std::string(fresh_value):fresh_key)+" <urn:target> "+(incoming?fresh_key:std::string(fresh_value))+" .\n";
    auto writer=Store::begin_disk(path,memory);std::istringstream changes(insert);writer.apply(changes,Store::Edit::Insert);writer.commit();
    auto current=Store::open_disk(path,memory);auto later=expected;
    later.push_back({fresh_key,fresh_value,iri("flag",0)});later.push_back({fresh_key,fresh_value,iri("flag",1)});std::sort(later.begin(),later.end(),iri_order);
    require(rows(disk,query)==expected,"old pinned view unchanged");
    require(rows(current,query)==later&&rows(Store::open(path),query)==later,"live WAL exact fallback");
    Store::checkpoint(path,memory);
    require(rows(Store::open_disk(path,memory),query)==later,"checkpoint exact reopen");
}
}
int main(){Temp temp;test(false,temp.dir/"subject.tb");test(true,temp.dir/"object.tb");
    std::cout<<"Ordinary checked cursor: exact SO/OS, missing and boundary keys, repeated bag, CRC, cancellation, WAL and checkpoint passed\n";
}
