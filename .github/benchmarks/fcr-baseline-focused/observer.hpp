#pragma once
// Private baseline-only diagnostic. No installed API; no product feature.
#if !defined(TRIPLEBIT_DIAGNOSTIC_FCR_BASELINE) || TRIPLEBIT_DIAGNOSTIC_FCR_BASELINE != 1
#error FCR diagnostic header is private and opt-in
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
    std::array<Word,4> expected_pred{};
    std::size_t count=0;
    struct Attempt {
        std::array<Word,3> key{};
        std::array<Word,4> slots{};
        Word root=0,pattern=0,depth=0;
        bool valid=false,present=false,last=false,adjacent=false;
    } pending,previous,last_absent;
    bool positive_frame=false;
    void fault() noexcept { s[61]=1; }
    void overflow() noexcept { s[50]=1; fault(); }
    void inc(std::size_t i) noexcept { if(s[i]==na) overflow(); else ++s[i]; }
    void word(std::size_t i,std::size_t n) noexcept {
        if(n>na) overflow(); else s[i]=static_cast<Word>(n);
    }
    void init(Word index,Word kind,Word f,Word rows,
              std::array<Word,4> pred,Word event_offset,Word row_offset) noexcept {
        s.fill(0);expected_pred=pred;
        s[0]=index;s[1]=kind;s[2]=f;s[3]=rows;s[4]=1;s[6]=1;
        s[7]=s[8]=na;s[9]=1;s[10]=0;
        for(std::size_t i=11;i<=33;++i)s[i]=na;
        s[55]=1;s[58]=event_offset;s[59]=row_offset;
    }
    void store_entry(std::size_t workers) noexcept { inc(52);word(6,workers); }
    void dataset_entry(std::size_t workers) noexcept {
        s[4]=2;s[5]=2;word(6,workers);inc(53);
    }
    void algebra_rejected(bool resident,bool stats) noexcept {
        s[5]=3;s[8]=2;s[9]=resident;s[10]=stats;inc(54);
    }
    void admit(std::size_t actual_workers,bool resident,bool stats,
               std::span<const std::size_t,8> topology,
               std::span<const std::uint32_t,4> pred) noexcept {
        s[5]=1;word(7,actual_workers);s[8]=1;s[9]=resident;s[10]=stats;
        s[11]=s[12]=0;s[13]=s[14]=4;
        for(std::size_t i=0;i<8;++i)word(18+i,topology[i]);
        for(std::size_t i=0;i<4;++i)word(26+i,pred[i]);
    }
    void reduced(std::size_t a,std::size_t b,std::size_t c,bool z) noexcept {
        word(30,a);word(31,b);word(32,c);s[33]=z;
    }
    void no_candidate() noexcept { inc(45); }
    void selected(std::size_t depth,std::size_t pattern,
                  const std::array<std::uint32_t,3>& key,
                  std::span<const std::uint32_t> bindings) noexcept {
        if(pending.valid||positive_frame){fault();return;}
        if(depth==0){if(s[15]!=na&&s[15]!=pattern)fault();word(15,pattern);return;}
        if(depth!=3)return;
        inc(35);word(16,pattern);word(17,depth);
        if(pattern!=2||bindings.size()!=4||!s[34]||s[34]>512){fault();return;}
        for(auto x:key)if(!x||x>na){fault();return;}
        for(auto x:bindings)if(!x||x>na){fault();return;}
        if(key[0]!=bindings[1]||key[1]!=expected_pred[2]||key[2]!=bindings[2]){fault();return;}
        inc(36);
        for(std::size_t i=0;i<3;++i)pending.key[i]=static_cast<Word>(key[i]);
        for(std::size_t i=0;i<4;++i)pending.slots[i]=static_cast<Word>(bindings[i]);
        pending.root=s[34];pending.pattern=2;pending.depth=3;
    }
    static bool same(const Attempt& a,const Attempt& b) noexcept {
        return a.valid&&a.pattern==b.pattern&&a.key==b.key;
    }
    void reset_ok(std::size_t depth) noexcept {
        if(depth!=3)return;
        if(s[61]||!pending.root){fault();return;}
        inc(37);pending.valid=true;
        pending.last=same(last_absent,pending);
        pending.adjacent=same(previous,pending)&&!previous.present&&previous.root!=pending.root&&
                         (previous.slots[0]!=pending.slots[0]||previous.slots[3]!=pending.slots[3]);
    }
    void next_result(std::size_t depth,std::size_t pattern,bool found,bool stopped) noexcept {
        if(stopped){s[48]=1;pending={};positive_frame=false;return;}
        if(depth==0&&found){if(pattern!=3)fault();inc(34);return;}
        if(depth!=3)return;
        if(pattern!=2){fault();return;}
        if(!pending.valid){
            if(!found&&positive_frame){inc(41);positive_frame=false;}
            else fault();
            return;
        }
        inc(38);if(found)inc(39);else inc(40);
        if(found&&(pending.last||pending.adjacent)){inc(44);fault();}
        if(!found){if(pending.last)inc(42);if(pending.adjacent)inc(43);}
        pending.present=found;
        if(count==events.size()){overflow();pending={};return;}
        Event ev{};
        ev[0]=static_cast<Word>((pending.root-1)|(pending.pattern<<9)|(pending.depth<<11)|
                         (static_cast<unsigned>(found)<<13)|(static_cast<unsigned>(pending.last)<<14)|
                         (static_cast<unsigned>(pending.adjacent)<<15));
        for(std::size_t i=0;i<3;++i)ev[1+i]=pending.key[i];
        for(std::size_t i=0;i<4;++i)ev[4+i]=pending.slots[i];
        events[count++]=ev;
        previous=pending;if(!found)last_absent=pending;
        pending={};positive_frame=found;
    }
    void finished(std::size_t callbacks,bool callback_ok) noexcept {
        word(46,callbacks);s[51]=pending.valid||positive_frame;
        word(56,count);word(57,callbacks);s[60]=0xfca1;
        s[62]=callback_ok;
        if(s[51])fault();
    }
};
inline thread_local Observer* armed=nullptr;
inline Observer* take() noexcept { return std::exchange(armed,nullptr); }
struct Arm {
    Observer* owner;
    explicit Arm(Observer& o) noexcept :owner(&o) {
        if(armed){armed->fault();o.fault();armed=nullptr;return;}
        armed=&o;
    }
    ~Arm(){
        if(armed==owner)armed=nullptr;
        else if(armed){owner->fault();armed->fault();armed=nullptr;}
    }
    Arm(const Arm&)=delete; Arm& operator=(const Arm&)=delete;
};
} // namespace triplebit::detail::fcr_diag
