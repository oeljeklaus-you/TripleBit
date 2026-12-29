#pragma once
// Linux validation-only, opt-in diagnostics; no product use in ordinary builds.
#if !defined(TRIPLEBIT_PRIVATE_W0_WARM_DIAG) || !TRIPLEBIT_PRIVATE_W0_WARM_DIAG
#error "warm diagnostic header must not enter ordinary builds"
#endif
#ifndef __linux__
#error "warm diagnostic is Linux-only"
#endif
#include <array>
#include <cstdint>
#include <cstddef>
#include <cstring>
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>

namespace triplebit::experimental::warm_diag {
enum class Phase : unsigned {
    Outside, OwnerAdmission, OwnerStream, ParseUpdates, ValidateUpdates,
    GraphCopy, ApplyUpdates, RebuildPostings, GenerationAllocate,
    BeforePublish, Published, Count
};
inline constexpr unsigned phase_count=static_cast<unsigned>(Phase::Count);
inline constexpr const char* names[phase_count]{
    "outside","owner_admission","owner_stream","parse_updates","validate_updates",
    "graph_copy","apply_updates","rebuild_postings","generation_allocate","before_publish","published"
};
struct Status { bool valid=false; std::uint64_t size=0,peak=0,rss=0; }; // KiB
inline bool number(const char*& p,const char* end,unsigned base,std::uint64_t& n) noexcept {
    n=0;const char* start=p;
    while(p<end){
        unsigned d=unsigned(*p-'0');
        if(d>9) { if(*p<'a'||*p>'f')break;d=unsigned(*p-'a'+10); }
        if(d>=base)break;
        if(n>(UINT64_MAX-d)/base)return false;
        n=n*base+d;++p;
    }
    return p!=start;
}
inline bool space(char c) noexcept{return c==' '||c=='\t';}
inline Status status() noexcept {
    Status s{};
    const int fd=::open("/proc/self/status",O_RDONLY|O_CLOEXEC);
    if(fd<0)return s;
    char buf[8192];std::size_t used=0;bool done=false;
    while(used<sizeof buf){
        const auto k=::read(fd,buf+used,sizeof buf-used);
        if(k<0){if(errno==EINTR)continue;break;}
        if(!k){done=true;break;}
        used+=std::size_t(k);
    }
    ::close(fd);
    if(!done)return s;
    unsigned seen=0;
    for(const char* p=buf;p<buf+used;){
        const auto* e=static_cast<const char*>(std::memchr(p,'\n',std::size_t(buf+used-p)));
        if(!e)return {};
        for(unsigned i=0;i<3;++i){
            const char* key=i==0?"VmSize:":i==1?"VmPeak:":"VmRSS:";
            const auto k=std::strlen(key);
            if(std::size_t(e-p)<k||std::memcmp(p,key,k))continue;
            const char* q=p+k;while(q<e&&space(*q))++q;
            std::uint64_t n=0;if(!number(q,e,10,n))return {};
            while(q<e&&space(*q))++q;
            if(e-q!=2||std::memcmp(q,"kB",2)||seen&(1u<<i))return {};
            (i==0?s.size:i==1?s.peak:s.rss)=n;seen|=1u<<i;
        }
        p=e+1;
    }
    s.valid=seen==7&&s.size>0&&s.peak>=s.size&&s.rss<=s.peak;
    return s;
}
struct Probe {
    Phase current=Phase::Outside;
    bool sample_first=false;
    std::array<Status,phase_count> first{};
    std::array<bool,phase_count> visited{};
    void begin(bool enable) noexcept {current=Phase::Outside;sample_first=enable;}
};
inline thread_local Probe* active=nullptr;
inline void mark(Phase p) noexcept {
    if(auto* a=active){
        a->current=p;
        const auto i=static_cast<unsigned>(p);
        if(a->sample_first&&!a->visited[i]){a->visited[i]=true;a->first[i]=status();}
    }
}
// No raw addresses or mapping paths are recorded. The stack span is the
// single mapping containing the worker's known live local address.
struct Maps {
    bool valid=false;unsigned lines=0;
    std::uint64_t bytes=0,anon_none=0,anon_rw=0,largest_none=0;
    std::array<std::uint64_t,4> stack_spans{};
};
inline bool map_line(Maps& m,const char* line,const char* end,
                     const std::array<std::uintptr_t,4>& anchors) noexcept {
    const char* p=line;std::uint64_t lo=0,hi=0,inode=0;
    if(!number(p,end,16,lo)||p==end||*p++!='-'||!number(p,end,16,hi)||hi<=lo)return false;
    while(p<end&&space(*p))++p;
    if(end-p<5)return false;
    const bool none=p[0]=='-'&&p[1]=='-'&&p[2]=='-';
    const bool rw=p[0]=='r'&&p[1]=='w';
    p+=4;
    // Skip offset and device, then parse the inode.
    for(unsigned i=0;i<2;++i){
        while(p<end&&space(*p))++p;
        const char* start=p;while(p<end&&!space(*p))++p;
        if(start==p)return false;
    }
    while(p<end&&space(*p))++p;
    if(!number(p,end,10,inode))return false;
    const auto span=hi-lo;
    if(UINT64_MAX-m.bytes<span||m.lines==4096)return false;
    m.bytes+=span;++m.lines;
    if(!inode){
        if(none){m.anon_none+=span;if(span>m.largest_none)m.largest_none=span;}
        if(rw)m.anon_rw+=span;
    }
    for(unsigned w=0;w<anchors.size();++w){
        if(anchors[w]&&lo<=anchors[w]&&anchors[w]<hi){
            if(m.stack_spans[w])return false;
            m.stack_spans[w]=span;
        }
    }
    return true;
}
inline Maps maps(const std::array<std::uintptr_t,4>& anchors) noexcept {
    Maps m{};
    const int fd=::open("/proc/self/maps",O_RDONLY|O_CLOEXEC);
    if(fd<0)return m;
    char buf[4096],line[1024];std::size_t used=0,total=0;bool ok=true,done=false;
    while(ok && total<2*1024*1024){
        const auto k=::read(fd,buf,sizeof buf);
        if(k<0){if(errno==EINTR)continue;ok=false;break;}
        if(!k){done=true;break;}
        total+=std::size_t(k);
        for(ssize_t i=0;i<k&&ok;++i){
            if(buf[i]=='\n'){
                ok=map_line(m,line,line+used,anchors);used=0;
            }else if(used==sizeof line)ok=false;
            else line[used++]=buf[i];
        }
    }
    ::close(fd);
    m.valid=ok&&done&&!used&&m.lines>0&&total<=2*1024*1024;
    return m;
}
} // namespace triplebit::experimental::warm_diag
