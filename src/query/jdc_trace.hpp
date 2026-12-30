#pragma once
// Diagnostic-only exact eager JoinState trace. No memoization or product API.
#ifdef TRIPLEBIT_JDC_TRACE
#include <array>
#include <cstdint>
#include <vector>
namespace triplebit::detail::jdc_trace {
using Id=std::uint32_t;
struct Degree {
    std::uint64_t join,call;
    std::size_t pattern;
    bool incoming,present;
    Id endpoint,predicate,value;
    std::size_t compressed_bytes;
    std::uint64_t code_visits;
};
struct Estimate {
    std::uint64_t join,call;
    std::size_t pattern;
    std::array<Id,3> values;
    std::uint64_t count;
};
struct Choice {std::uint64_t join,call;std::size_t pattern,pattern_count;};
struct Trace {
    static constexpr std::size_t limit=65536;
    bool overflow=false;
    std::uint64_t joins=0,eligible=0,disk=0,shape=0,groups=0,forced=0,calls=0;
    std::vector<Degree> degrees;std::vector<Estimate> estimates;std::vector<Choice> choices;
    template<class T>void push(std::vector<T>& v,const T& x){if(v.size()==limit)overflow=true;else v.push_back(x);}
};
inline thread_local Trace* sink=nullptr;
inline thread_local std::uint64_t current_join=0,current_call=0;
inline thread_local std::size_t current_pattern=0;
inline thread_local std::uint64_t* current_code_visits=nullptr;
struct Capture {
    Trace* prior;
    explicit Capture(Trace& x):prior(sink){sink=&x;}
    ~Capture(){sink=prior;}
    Capture(const Capture&)=delete;Capture& operator=(const Capture&)=delete;
};
inline std::uint64_t register_join(bool on_disk,bool fixed_eligible){
    if(!sink)return 0;
    const auto id=++sink->joins;
    if(on_disk){++sink->disk;return 0;}
    if(!fixed_eligible){++sink->shape;return 0;}
    ++sink->eligible;return id;
}
struct JoinScope {
    std::uint64_t old_join,old_call;
    std::size_t old_pattern;
    JoinScope(std::uint64_t join,bool grouped,bool forced)
        :old_join(current_join),old_call(current_call),old_pattern(current_pattern){
        current_join=0;current_call=0;current_pattern=0;
        if(!sink||!join)return;
        if(grouped){++sink->groups;return;}
        if(forced){++sink->forced;return;}
        current_join=join;current_call=++sink->calls;
    }
    ~JoinScope(){current_join=old_join;current_call=old_call;current_pattern=old_pattern;}
    JoinScope(const JoinScope&)=delete;JoinScope& operator=(const JoinScope&)=delete;
};
inline bool enabled(){return sink&&current_join&&current_call;}
inline void begin_estimate(std::size_t pattern){if(enabled())current_pattern=pattern;}
struct DegreeCounter {
    std::uint64_t visits=0,*prior;
    DegreeCounter():prior(current_code_visits){current_code_visits=&visits;}
    ~DegreeCounter(){current_code_visits=prior;}
    DegreeCounter(const DegreeCounter&)=delete;DegreeCounter& operator=(const DegreeCounter&)=delete;
};
inline void code_visit(){if(current_code_visits)++*current_code_visits;}
inline void degree(bool incoming,bool present,Id endpoint,Id predicate,Id value,std::size_t bytes,std::uint64_t visits){
    if(enabled())sink->push(sink->degrees,Degree{current_join,current_call,current_pattern,incoming,present,endpoint,predicate,value,bytes,visits});
}
inline void estimate(std::size_t pattern,const std::array<Id,3>& values,std::uint64_t count){
    if(enabled())sink->push(sink->estimates,Estimate{current_join,current_call,pattern,values,count});
}
inline void choice(std::size_t pattern,std::size_t pattern_count){
    if(enabled())sink->push(sink->choices,Choice{current_join,current_call,pattern,pattern_count});
}
}
#endif
