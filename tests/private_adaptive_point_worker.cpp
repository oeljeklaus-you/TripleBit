// Private sequential owner worker for matched A0 artifact. No timing hooks.
#include "storage/memory_generation.hpp"
#include "cli/worker_deadline.hpp"
#include <charconv>
#include <chrono>
#include <iostream>
#include <string>
#include <string_view>
#include <stdexcept>

using triplebit::experimental::MemoryGenerationOwner;
using triplebit::Store;
namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    static std::string diagnostic(const MemoryGenerationOwner& owner){
#if defined(TRIPLEBIT_PRIVATE_ADAPTIVE_POINT_INDEX) && TRIPLEBIT_PRIVATE_ADAPTIVE_POINT_INDEX
        const auto g=owner.current_.load();const auto& s=g->adaptive;const auto& c=s.counters;
        // The worker is sequential; diagnostic only after prior command ended.
        return "ON "+std::to_string(s.window)+" "+std::to_string(s.pending.predicate)+" "+
            std::to_string(s.index?s.index->predicate:0)+" "+std::to_string(c.builds)+" "+
            std::to_string(c.build_failures)+" "+std::to_string(c.build_rows)+" "+
            std::to_string(c.build_bytes)+" "+std::to_string(c.evictions)+" "+
            std::to_string(c.hits)+" "+std::to_string(c.misses)+" "+std::to_string(c.unknown)+" "+
            std::to_string(c.probes)+" "+std::to_string(c.sampled)+" "+std::to_string(c.sampled_bytes)+" "+
            std::to_string(s.budget->tables.load())+"\n";
#else
        (void)owner;return "OFF 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n";
#endif
    }
};
}
constexpr std::size_t max_request=8192,max_result=2*1024*1024;
void need(bool b,const char* s){if(!b)throw std::runtime_error(s);}
std::string header(){
    std::string h;
    for(;;){
        int c=std::cin.get();if(c==EOF){need(h.empty()&&std::cin.eof(),"truncated header");return h;}
        if(c=='\n')return h;
        need(c>=32&&c<=126&&h.size()<80,"header cap");h.push_back(static_cast<char>(c));
    }
}
std::size_t length(std::string_view s){
    std::size_t n=0;auto r=std::from_chars(s.data(),s.data()+s.size(),n);
    need(r.ec==std::errc{}&&r.ptr==s.data()+s.size()&&n>0&&n<=max_request,"frame length");return n;
}
void output(std::string_view kind,std::uint64_t seq,std::uint64_t version,std::size_t rows,const std::string& body){
    std::cout<<"OK "<<kind<<' '<<seq<<' '<<version<<' '<<rows<<' '<<body.size()<<'\n';
    std::cout.write(body.data(),static_cast<std::streamsize>(body.size()));std::cout.flush();
    need(bool(std::cout),"response write");
}
int main(){
    try{
        MemoryGenerationOwner owner(MemoryGenerationOwner::Limits{});
        triplebit::detail::WorkerDeadline timer;
        auto v=owner.version();
        std::cout<<"READY a0-v1 "<<v.epoch[0]<<'-'<<v.epoch[1]<<'-'<<v.epoch[2]<<'-'<<v.epoch[3]<<' '<<v.revision<<'\n'<<std::flush;
        std::uint64_t seq=0;
        for(;;){
            const auto h=header();
            if(h=="X"){need(std::cin.peek()==EOF,"X then EOF");std::cout<<"END "<<seq<<' '<<owner.version().revision<<'\n'<<std::flush;return 0;}
            if(h=="D"){output("D",seq++,owner.version().revision,1,triplebit::experimental::MemoryGenerationTestAccess::diagnostic(owner));continue;}
            need(h.size()>2&&(h[0]=='Q'||h[0]=='U'||h[0]=='A')&&h[1]==' ',"invalid command");
            std::string request(length(std::string_view(h).substr(2)),'\0');
            need(bool(std::cin.read(request.data(),static_cast<std::streamsize>(request.size()))),"truncated request");
            std::string result;std::size_t rows=0;
            try {
                timer.run(std::chrono::milliseconds(5000),[&](std::stop_token stop){
                    if(h[0]=='U'){
                        const auto c=owner.update(request,owner.version(),stop);
                        result=std::to_string(c.changes.inserted)+" "+std::to_string(c.changes.deleted)+"\n";rows=1;
                    }else{
                        auto pin=owner.pin(stop);
                        if(h[0]=='A'){result=pin.ask(request,stop)?"TRUE\n":"FALSE\n";rows=1;}
                        else pin.select(request,[&](const Store::Row& row){
                            for(std::size_t i=0;i<row.size();++i){
                                need(row[i].find_first_of("\t\r\n")==std::string_view::npos,"fixture row");
                                need(result.size()+row[i].size()+1<=max_result,"result cap");
                                if(i)result.push_back('\t');result.append(row[i]);
                            }
                            need(result.size()+1<=max_result,"result cap");result.push_back('\n');++rows;
                        },stop);
                        if(stop.stop_requested())throw std::runtime_error("query timed out");
                    }
                });
            }catch(const std::exception& e){
                std::cout<<"ERROR "<<seq<<' '<<(std::string_view(e.what())=="query timed out"?"TIMEOUT":"QUERY")<<'\n'<<std::flush;
                throw;
            }
            output(std::string_view(h).substr(0,1),seq++,owner.version().revision,rows,result);
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
