// HARD source-only. Original no-file protected correctness donor required.
#include "fixture_common.hpp"
#include "storage/b1_dual_posting_focused.hpp"
#include <iostream>
namespace {
namespace d = triplebit::detail::b1_dual_posting_focused;
using Counts=std::array<std::uint64_t,13>;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_B1_DUAL_POSTING_OVERRIDES
constexpr bool mode=true;
#else
constexpr bool mode=false;
#endif
struct Case {
    const char* label;
    Maybe old,newer;
    unsigned deleted,inserted;
    bool cancel,guards;
    Counts off,on;
};
const std::vector<Case> cases{
    {"freeze", Triple{"<urn:b1dp:s10>","<urn:b1dp:p>","<urn:b1dp:o10>"}, Triple{"<urn:b1dp:u10>","<urn:b1dp:p>","<urn:b1dp:b10>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,0,1,1,0,0,0,0,0,0,1,0,0}},
    {"inverse_tombstone", Triple{"<urn:b1dp:u10>","<urn:b1dp:p>","<urn:b1dp:b10>"}, Triple{"<urn:b1dp:s10>","<urn:b1dp:p>","<urn:b1dp:o10>"}, 1, 1, false, true, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,2,1,4,2,1,6,1,0,0,0,0}},
    {"same_root_restore", Triple{"<urn:b1dp:s10>","<urn:b1dp:p>","<urn:b1dp:o10>"}, Triple{"<urn:b1dp:u10>","<urn:b1dp:p>","<urn:b1dp:b10>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,2,1,0,0,1,0,0,0,0,0,0}},
    {"cancel_after_private", Triple{"<urn:b1dp:u10>","<urn:b1dp:p>","<urn:b1dp:b10>"}, Triple{"<urn:b1dp:s10>","<urn:b1dp:p>","<urn:b1dp:o10>"}, 0, 0, true, false, {1,0,0,0,0,0,0,0,0,1,0,0,0}, {1,1,2,1,4,2,1,0,0,1,0,0,0}},
    {"inverse_again", Triple{"<urn:b1dp:u10>","<urn:b1dp:p>","<urn:b1dp:b10>"}, Triple{"<urn:b1dp:s10>","<urn:b1dp:p>","<urn:b1dp:o10>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,2,1,4,2,1,0,0,0,0,0,0}},
    {"cap_rebase", Triple{"<urn:b1dp:s20>","<urn:b1dp:p>","<urn:b1dp:o20>"}, Triple{"<urn:b1dp:u20>","<urn:b1dp:p>","<urn:b1dp:b20>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,1,1,0,0,0,0,0,0,4,0,0}},
    {"inverse_new_root", Triple{"<urn:b1dp:u20>","<urn:b1dp:p>","<urn:b1dp:b20>"}, Triple{"<urn:b1dp:s20>","<urn:b1dp:p>","<urn:b1dp:o20>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,2,1,4,2,1,0,0,0,0,0,0}},
    {"restore_new_root", Triple{"<urn:b1dp:s20>","<urn:b1dp:p>","<urn:b1dp:o20>"}, Triple{"<urn:b1dp:u20>","<urn:b1dp:p>","<urn:b1dp:b20>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,2,1,0,0,1,0,0,0,0,0,0}},
    {"subject_7_to_8", Triple{"<urn:b1dp:s100>","<urn:b1dp:p>","<urn:b1dp:o100>"}, Triple{"<urn:b1dp:u100>","<urn:b1dp:p>","<urn:b1dp:b100>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,0,0,0,0,0,0,0,0,3,1,0}},
    {"freeze_unrelated_subject_high", Triple{"<urn:b1dp:s30>","<urn:b1dp:p>","<urn:b1dp:o30>"}, Triple{"<urn:b1dp:u30>","<urn:b1dp:p>","<urn:b1dp:b30>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,0,1,1,0,0,0,0,0,0,1,0,0}},
    {"subject_8_to_7", Triple{"<urn:b1dp:u100>","<urn:b1dp:p>","<urn:b1dp:b100>"}, Triple{"<urn:b1dp:s100>","<urn:b1dp:p>","<urn:b1dp:o100>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,0,0,0,0,0,0,0,0,2,1,1}},
    {"freeze_before_object_threshold", Triple{"<urn:b1dp:s31>","<urn:b1dp:p>","<urn:b1dp:o31>"}, Triple{"<urn:b1dp:u31>","<urn:b1dp:p>","<urn:b1dp:b31>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,0,1,1,0,0,0,0,0,0,1,0,0}},
    {"object_7_to_8", Triple{"<urn:b1dp:s200>","<urn:b1dp:p>","<urn:b1dp:o200>"}, Triple{"<urn:b1dp:u200>","<urn:b1dp:p>","<urn:b1dp:b200>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,0,0,0,0,0,0,0,0,3,1,0}},
    {"freeze_unrelated_object_high", Triple{"<urn:b1dp:s32>","<urn:b1dp:p>","<urn:b1dp:o32>"}, Triple{"<urn:b1dp:u32>","<urn:b1dp:p>","<urn:b1dp:b32>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,0,1,1,0,0,0,0,0,0,1,0,0}},
    {"object_8_to_7", Triple{"<urn:b1dp:u200>","<urn:b1dp:p>","<urn:b1dp:b200>"}, Triple{"<urn:b1dp:s200>","<urn:b1dp:p>","<urn:b1dp:o200>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,0,0,0,0,0,0,0,0,2,1,1}},
    {"freeze_before_high_unchanged", Triple{"<urn:b1dp:s40>","<urn:b1dp:p>","<urn:b1dp:o40>"}, Triple{"<urn:b1dp:u40>","<urn:b1dp:p>","<urn:b1dp:b40>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,0,1,1,0,0,0,0,0,0,1,0,0}},
    {"high_unchanged_subject", Triple{"<urn:b1dp:s300>","<urn:b1dp:p>","<urn:b1dp:o300>"}, Triple{"<urn:b1dp:s300>","<urn:b1dp:p>","<urn:b1dp:b300>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,0,0,0,0,0,0,0,0,2,1,1}},
    {"freeze_before_high_inline", Triple{"<urn:b1dp:s42>","<urn:b1dp:p>","<urn:b1dp:o42>"}, Triple{"<urn:b1dp:u42>","<urn:b1dp:p>","<urn:b1dp:b42>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,0,1,1,0,0,0,0,0,0,1,0,0}},
    {"high_inline_unchanged_subject", Triple{"<urn:b1dp:s350>","<urn:b1dp:p>","<urn:b1dp:o350>"}, Triple{"<urn:b1dp:s350>","<urn:b1dp:p>","<urn:b1dp:b350>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,0,0,0,0,0,0,0,0,2,1,2}},
    {"freeze_before_zero_net", Triple{"<urn:b1dp:s41>","<urn:b1dp:p>","<urn:b1dp:o41>"}, Triple{"<urn:b1dp:u41>","<urn:b1dp:p>","<urn:b1dp:b41>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,0,1,1,0,0,0,0,0,0,1,0,0}},
    {"same_subject_bounded", Triple{"<urn:b1dp:s301>","<urn:b1dp:p>","<urn:b1dp:o301>"}, Triple{"<urn:b1dp:s301>","<urn:b1dp:p>","<urn:b1dp:b301>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,2,1,2,1,1,0,0,0,0,0,0}},
    {"same_subject_inverse", Triple{"<urn:b1dp:s301>","<urn:b1dp:p>","<urn:b1dp:b301>"}, Triple{"<urn:b1dp:s301>","<urn:b1dp:p>","<urn:b1dp:o301>"}, 1, 1, false, false, {1,0,0,0,0,0,0,0,0,0,0,0,0}, {1,1,2,1,0,0,1,0,0,0,0,0,0}},
    {"known_noop", Triple{"<urn:b1dp:u302>","<urn:b1dp:p>","<urn:b1dp:b302>"}, Triple{"<urn:b1dp:s302>","<urn:b1dp:p>","<urn:b1dp:o302>"}, 0, 0, false, false, {0,0,3,0,0,0,0,0,0,0,0,0,0}, {0,1,3,1,0,0,1,0,0,0,0,0,0}},
    {"novel_insert", {}, Triple{"<urn:b1dp:new1>","<urn:b1dp:p>","<urn:b1dp:new2>"}, 0, 1, false, false, {0,0,0,0,0,0,0,0,0,0,0,0,0}, {0,1,0,0,0,0,0,0,0,0,0,0,0}},
    {"nonfusion_delete", Triple{"<urn:b1dp:s303>","<urn:b1dp:p>","<urn:b1dp:o303>"}, {}, 1, 0, false, false, {0,0,0,0,0,0,0,0,0,0,0,0,0}, {0,0,0,0,0,0,0,0,0,0,0,0,0}},
};
Counts counts(const d::Witness& w) {
    return {w.fusion,w.prior_root,w.route,w.next_root,w.overrides,w.tombstones,w.same_root,
            w.guards,w.rebuild,w.cancelled,w.decline,w.freeze_decline,w.decline_format};
}
struct Scope {
    explicit Scope(d::Witness& w){need(!d::active,"nested diagnostic scope");d::active=&w;}
    ~Scope(){d::active=nullptr;}
    Scope(const Scope&)=delete;
    Scope& operator=(const Scope&)=delete;
};
void run() {
    Rows oracle;
    auto graph=seed(oracle);
    const Store original=graph;
    const Rows original_rows=oracle;
    std::optional<Store> frozen_pin,tombstone_pin;
    Rows frozen_rows,tombstone_rows;
    for (const auto& c : cases) {
        const Store previous=graph;
        const Rows prior=oracle;
        auto next_rows=oracle;
        auto expected=mutate(next_rows,c.old,c.newer);
        std::istringstream in(request(c.old,c.newer));
        d::Witness w;
        w.exercise_guards=c.guards;
        std::stop_source stop;
        if(c.cancel)w.stop_after_private=&stop;
        unsigned deleted=0,inserted=0;
        bool cancelled=false;
        try {
            auto staged=[&]{Scope scope(w);return MemorySession::stage(graph,in,stop.get_token());}();
            need(!c.cancel,"expected cancellation");
            need(staged.changes.deleted==expected.first && staged.changes.inserted==expected.second,
                 "exact generated callback receipts");
            deleted=expected.first;inserted=expected.second;
            graph=std::move(staged.store);
            oracle=std::move(next_rows);
        } catch(const std::runtime_error& ex) {
            if(!c.cancel || std::string_view(ex.what())!="query cancelled" || !stop.stop_requested())throw;
            cancelled=true;
        }
        need(cancelled==c.cancel && deleted==c.deleted && inserted==c.inserted,"exact receipt/cancel");
        std::vector<Triple> probes{{v("x",0),a,v("x",0)}};
        if(c.old)probes.push_back(*c.old);
        if(c.newer)probes.push_back(*c.newer);
        verify(graph,oracle,probes);
        verify(previous,prior,probes);
        if(std::string_view(c.label)=="freeze"){frozen_pin=graph;frozen_rows=oracle;}
        if(std::string_view(c.label)=="inverse_tombstone"){tombstone_pin=graph;tombstone_rows=oracle;}
        const Counts actual=counts(w);
        need(actual==(mode?c.on:c.off),"exact native fusion and posting route");
        std::cout<<"B1DUAL_CASE "<<c.label<<' '<<deleted<<' '<<inserted;
        for(auto n:actual)std::cout<<' '<<n;
        std::cout<<'\n';
    }
    need(frozen_pin.has_value() && tombstone_pin.has_value(),"retained generations");
    const std::vector<Triple> retained{edge(10),edge(10,true),edge(20),edge(20,true),
                                      edge(100),edge(100,true),edge(200),edge(200,true)};
    verify(original,original_rows,retained);
    verify(*frozen_pin,frozen_rows,retained);
    verify(*tombstone_pin,tombstone_rows,retained);
    std::cout<<"B1DUAL_OK "<<cases.size()<<" 3\n";
}
}
int main(){run();}
