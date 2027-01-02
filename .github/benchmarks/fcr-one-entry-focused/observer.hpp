#pragma once
// Private matched FCR observation, only in temporary diagnostic overlays.
#if !defined(TRIPLEBIT_DIAGNOSTIC_FCR_FOCUSED) || TRIPLEBIT_DIAGNOSTIC_FCR_FOCUSED != 1
#error FCR focused diagnostic header is private and opt-in
#endif
#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <span>
#include <utility>
namespace triplebit::detail::fcr_diag {
using Word=std::uint16_t;
using Event=std::array<Word,8>;
using Summary=std::array<Word,64>;
constexpr Word na=std::numeric_limits<Word>::max();
struct Observer {
    Summary s{};
    std::array<Event,1024> events{};
    std::array<bool,1024> skip_bits{},reset_bits{},first_bits{};
    std::array<Word,4> expected_pred{};
    std::size_t count=0;
    bool control=false,direct=false,actual_route=false;
    Word wrong=0,sentinel=0,reaudit=0,positive_clear=0,actual_wrong_disarm=0,pair_root=na;
    const void* graph=nullptr;
    struct Attempt {
        std::array<Word,3> key{};
        std::array<Word,4> slots{};
        Word root=0,pattern=0,depth=0;
        bool valid=false,present=false,last=false,adjacent=false,reset=false;
    } pending,previous,last_absent;
    bool positive_frame=false,wrong_frame=false,proof_valid=false,invalidated=false;
    std::array<Word,3> proof_key{},invalidated_key{};
    void fault() noexcept { s[61]=1; }
    void overflow() noexcept { s[50]=1; fault(); }
    void incword(Word& w) noexcept { if(w==na)overflow();else ++w; }
    void inc(std::size_t i) noexcept { incword(s[i]); }
    void word(std::size_t i,std::size_t n) noexcept {if(n>na)overflow();else s[i]=static_cast<Word>(n);}
    void init(Word index,Word kind,Word f,Word rows,std::array<Word,4> pred,
              Word event_offset,Word row_offset,bool is_control=false) noexcept {
        control=is_control;s.fill(0);expected_pred=pred;
        s[0]=index;s[1]=kind;s[2]=f;s[3]=rows;s[4]=1;s[6]=1;
        s[7]=s[8]=na;s[9]=1;s[10]=0;
        for(std::size_t i=11;i<=33;++i)s[i]=na;
        s[55]=1;s[58]=event_offset;s[59]=row_offset;
    }
    void store_entry(std::size_t workers,bool is_direct,const void* pin,bool stats) noexcept {
        inc(52);word(6,workers);direct=is_direct;graph=pin;s[10]=stats;
    }
    void dataset_entry(std::size_t workers) noexcept {s[4]=2;s[5]=2;word(6,workers);inc(53);}
    void algebra_rejected(bool resident,bool stats) noexcept {
        s[5]=3;s[8]=2;s[9]=resident;s[10]=stats;inc(54);
    }
    void empty_rejected(bool resident,bool stats) noexcept {
        s[5]=4;s[7]=0;s[8]=0;s[9]=resident;s[10]=stats;
    }
    void route(std::size_t actual_workers,bool resident,bool stats,bool admitted,bool used,
               std::span<const std::size_t,8> topology,std::span<const std::uint32_t,4> pred,
               Word planned_pair) noexcept {
        s[5]=admitted?1:4;word(7,actual_workers);s[8]=1;s[9]=resident;s[10]=stats;
        s[11]=s[12]=0;s[13]=s[14]=4;pair_root=planned_pair;
        for(std::size_t i=0;i<8;++i)word(18+i,topology[i]);
        for(std::size_t i=0;i<4;++i)word(26+i,pred[i]);
        actual_route=used;s[63]=used;
        if(used&&!admitted)fault();
    }
    void reduced(std::size_t a,std::size_t b,std::size_t c,bool z) noexcept {
        word(30,a);word(31,b);word(32,c);s[33]=z;
    }
    void break_proof() noexcept {
        if(proof_valid){invalidated=true;invalidated_key=proof_key;}
        proof_valid=false;
    }
    void no_candidate(std::size_t depth) noexcept {
        inc(45);
        if(depth==3){incword(sentinel);break_proof();}
    }
    void selected(std::size_t depth,std::size_t pattern,const std::array<std::uint32_t,3>& key,
                  std::span<const std::uint32_t> bindings,bool eligible) noexcept {
        if(pending.valid||positive_frame||wrong_frame){fault();return;}
        if(depth==0){if(s[15]!=na&&s[15]!=pattern)fault();word(15,pattern);return;}
        if(depth!=3)return;
        inc(35);word(16,pattern);word(17,depth);
        if(!eligible){if(!control)fault();incword(wrong);wrong_frame=true;break_proof();return;}
        if(pattern!=2||bindings.size()!=4||!s[34]||s[34]>512){fault();return;}
        for(auto x:key)if(!x||x>na){fault();return;}
        for(auto x:bindings)if(!x||x>na){fault();return;}
        if(key[0]!=bindings[1]||key[1]!=expected_pred[2]||key[2]!=bindings[2]){fault();return;}
        inc(36);
        for(std::size_t i=0;i<3;++i)pending.key[i]=static_cast<Word>(key[i]);
        for(std::size_t i=0;i<4;++i)pending.slots[i]=static_cast<Word>(bindings[i]);
        pending.root=s[34];pending.pattern=2;pending.depth=3;pending.valid=true;
        pending.last=same(last_absent,pending);
        pending.adjacent=same(previous,pending)&&!previous.present&&previous.root!=pending.root&&
                         (previous.slots[0]!=pending.slots[0]||previous.slots[3]!=pending.slots[3]);
        if(invalidated&&invalidated_key!=pending.key)invalidated=false;
    }
    static bool same(const Attempt& a,const Attempt& b) noexcept {return a.valid&&a.pattern==b.pattern&&a.key==b.key;}
    void reset_ok(std::size_t depth) noexcept {
        if(depth!=3||wrong_frame)return;
        if(s[61]||!pending.valid||pending.reset){fault();return;}
        inc(37);pending.reset=true;
    }
    void wrong_disarmed(bool empty) noexcept {if(!empty||!wrong_frame)fault();else incword(actual_wrong_disarm);}
    void cleared_positive(bool empty) noexcept {if(!empty)fault();else incword(positive_clear);}
    void finish_event(bool found,bool skipped) noexcept {
        if(!pending.valid||count==events.size()){overflow();pending={};return;}
        if(found&&(pending.last||pending.adjacent)){inc(44);fault();}
        if(found)inc(39);else{inc(40);if(pending.last)inc(42);if(pending.adjacent)inc(43);}
        pending.present=found;
        Event ev{};
        ev[0]=static_cast<Word>((pending.root-1)|(pending.pattern<<9)|(pending.depth<<11)|
                (static_cast<unsigned>(found)<<13)|(static_cast<unsigned>(pending.last)<<14)|
                (static_cast<unsigned>(pending.adjacent)<<15));
        for(std::size_t i=0;i<3;++i)ev[1+i]=pending.key[i];
        for(std::size_t i=0;i<4;++i)ev[4+i]=pending.slots[i];
        events[count]=ev;skip_bits[count]=skipped;reset_bits[count]=pending.reset;first_bits[count]=!skipped;++count;
        previous=pending;if(!found)last_absent=pending;
        pending={};positive_frame=found;
    }
    void skip(bool actual_negative_hit) noexcept {
        if(!actual_negative_hit||!actual_route||!pending.valid||pending.reset||!proof_valid||
           proof_key!=pending.key||invalidated){fault();return;}
        inc(47);finish_event(false,true);
    }
    void next_result(std::size_t depth,std::size_t pattern,bool found,bool stopped) noexcept {
        if(stopped){s[48]=1;pending={};positive_frame=false;wrong_frame=false;proof_valid=false;return;}
        if(depth==0&&found){if(!control&&pattern!=3)fault();inc(34);return;}
        if(depth!=3)return;
        if(wrong_frame){if(!found)wrong_frame=false;return;}
        if(pattern!=2){fault();return;}
        if(!pending.valid){
            if(!found&&positive_frame){inc(41);positive_frame=false;}
            else fault();
            return;
        }
        if(!pending.reset){fault();return;}
        inc(38);
        if(found){proof_valid=false;invalidated=false;}
        else{
            inc(49);
            if(invalidated&&invalidated_key==pending.key)incword(reaudit);
            invalidated=false;proof_valid=true;proof_key=pending.key;
        }
        finish_event(found,false);
    }
    void finished(std::size_t callbacks,bool callback_ok,bool early=false) noexcept {
        word(46,callbacks);s[51]=pending.valid||(!early&&(positive_frame||wrong_frame));
        s[55]=positive_clear;word(56,count);word(57,callbacks);s[60]=0xfca1;s[62]=callback_ok;
        if(s[51])fault();
    }
};
inline thread_local Observer* armed=nullptr;
inline thread_local bool direct_marker=false;
inline Observer* take() noexcept {return std::exchange(armed,nullptr);}
inline bool take_direct() noexcept {return std::exchange(direct_marker,false);}
struct DirectScope {
    bool prior=direct_marker;
    DirectScope() noexcept {direct_marker=true;}
    ~DirectScope(){direct_marker=prior;}
    DirectScope(const DirectScope&)=delete;DirectScope& operator=(const DirectScope&)=delete;
};
struct Arm {
    Observer* owner;
    explicit Arm(Observer& o) noexcept:owner(&o){
        if(armed){armed->fault();o.fault();armed=nullptr;return;}
        armed=&o;
    }
    ~Arm(){if(armed==owner)armed=nullptr;else if(armed){owner->fault();armed->fault();armed=nullptr;}}
    Arm(const Arm&)=delete;Arm& operator=(const Arm&)=delete;
};
} // namespace triplebit::detail::fcr_diag
