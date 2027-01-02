// Exact isolated eager product correctness helper. No benchmark.
#include "triplebit.hpp"
#include "storage/memory_session.hpp"
#include "storage/siga_eager_test.hpp"
#include <algorithm>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>
using triplebit::Store;
using triplebit::Id;
using triplebit::experimental::MemorySession;
using T=triplebit::detail::SigaEagerTest;
using Row=T::Row;
using Bag=T::Bag;
using F=T::Fault;
using E=Store::Edit;
#if !defined(TRIPLEBIT_TEST_SIGA_EAGER) || TRIPLEBIT_TEST_SIGA_EAGER != 1
#error isolated helper requires exact hook
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA) || defined(TRIPLEBIT_PRIVATE_MEMORY_B1_BLOCK_PAIR_FUSION) || defined(TRIPLEBIT_PRIVATE_MEMORY_FROZEN_DICTIONARY)
#error first matched scope excludes P1/B1/S2
#endif
#if defined(TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS) && TRIPLEBIT_PRIVATE_MEMORY_SIGA_INCREMENTAL_POSTINGS == 1
constexpr bool enabled=true;
#else
constexpr bool enabled=false;
#endif
struct Op { E action; std::vector<Row> raw,canonical; };
struct Case {
    const char* id;
    std::vector<Op> ops;
    std::vector<Row> extra;
    F fault;
    std::string request;
    bool eligible,invalid;
};
static const std::vector<Row> seed={{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p2>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p3>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p4>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p5>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p6>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p7>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p8>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p9>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p10>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p11>","<urn:siga:o>"},{"<urn:siga:anchor>","<urn:siga:link>","<urn:siga:unused>"},{"<urn:siga:x>","<urn:siga:link>","<urn:siga:knownO>"},{"<urn:siga:knownO>","<urn:siga:link>","<urn:siga:anchor>"}};
static const std::vector<Case> cases={
    {"insert_absent",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"delete_present",{{E::Delete,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"insert_mixed",{{E::Insert,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p1>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p2>","<urn:siga:x>"},{"<urn:siga:x>","<urn:siga:p1>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p1>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p2>","<urn:siga:x>"},{"<urn:siga:x>","<urn:siga:p1>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"delete_mixed",{{E::Delete,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"delete_absent_known",{{E::Delete,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"insert_noop_raw64",{{E::Insert,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"delete_missing_bucket",{{E::Delete,{{"<urn:siga:a>","<urn:siga:unused>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:unused>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"insert_known_new_bucket",{{E::Insert,{{"<urn:siga:a>","<urn:siga:unused>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:unused>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"self_loop_new_out",{{E::Insert,{{"<urn:siga:unused>","<urn:siga:p0>","<urn:siga:unused>"}},{{"<urn:siga:unused>","<urn:siga:p0>","<urn:siga:unused>"}}}},{},F::None,"",true,false},
    {"delete_last_endpoint",{{E::Delete,{{"<urn:siga:x>","<urn:siga:link>","<urn:siga:knownO>"}},{{"<urn:siga:x>","<urn:siga:link>","<urn:siga:knownO>"}}}},{},F::None,"",true,false},
    {"packed_to_sparse",{{E::Delete,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p2>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p3>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p4>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p5>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p2>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p3>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p4>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p5>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"fault_after_witness",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::Witness,"",true,false},
    {"fault_after_mutation",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p1>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p1>","<urn:siga:o>"}}}},{},F::Mutation,"",true,false},
    {"fault_after_index",{{E::Delete,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::AfterIndex,"",true,false},
    {"decline_semantic_9",{{E::Delete,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p2>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p3>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p4>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p5>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p6>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p7>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p8>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p2>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p3>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p4>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p5>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p6>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p7>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p8>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"decline_high_incoming",{{E::Delete,{{"<urn:siga:x>","<urn:siga:p12>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p12>","<urn:siga:o>"}}}},{{"<urn:siga:x>","<urn:siga:p12>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p13>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p14>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p15>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p16>","<urn:siga:o>"}},F::None,"",true,false},
    {"boundary_16_to_24",{{E::Insert,{{"<urn:siga:a>","<urn:siga:p16>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p17>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p18>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p19>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p20>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p21>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p22>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p23>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p16>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p17>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p18>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p19>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p20>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p21>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p22>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p23>","<urn:siga:o>"}}}},{{"<urn:siga:a>","<urn:siga:p12>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p13>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p14>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p15>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p16>","<urn:siga:knownO>"},{"<urn:siga:x>","<urn:siga:p17>","<urn:siga:knownO>"},{"<urn:siga:x>","<urn:siga:p18>","<urn:siga:knownO>"},{"<urn:siga:x>","<urn:siga:p19>","<urn:siga:knownO>"},{"<urn:siga:x>","<urn:siga:p20>","<urn:siga:knownO>"},{"<urn:siga:x>","<urn:siga:p21>","<urn:siga:knownO>"},{"<urn:siga:x>","<urn:siga:p22>","<urn:siga:knownO>"},{"<urn:siga:x>","<urn:siga:p23>","<urn:siga:knownO>"}},F::None,"",true,false},
    {"raw64_changed",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"raw65_changed",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",false,false},
    {"raw65_noop",{{E::Insert,{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"},{"<urn:siga:a>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",false,false},
    {"unknown_insert",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:newO>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:newO>"}}}},{},F::None,"",false,false},
    {"unknown_delete",{{E::Delete,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:newO>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:newO>"}}}},{},F::None,"",false,false},
    {"escaped_ascii_alias",{{E::Insert,{{"<urn:siga:\\u0078>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"",true,false},
    {"reserved_escape_known_fallback",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:r\\u0020s>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:r\\u0020s>"}}}},{{"<urn:siga:anchor>","<urn:siga:link>","<urn:siga:r\\u0020s>"}},F::None,"",false,false},
    {"nonascii_known_fallback",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:\\u00E9>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:é>"}}}},{{"<urn:siga:anchor>","<urn:siga:link>","<urn:siga:é>"}},F::None,"",false,false},
    {"literal_fallback",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","\"literal\""}},{{"<urn:siga:x>","<urn:siga:p0>","\"literal\""}}}},{},F::None,"",false,false},
    {"multiop_fallback",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}},{E::Delete,{{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"}},{{"<urn:siga:a>","<urn:siga:p1>","<urn:siga:o>"}}}},{},F::None,"",false,false},
    {"prefix_alias",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::None,"PREFIX s: <urn:siga:> INSERT DATA { s:x s:p0 s:o . }",true,false},
    {"blank_delete_rejected",{{E::Delete,{},{}}},{},F::None,"DELETE DATA { _:x <urn:siga:p0> <urn:siga:o> . }",false,true},
    {"fault_before_witness",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::BeforeWitness,"",true,false},
    {"fault_map_allocator_boundary",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::MapAllocation,"",true,false},
    {"fault_touched_seal",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::Seal,"",true,false},
    {"fault_before_publish",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::BeforePublish,"",true,false},
    {"cancel_after_index",{{E::Insert,{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}},{{"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"}}}},{},F::CancelIndex,"",true,false},
};
static std::string text(const Row& row){return row[0]+" "+row[1]+" "+row[2]+" .\n";}
static Bag observe(const Store& store){
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    const auto query=triplebit::parse_query(in);Bag out;
    store.select(query,[&](const Store::Row& row){
        T::need(row.size()==3,"SIGA exact public lexical width");
        T::need(out.insert(Row{std::string(row[0]),std::string(row[1]),std::string(row[2])}).second,"SIGA duplicate public triple");
    });
    T::need(out.size()==store.size(),"SIGA public exact cardinality");return out;
}
struct Expected {
    Bag old,want;
    std::map<std::string,Id> dictionary;
    std::vector<T::Event> events;
    std::size_t inserts=0,deletes=0;
    Id intern(const std::string& s){
        auto it=dictionary.find(s);if(it!=dictionary.end())return it->second;
        const auto id=Id(dictionary.size()+1);dictionary.emplace(s,id);return id;
    }
    T::Key key(const Row& row)const{
        auto s=dictionary.find(row[0]),p=dictionary.find(row[1]),o=dictionary.find(row[2]);
        T::need(s!=dictionary.end()&&p!=dictionary.end()&&o!=dictionary.end(),"SIGA independent expected ID");
        return {p->second,s->second,o->second};
    }
    Expected(const std::vector<Row>& rows,const Case& c):old(rows.begin(),rows.end()),want(old){
        T::need(old.size()==rows.size(),"SIGA fixture seed distinct");
        for(const auto& row:rows)for(const auto& v:row)intern(v);
        for(const auto& op:c.ops){
            std::vector<T::Key> changes;
            for(const auto& row:op.canonical){
                const bool insert=op.action==E::Insert;
                if(insert)for(const auto& term:row)intern(term);
                if(insert?want.insert(row).second:want.erase(row)){
                    changes.push_back(key(row));if(insert)++inserts;else++deletes;
                }
            }
            std::sort(changes.begin(),changes.end());
            for(const auto& k:changes)events.emplace_back(op.action,k);
        }
    }
};
static std::string request(const Case& c){
    if(!c.request.empty())return c.request;
    std::string result;
    for(const auto& op:c.ops){
        if(!result.empty())result+=" ; ";
        result+=op.action==E::Insert?"INSERT DATA {\n":"DELETE DATA {\n";
        for(const auto& r:op.raw)result+=text(r);
        result+="}\n";
    }
    return result;
}
static std::vector<Case> extra_cases(){
    std::vector<Case> v;
    const std::vector<Row> high={{"<urn:siga:x>","<urn:siga:p12>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p13>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p14>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p15>","<urn:siga:o>"},{"<urn:siga:x>","<urn:siga:p16>","<urn:siga:o>"}};
    const Row old_high=high.front(),new_high={"<urn:siga:x>","<urn:siga:p0>","<urn:siga:o>"};
    const Row low={"<urn:siga:x>","<urn:siga:p0>","<urn:siga:knownO>"};
    v.push_back({"high_noop",{{E::Insert,{old_high},{old_high}}},high,F::None,"",true,false});
    v.push_back({"high_changed_insert",{{E::Insert,{new_high},{new_high}}},high,F::None,"",true,false});
    v.push_back({"mixed_high_unchanged_low_change",{{E::Insert,{old_high,low},{old_high,low}}},high,F::None,"",true,false});
    std::vector<Row> wide,wide_delete;
    for(unsigned j=0;j<4097;++j){
        Row r={"<urn:siga:wide>","<urn:siga:p0>","<urn:siga:wide-object-"+std::to_string(j)+">"};
        wide.push_back(r);if(j<9)wide_delete.push_back(r);
    }
    v.push_back({"unknown_more_than_four_blocks",{{E::Delete,wide_delete,wide_delete}},wide,F::None,"",true,false});
    std::vector<Row> budget,probe;
    for(unsigned j=0;j<17;++j){
        std::string o="<urn:siga:budget-object-"+std::to_string(j)+">";
        budget.push_back({"<urn:siga:anchor>","<urn:siga:link>",o});
        probe.push_back({"<urn:siga:budget>","<urn:siga:p0>",o});
    }
    for(unsigned j=0;j<17;++j)if(j<8||j==16)budget.push_back(probe[j]);
    v.push_back({"ninth_beyond_sixteen",{{E::Delete,probe,probe}},budget,F::None,"",true,false});
    return v;
}
static void run(const Case& c){
    auto rows=seed;rows.insert(rows.end(),c.extra.begin(),c.extra.end());
    const Expected want(rows,c);
    std::string triples;for(const auto& r:rows)triples+=text(r);
    std::istringstream in(triples);const Store base=Store::build(in);const Store old_pin=base;
    const auto* old_graph=&T::graph(base);
    T::need(&T::graph(old_pin)==old_graph&&observe(base)==want.old,"SIGA old graph identity and exact lexical rows");
    T::verify_maps(*old_graph,want.old);
    for(const auto& row:rows)T::need(T::key(*old_graph,row)==want.key(row),"SIGA independent seeded IDs");
    T::Trace trace;std::stop_source stop;
    trace.expected=&base;trace.desired=&want.want;trace.cancel=&stop;trace.fault=c.fault;
    std::string_view outcome="normal";std::size_t inserted=0,deleted=0;
    {
        T::Arm arm(trace);std::istringstream update(request(c));
        try{
            auto staged=MemorySession::stage(base,update,stop.get_token());
            T::need(!c.invalid&&c.fault==F::None&&trace.finished&&!trace.fired&&trace.next==nullptr,
                "SIGA expected actual successful stage");
            T::need(observe(staged.store)==want.want,"SIGA exact changed lexical complete graph");
            T::verify_maps(T::graph(staged.store),want.want);
            inserted=staged.changes.inserted;deleted=staged.changes.deleted;
            T::need(inserted==want.inserts&&deleted==want.deletes&&((inserted+deleted==0)==(&T::graph(staged.store)==old_graph)),
                "SIGA public exact counts and no-op identity");
        }catch(const T::Injected&){outcome="fault";}
        catch(const std::bad_alloc&){outcome="allocation";}
        catch(const std::runtime_error& error){
            const std::string_view message=error.what();
            if(message=="query cancelled")outcome="cancel";
            else if(c.invalid&&message.find("blank node")!=std::string_view::npos)outcome="invalid";
            else throw;
        }
        const std::string_view expected=c.invalid?"invalid":c.fault==F::None?"normal":c.fault==F::MapAllocation?"allocation":
            c.fault==F::CancelIndex?"cancel":"fault";
        T::need(outcome==expected&&trace.next==nullptr&&trace.fired==(c.fault!=F::None)&&
            trace.finished==(expected=="normal"),"SIGA exact terminal outcome and lease closure");
        const std::string_view id=c.id;
        const bool predeclined=id=="decline_semantic_9"||id=="decline_high_incoming"||
            id=="high_noop"||id=="high_changed_insert";
        T::need(trace.entered==!c.invalid&&trace.admitted==(enabled&&c.eligible&&!c.invalid&&!predeclined),
            "SIGA actual parsed-term source admission and predeclines");
        T::need(trace.route[6]==unsigned(trace.admitted)&&trace.route[7]==unsigned(trace.entered&&!trace.admitted),
            "SIGA exactly one clone and no postclone fallback");
        auto events=want.events;
        if(c.fault==F::BeforeWitness||c.fault==F::Witness||c.invalid)events.clear();
        else if(c.fault==F::Mutation){T::need(!events.empty(),"SIGA exact mutation fault prefix");events.resize(1);}
        T::need(trace.events==events,"SIGA exact observed semantic events incl fault prefix");
        T::need(observe(base)==want.old&&observe(old_pin)==want.old&&&T::graph(base)==old_graph&&&T::graph(old_pin)==old_graph,
            "SIGA old Store and concurrent-style old pin remain exact");
        T::verify_maps(*old_graph,want.old);
    }
    T::need(!T::active,"SIGA test arm closed");
    std::cout<<"CASE "<<c.id<<" "<<outcome<<" "<<want.old.size()<<" "<<want.want.size()<<" "<<inserted<<" "<<deleted<<" "
        <<trace.entered<<" "<<trace.admitted<<" "<<trace.callbacks<<" "<<trace.witnesses<<" "<<trace.groups<<" "<<trace.mutations<<" "
        <<trace.attempts<<" "<<trace.selected<<" "<<trace.projected<<" "<<trace.rebuild_start<<" "<<trace.rebuilt<<" "
        <<trace.so_rows<<" "<<trace.os_rows<<" "<<trace.copied_so<<" "<<trace.copied_os<<" "<<trace.sealed_so<<" "<<trace.sealed_os<<" "
        <<trace.verified<<" "<<trace.finished<<" "<<trace.noop<<" "<<trace.fired<<" "<<trace.events.size();
    for(const auto& [edit,k]:trace.events)std::cout<<" "<<(edit==E::Insert?'I':'D')<<":"<<k[0]<<":"<<k[1]<<":"<<k[2];
    for(const auto n:trace.route)std::cout<<" "<<n;
    std::cout<<"\n";
}
int old_focus_main(int argc,char**){
    try{
        const auto extra=extra_cases();
        T::need(argc==1&&cases.size()==34&&extra.size()==5,"SIGA zero argv fixed roster");
        std::cout<<"SIGA_EAGER_FOCUSED_V2 "<<(enabled?"ON":"OFF")<<" 39\n";
        for(const auto& c:cases)run(c);
        for(const auto& c:extra)run(c);
        std::cout<<"DONE 39\n";return 0;
    }catch(const std::exception& e){std::cerr<<"SIGA eager focused failure: "<<e.what()<<"\n";return 2;}
}

#include <charconv>
#include <array>
#include <cstdint>
#include <string_view>
#include <utility>
namespace clean_qualification {
namespace {
constexpr unsigned warmups=4,samples=64;
enum class Kind { One, Eight, Nine, Noop, Raw65 };
struct Fixture { const char* id; unsigned endpoints,degree; Kind kind; };
constexpr std::array<Fixture,14> fixtures{{
    {"S1024_ONE",1024,1,Kind::One},{"S1024_EIGHT",1024,1,Kind::Eight},
    {"S1024_NINE",1024,1,Kind::Nine},{"S1024_NOOP",1024,1,Kind::Noop},
    {"S8192_ONE",4096,2,Kind::One},{"S8192_EIGHT",4096,2,Kind::Eight},
    {"S8192_NINE",4096,2,Kind::Nine},{"S8192_NOOP",4096,2,Kind::Noop},
    {"D32768_ONE",2048,16,Kind::One},{"D32768_EIGHT",2048,16,Kind::Eight},
    {"D32768_NINE",2048,16,Kind::Nine},{"D32768_NOOP",2048,16,Kind::Noop},
    {"D8704_HIGH17",512,17,Kind::One},{"S8192_RAW65",4096,2,Kind::Raw65}
}};
void need(bool b,const char* message){if(!b)throw std::logic_error(message);}
unsigned count(Kind kind){
    switch(kind){case Kind::Eight:return 8;case Kind::Nine:return 9;default:return 1;}
}
std::string term(char tag,unsigned n){return "<urn:siga-clean:"+std::string(1,tag)+std::to_string(n)+">";}
std::string triple(unsigned s,unsigned p,unsigned o){return term('s',s)+" "+term('p',p)+" "+term('o',o)+" .\n";}
unsigned number(std::string_view t,char tag,unsigned bound){
    const std::string prefix="<urn:siga-clean:"+std::string(1,tag);
    need(t.starts_with(prefix)&&t.ends_with('>')&&t.size()>prefix.size()+1,"exact fixture lexical prefix");
    auto body=t.substr(prefix.size(),t.size()-prefix.size()-1);
    need(body.size()==1||body.front()!='0',"canonical fixture index");
    unsigned n=0;auto r=std::from_chars(body.data(),body.data()+body.size(),n);
    need(r.ec==std::errc{}&&r.ptr==body.data()+body.size()&&n<bound,"exact fixture lexical index");
    return n;
}
Store make_store(const Fixture& f){
    std::string rows;
    for(unsigned s=0;s<f.endpoints;++s)for(unsigned p=0;p<f.degree;++p)rows+=triple(s,p,(s+p)%f.endpoints);
    std::istringstream in(std::move(rows));return Store::build(in);
}
void verify(const Store& store,const Fixture& f,bool added){
    const unsigned n=f.endpoints*f.degree,k=count(f.kind),extra=added&&f.kind!=Kind::Noop?k:0;
    std::vector<bool> seen(n+extra,false);std::size_t called=0;
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    const auto query=triplebit::parse_query(in);
    store.select(query,[&](const Store::Row& row){
        need(row.size()==3,"exact result width");
        const auto s=number(row[0],'s',f.endpoints),p=number(row[1],'p',f.degree),o=number(row[2],'o',f.endpoints);
        std::size_t index=0;
        if((s+p)%f.endpoints==o)index=std::size_t(s)*f.degree+p;
        else{
            need(extra&&s<extra&&p==0&&o==s+1,"only exact inserted cross endpoint rows");
            index=n+s;
        }
        need(index<seen.size()&&!seen[index],"exact distinct public row");
        seen[index]=true;++called;
    });
    need(called==seen.size()&&called==store.size(),"exact complete public row set");
}
std::string request(const Fixture& f,bool insertion){
    std::string q=insertion?"INSERT DATA {\n":"DELETE DATA {\n";
    const auto k=count(f.kind);
    const auto raw=f.kind==Kind::Raw65?65:k;
    for(unsigned j=0;j<raw;++j){
        const unsigned s=f.kind==Kind::Raw65?0:j;
        q+=triple(s,0,(f.kind==Kind::Noop&&insertion)?s:s+1);
    }
    q+="}\n";return q;
}
struct Witness {std::size_t rows=0;std::uint64_t sum=0,fold=0;};
std::uint64_t ordinal_mix(std::uint64_t v){
    v+=0x9e3779b97f4a7c15ULL;
    v=(v^(v>>30))*0xbf58476d1ce4e5b9ULL;
    v=(v^(v>>27))*0x94d049bb133111ebULL;
    return v^(v>>31);
}
Witness qualify_verify(const Store& store,const Fixture& f,bool added){
    const unsigned n=f.endpoints*f.degree,k=count(f.kind),extra=added&&f.kind!=Kind::Noop?k:0;
    std::vector<bool> seen(n+extra,false);Witness w;
    std::istringstream in("SELECT ?s ?p ?o WHERE { ?s ?p ?o }");
    const auto query=triplebit::parse_query(in);
    store.select(query,[&](const Store::Row& row){
        need(row.size()==3,"qualification exact result width");
        const auto s=number(row[0],'s',f.endpoints),p=number(row[1],'p',f.degree),o=number(row[2],'o',f.endpoints);
        std::size_t index=0;
        if((s+p)%f.endpoints==o)index=std::size_t(s)*f.degree+p;
        else{
            need(extra&&s<extra&&p==0&&o==s+1,"qualification exact inserted cross endpoint row");
            index=n+s;
        }
        need(index<seen.size()&&!seen[index],"qualification exact distinct public row");
        seen[index]=true;++w.rows;
        const auto mixed=ordinal_mix(static_cast<std::uint64_t>(index));
        w.sum+=mixed;w.fold^=mixed;
    });
    need(w.rows==seen.size()&&w.rows==store.size(),"qualification exact complete lexical row set");
    return w;
}
Store::UpdateResult qualify_edit(Store& current,const Fixture& f,const std::string& text,bool insertion){
    std::istringstream input(text);
    T::Route route{};
    auto staged=[&]{T::RouteArm arm(route);return MemorySession::stage(current,input,std::stop_token{});}();
    std::cout<<"QROUTE "<<f.id<<" "<<(insertion?"I":"D");
    for(const auto n:route)std::cout<<" "<<n;
    std::cout<<"\n";
    const auto changed=staged.changes;
    current=std::move(staged.store);
    const auto k=f.kind==Kind::Noop?0:count(f.kind);
    need(changed.inserted==(insertion?k:0)&&changed.deleted==(insertion?0:k),"qualification exact staged write counts");
    need(current.size()==f.endpoints*f.degree+(insertion?k:0),"qualification exact published size");
    return changed;
}
void qualify_cancel(const Store& current,const std::string& text){
    std::istringstream input(text);std::stop_source stop;
    need(stop.request_stop(),"fresh pre-cancel");
    bool caught=false;
    T::Route route{};
    try{T::RouteArm arm(route);(void)MemorySession::stage(current,input,stop.get_token());}
    catch(const std::runtime_error& e){
        need(std::string_view(e.what())=="query cancelled","exact pre-cancel identity");
        caught=true;
    }
    need(caught&&route==T::Route{},"pre-cancel must not publish or enter route");
}
void emit_witness(std::string_view label,const Witness& w){
    std::cout<<"STATE "<<label<<" "<<w.rows<<" "<<w.sum<<" "<<w.fold<<"\n";
}
void qualify_case(const Fixture& f){
    auto current=make_store(f);const Store old_pin=current;
    const auto add=request(f,true),del=request(f,false);
    const auto initial=qualify_verify(current,f,false);
    qualify_cancel(current,add);
    const auto canceled_add=qualify_verify(current,f,false);
    const auto inserted=qualify_edit(current,f,add,true);
    const Store inserted_pin=current;
    const auto after_add=qualify_verify(current,f,true);
    const auto old_after_add=qualify_verify(old_pin,f,false);
    qualify_cancel(current,del);
    const auto canceled_del=qualify_verify(current,f,true);
    const auto deleted=qualify_edit(current,f,del,false);
    const auto final=qualify_verify(current,f,false);
    const auto old_final=qualify_verify(old_pin,f,false);
    const auto inserted_final=qualify_verify(inserted_pin,f,true);
    std::cout<<"QCASE "<<f.id<<" "<<f.endpoints*f.degree<<" "<<f.degree<<" "<<count(f.kind)<<" "
             <<inserted.inserted<<" "<<inserted.deleted<<" "<<deleted.inserted<<" "<<deleted.deleted<<" 2\n";
    emit_witness("initial",initial);
    emit_witness("canceled_add",canceled_add);
    emit_witness("after_add",after_add);
    emit_witness("old_after_add",old_after_add);
    emit_witness("canceled_del",canceled_del);
    emit_witness("final",final);
    emit_witness("old_final",old_final);
    emit_witness("inserted_final",inserted_final);
}

}
void invoke(){
    std::cout<<"SIGA_CLEAN_QUALIFY_V1 "<<(enabled?"ON":"OFF")<<" 14 8 2\n";
    for(const auto& f:fixtures)qualify_case(f);
    std::cout<<"QDONE 14 112 28\n";
}
}
int main(int argc,char** argv){
    if(const auto rc=old_focus_main(argc,argv);rc)return rc;
    try{clean_qualification::invoke();return 0;}
    catch(const std::exception& e){std::cerr<<"SIGA closed qualification failure: "<<e.what()<<"\n";return 2;}
}
