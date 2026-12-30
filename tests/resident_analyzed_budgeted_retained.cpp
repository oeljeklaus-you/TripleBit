// Isolated source-pinned retained-RSS measurement helper. Build wall is diagnostic only.
// Never run as an ordinary test. Only the reviewed owned prework guard may admit main.
#include <triplebit.hpp>
#include <array>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <stdexcept>
#include <streambuf>
#include <string>
#include <string_view>
#include <unistd.h>

#if defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_EXPERIMENTAL_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_EXPERIMENTAL_AGGREGATE_PRODUCER) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY) || defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_TEST_PHYSICAL_ORDERED_PAIR) || defined(TRIPLEBIT_TEST_PHYSICAL_BASIC_ROOT) || defined(TRIPLEBIT_AGGREGATE_PRODUCER_WORK_COUNTERS)
#error exact default nohook stack only
#endif

namespace {
using triplebit::Query;
using triplebit::Store;
constexpr unsigned n = 65536;
constexpr unsigned budget = 256;
constexpr unsigned minimum = 1;
struct Shape { unsigned predicates, rows; };
constexpr std::array<Shape,3> shapes{{{4,16384},{256,256},{4096,16}}};
constexpr std::string_view ready="B1_WORKLOAD_READY_V1\n";
static_assert(n % 8 == 0);
static_assert(shapes[0].predicates*shapes[0].rows==n &&
              shapes[1].predicates*shapes[1].rows==n &&
              shapes[2].predicates*shapes[2].rows==n);
void need(bool ok, const char* msg) { if (!ok) throw std::runtime_error(msg); }

// Must be the first operation in main, before reading selectors or creating a fixture.
bool barrier() noexcept {
    unsigned char grant=0,extra=0;
    ssize_t got;
    do { got=::read(STDIN_FILENO,&grant,0); } while (got<0 && errno==EINTR);
    if (got!=0) return false;
    do { got=::write(STDOUT_FILENO,ready.data(),ready.size()); } while (got<0 && errno==EINTR);
    if (got!=static_cast<ssize_t>(ready.size())) return false;
    do { got=::read(STDIN_FILENO,&grant,1); } while (got<0 && errno==EINTR);
    if (got!=1 || grant!='G') return false;
    do { got=::read(STDIN_FILENO,&extra,1); } while (got<0 && errno==EINTR);
    return got==0;
}

class Input final:public std::streambuf {
    Shape shape_;
    std::array<char,128> line_{};
    unsigned generated_=0;
public:
    explicit Input(Shape shape):shape_(shape) {}
    unsigned generated() const noexcept { return generated_; }
protected:
    int_type underflow() override {
        if (gptr() && gptr()<egptr()) return traits_type::to_int_type(*gptr());
        if (generated_==n+shape_.predicates) return traits_type::eof();
        // Exactly two copies of row0, then rows1...R-1 for each predicate.
        const unsigned p=generated_/(shape_.rows+1);
        const unsigned offset=generated_%(shape_.rows+1);
        const unsigned r=offset==0?0:offset-1;
        need(p<shape_.predicates && r<shape_.rows,"fixture bound");
        char* cur=line_.data();
        char* const end=cur+line_.size();
        const auto put=[&](std::string_view s) {
            need(s.size()<=static_cast<std::size_t>(end-cur),"fixed input line overflow");
            for (char c:s) *cur++=c;
        };
        const auto num=[&](unsigned value) {
            const auto z=std::to_chars(cur,end,value);
            need(z.ec==std::errc{},"fixed decimal formatting");cur=z.ptr;
        };
        put("<urn:ra:s:");num(r/8);put("> <urn:ra:p:");num(p);
        put("> <urn:ra:o:");num(r%8);put("> .\n");
        ++generated_;
        setg(line_.data(),line_.data(),cur);
        return traits_type::to_int_type(*gptr());
    }
};

unsigned identifier(std::string_view text, std::string_view prefix, unsigned bound) {
    need(text.starts_with(prefix)&&text.ends_with('>'),"exact RDF lexical term");
    text.remove_prefix(prefix.size());text.remove_suffix(1);
    need(!text.empty()&&(text.size()==1||text[0]!='0'),"canonical decimal IRI");
    unsigned v=0;
    const auto got=std::from_chars(text.data(),text.data()+text.size(),v);
    need(got.ec==std::errc{}&&got.ptr==text.data()+text.size()&&v<bound,"exact RDF identifier bound");
    return v;
}

Query all_query() {
    Query q;
    q.projection={"s","p","o"};
    q.patterns.push_back({{true,"s"},{true,"p"},{true,"o"}});
    return q;
}
Query predicate_query() {
    Query q;
    q.projection={"s","o"};
    q.patterns.push_back({{true,"s"},{false,"<urn:ra:p:0>"},{true,"o"}});
    return q;
}
struct Witness {
    std::uint64_t seen=0, digest=0, checked_predicates=0, so_chunks=0, os_chunks=0,
                  stats=0, subject_distinct=0, subject_peak=0, object_distinct=0, object_peak=0;
};

Witness verify(const Store& store,Shape shape,unsigned selected) {
    need(store.size()==n,"exact distinct graph size");
    Witness w;
    // Exact, not probabilistic: each permissible triple maps bijectively to a bit.
    std::array<unsigned char,n/8> bits{};
    store.select(all_query(),[&](const Store::Row& row) {
        need(row.size()==3,"exact RDF projection");
        const unsigned s=identifier(row[0],"<urn:ra:s:",shape.rows/8);
        const unsigned p=identifier(row[1],"<urn:ra:p:",shape.predicates);
        const unsigned o=identifier(row[2],"<urn:ra:o:",8);
        const unsigned i=p*shape.rows+8*s+o;
        need(i<n,"exact RDF index bound");
        const auto mask=static_cast<unsigned char>(1u<<(i%8));
        need((bits[i/8]&mask)==0,"duplicate exact RDF row");
        bits[i/8]|=mask;
        ++w.seen;
    });
    need(w.seen==n,"exact emitted cardinality");
    w.digest=14695981039346656037ULL;
    for (unsigned char b:bits) {
        need(b==0xff,"missing exact RDF row");
        w.digest=(w.digest^b)*1099511628211ULL;
    }
    auto q=predicate_query();
    const unsigned chunks=(shape.rows+1023)/1024;
    for (unsigned p=0;p<shape.predicates;++p) {
        q.patterns[0].predicate.text="<urn:ra:p:"+std::to_string(p)+">";
        const auto plan=store.explain(q,1);
        need(plan.workers==1 && plan.patterns.size()==1 &&
             plan.strategy==triplebit::QueryPlan::Strategy::SerialScan,
             "public single-predicate plan route");
        const auto& x=plan.patterns.front();
        need(x.estimated_rows==shape.rows&&x.so_chunks==chunks&&x.os_chunks==0,
             "exact predicate rows and SO chunk count");
        const bool analyzed=p<selected;
        need(x.subjects.has_value()==analyzed&&x.objects.has_value()==analyzed,
             "exact selected predicate or absent statistics");
        if (analyzed) {
            need(x.subjects->distinct==shape.rows/8&&x.subjects->peak==8&&
                 x.objects->distinct==8&&x.objects->peak==shape.rows/8,
                 "independent exact endpoint statistics");
            ++w.stats;
            w.subject_distinct+=x.subjects->distinct;w.subject_peak+=x.subjects->peak;
            w.object_distinct+=x.objects->distinct;w.object_peak+=x.objects->peak;
        }
        ++w.checked_predicates;w.so_chunks+=x.so_chunks;w.os_chunks+=x.os_chunks;
    }
    return w;
}
}

int main(int argc,char** argv) {
    if (!barrier()) return 2;
    try {
        need(argc==3,"fixed class and mode only");
        const std::string_view kind=argv[1],mode=argv[2];
        need(kind.size()==1&&kind[0]>='0'&&kind[0]<='5',"fixed class selector");
        need(mode=="off"||mode=="on","fixed mode selector");
        const unsigned group=static_cast<unsigned>(kind[0]-'0');
        // Groups 0..2 compare full analyzed vs budgeted (same host).
        // Groups 3..5 compare ordinary/no-stats vs budgeted separately.
        const std::string_view api=mode=="on"?"budget":(group<3?"full":"default");
        const auto shape=shapes[group%3];
        const unsigned selected=api=="full"?shape.predicates:(api=="budget"?(shape.predicates<budget?shape.predicates:budget):0);
        // Keep timing strictly within the one public build invocation. Input
        // object and scratch are absent before the verified main gate. No files.
        using Clock=std::chrono::steady_clock;
        std::uint64_t ns=0;
        unsigned raw=0;
        Store store=[&] {
            Input input(shape);
            std::istream triples(&input);
            const auto start=Clock::now();
            auto built=api=="budget"?Store::build_analyzed_budgeted(triples,budget,minimum):
                (api=="full"?Store::build_analyzed(triples,shape.predicates):Store::build(triples));
            const auto end=Clock::now();
            const auto elapsed=std::chrono::duration_cast<std::chrono::nanoseconds>(end-start).count();
            need(elapsed>0,"positive build wall");
            ns=static_cast<std::uint64_t>(elapsed);
            raw=input.generated();
            need(raw==n+shape.predicates && triples.eof() && !triples.bad(),"exact stream exhaustion");
            return built;
        }();
        const Witness w=verify(store,shape,selected);
        std::cout<<"RABUDGET_V1 "<<group<<' '<<mode<<' '<<api<<' '<<shape.predicates<<' '<<shape.rows<<' '
                 <<raw<<' '<<store.size()<<' '<<ns<<' '<<w.seen<<' '<<w.digest<<' '
                 <<w.checked_predicates<<' '<<w.so_chunks<<' '<<w.os_chunks<<' '<<w.stats<<' '
                 <<w.subject_distinct<<' '<<w.subject_peak<<' '<<w.object_distinct<<' '
                 <<w.object_peak<<" LIVE_STORE\n";
        std::cout.flush();
        need(static_cast<bool>(std::cout),"complete bounded receipt");
        // Intentional isolated process lifetime: actual external kernel exit
        // stop while Store is live. Not a teardown or leak-correctness test.
        std::_Exit(0);
    } catch (const std::exception& e) {
        std::cerr<<"RABUDGET_ERROR "<<e.what()<<'\n';
        return 2;
    }
}
