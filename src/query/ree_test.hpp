#pragma once
#include <cstdint>
namespace triplebit::detail::ree_test {
struct Work {
    std::uint64_t attempted=0, admitted=0, completed=0, fallback=0;
    std::uint64_t sample_rows=0, scan_rows=0, degree_probes=0, group_probes=0;
    std::uint64_t support_membership=0, max_support_ids=0, emitted=0;
    std::uint64_t shape_reject=0, sample_reject=0, cap_reject=0, wide_reject=0, driver_bound_reject=0, incidence_bound_reject=0;
    std::uint64_t metadata_lookups=0;
};
#ifdef TRIPLEBIT_REE_WORK_COUNTERS
inline thread_local Work counters;
inline void reset(){counters={};}
inline Work read(){return counters;}
inline void add(std::uint64_t Work::*member,std::uint64_t n=1){counters.*member+=n;}
inline void peak(std::uint64_t n){if(n>counters.max_support_ids)counters.max_support_ids=n;}
#else
inline void reset(){}
inline Work read(){return {};}
inline void add(std::uint64_t Work::*,std::uint64_t=1){}
inline void peak(std::uint64_t){}
#endif
}
