#include <triplebit.hpp>
#include "cli/worker_deadline.hpp"
#include <array>
#include <charconv>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <system_error>

using triplebit::Store;
using triplebit::Query;
using Scan=triplebit::QueryProfile::Scan;
constexpr std::size_t max_request=4096,max_response=2*1024*1024;
void need(bool b,const char* m){if(!b)throw std::runtime_error(m);}
std::string header(){
    std::string h;
    for(;;){
        int c=std::cin.get();
        if(c==EOF){need(h.empty()&&std::cin.eof(),"truncated header");return h;}
        if(c=='\n')return h;
        need(c>=32&&c<=126&&h.size()<80,"invalid header");
        h.push_back(static_cast<char>(c));
    }
}
std::size_t number(std::string_view x){
    std::size_t n=0;auto r=std::from_chars(x.data(),x.data()+x.size(),n);
    need(r.ec==std::errc{}&&r.ptr==x.data()+x.size()&&n>0&&n<=max_request,"length");
    return n;
}
Scan scans(const triplebit::QueryProfile& q){
    Scan s=q.algebra.scans;
    for(const auto& pat:q.patterns)
        for(const auto* a:{&pat.probe,&pat.reduction,&pat.merge,&pat.parallel}){
            s.opens+=a->opens;s.rows+=a->rows;s.chunks+=a->chunks;
            s.disk_reads+=a->disk_reads;s.disk_hits+=a->disk_hits;s.decoded_bytes+=a->decoded_bytes;
        }
    return s;
}
void emit(std::string_view kind,std::size_t seq,std::size_t n,const std::string& out,const Scan& s){
    std::cout<<kind<<' '<<seq<<' '<<n<<' '<<out.size()<<' '<<s.opens<<' '<<s.rows<<' '<<s.chunks
             <<' '<<s.disk_reads<<' '<<s.disk_hits<<' '<<s.decoded_bytes<<'\n';
    std::cout.write(out.data(),static_cast<std::streamsize>(out.size()));std::cout.flush();
    need(bool(std::cout),"response write failed");
}
int main(int argc,char** argv){
    try{
        if(argc==4&&std::string_view(argv[1])=="build"){
            need(!std::filesystem::exists(argv[3]),"new snapshot required");
            std::ifstream f(argv[2],std::ios::binary);need(bool(f),"input file");
            auto st=Store::build(f);st.save(argv[3]);
            std::cout<<"BUILT "<<st.size()<<'\n';return 0;
        }
        need(argc==3,"expected eager|disk snapshot");
        const std::string_view mode=argv[1];
        need(mode=="eager"||mode=="disk","invalid mode");
        const auto st=mode=="eager"?Store::open(argv[2]):Store::open_disk(argv[2],8*1024*1024);
        triplebit::detail::WorkerDeadline timer;
        std::cout<<"READY "<<mode<<' '<<st.size()<<'\n'<<std::flush;
        std::size_t seq=0;bool quit=false;
        for(;;){
            const auto h=header();
            if(h=="X"){quit=true;break;}
            need(!h.empty()&&h.size()>2&&(h[0]=='Q'||h[0]=='P')&&h[1]==' ',"invalid command");
            const auto n=number(std::string_view(h).substr(2));
            std::string text(n,'\0');need(bool(std::cin.read(text.data(),static_cast<std::streamsize>(n))),"short request");
            std::string out;std::size_t rows=0;Scan counters;
            try{
                timer.run(std::chrono::milliseconds(5000),[&](std::stop_token stop){
                    std::istringstream input(text);const auto q=triplebit::parse_query(input);
                    need(q.form==Query::Form::Select||q.form==Query::Form::Ask,"read query only");
                    const bool ask=q.form==Query::Form::Ask;
                    auto row=[&](const Store::Row& r){
                        need(!ask,"ASK emitted row");
                        for(std::size_t i=0;i<r.size();++i){
                            need(r[i].find_first_of("\t\r\n")==std::string_view::npos,"unsafe fixture row");
                            need(out.size()+r[i].size()+1<=max_response,"response bound");
                            if(i)out.push_back('\t');out.append(r[i]);
                        }
                        need(out.size()+1<=max_response,"response bound");out.push_back('\n');++rows;
                    };
                    if(h[0]=='P'){
                        const auto pr=st.profile_runtime(q,row,1,stop);
                        counters=scans(pr);
                        if(ask){need(pr.output_rows<=1,"ASK accounting");out=pr.output_rows?"TRUE\n":"FALSE\n";rows=1;}
                        else need(pr.output_rows==rows,"profile accounting");
                    }else if(ask){
                        out=st.ask_parallel(q,1,stop)?"TRUE\n":"FALSE\n";rows=1;
                    }else st.select_parallel(q,row,1,stop);
                    if(stop.stop_requested())throw std::runtime_error("query timed out");
                });
            }catch(const std::exception& e){
                const auto timeout=std::string_view(e.what())=="query timed out";
                std::cout<<"ERROR "<<seq<<' '<<(timeout?"TIMEOUT":"QUERY")<<'\n'<<std::flush;
                throw;
            }
            emit(h[0]=='P'?"PROFILE":"OK",seq++,rows,out,counters);
        }
        need(quit&&std::cin.peek()==EOF,"X must be followed by EOF");
        std::cout<<"END "<<seq<<'\n'<<std::flush;
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
