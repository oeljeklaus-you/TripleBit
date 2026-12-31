#pragma once
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
#error prior private block codec required
#endif
#endif
// Private Linux test-only bounded slab primitive. No Graph, codec or Owner API.
// All allocated payload access is fixed raw bytes; other metadata is external.
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_PAYLOAD_POOL_REFERENCE
#error private APC payload pool reference requires explicit test macro
#endif
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_VERSION_BRIDGE
#error prior APC Version reference required
#endif
#if !defined(__linux__)
#error fixed Linux mapping proof only
#endif
#include <array>
#include <atomic>
#include <charconv>
#include <cerrno>
#include <exception>
#include <chrono>
#include <condition_variable>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <limits>
#include <memory>
#include <mutex>
#include <optional>
#include <stdexcept>
#include <system_error>
#include <string_view>
#include <sys/mman.h>
#include <unistd.h>
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
#include "storage/apc_block_codec_reference.hpp"
#include <algorithm>
#include <new>
#endif

#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
namespace triplebit::detail {struct ApcResidentBlockViewTestAccess;}
#endif
namespace triplebit::experimental::apc_pool_reference {
inline void need(bool x,const char* s){if(!x)throw std::runtime_error(s);}
struct Busy:std::runtime_error{using std::runtime_error::runtime_error;};
struct Invalid:std::runtime_error{using std::runtime_error::runtime_error;};
struct Bound:std::runtime_error{using std::runtime_error::runtime_error;};
inline constexpr std::size_t ticket_credit=10*1024*1024+2*16*1024;
inline constexpr std::size_t total_cap=2*ticket_credit;
static_assert(total_cap==21037056);
#ifdef TRIPLEBIT_PRIVATE_APC_FINITE_STABLE_MAPS_FD
#ifndef TRIPLEBIT_PRIVATE_APC_FINITE_WRITE_TRIAL
#error stable maps custody is private finite executable only
#endif
// The dedicated executable opens exactly FD 3 before READY. No pool owns or
// closes it. The process retains it until the independently observed exit stop.
inline constexpr int stable_maps_fd=3;
inline std::mutex stable_maps_read_mutex;
inline bool stable_maps_open_before_ready() noexcept {
    return ::open("/proc/self/maps",O_RDONLY|O_CLOEXEC)==stable_maps_fd;
}
#endif
inline bool power2(std::size_t x){return x&&!(x&(x-1));}
inline std::optional<std::size_t> checked_end(std::uintptr_t base,std::size_t page,std::size_t cursor,
    std::size_t n,std::size_t width,std::size_t align,std::size_t limit){
    if(!power2(page)||base%page||cursor>limit||!width||!power2(align)||align>page||
       limit>std::numeric_limits<std::uintptr_t>::max()-base)return {};
    const auto padding=(align-(cursor&(align-1)))&(align-1);
    if(padding>limit-cursor)return {};
    const auto start=cursor+padding;
    if(n>(limit-start)/width)return {};
    return start+n*width;
}
struct Outcome {
    std::atomic<unsigned> map_attempt{},map_ok{},map_rw_verified{},unmap_ok{},unmap_error{},ro_ok{},rw_reset_ok{},quarantine{};
};
struct ResetPause {
    std::mutex mu;std::condition_variable cv;bool entered{},released{};
    // Fixed test seam only; no arbitrary callback or indefinite wait.
    bool wait_entered(){std::unique_lock l(mu);return cv.wait_for(l,std::chrono::seconds(5),[&]{return entered;});}
    void resume(){std::lock_guard l(mu);released=true;cv.notify_all();}
    bool park(){std::unique_lock l(mu);entered=true;cv.notify_all();return cv.wait_for(l,std::chrono::seconds(5),[&]{return released;});}
};

class Pool final:public std::enable_shared_from_this<Pool>{
public:
    enum class Phase{Free,Reserved,Building,Sealing,Ready,Published,Retiring,Destroyed,Resetting,Quarantined};
    struct Snapshot{std::array<Phase,2> phases;std::array<std::uint64_t,2> epochs;
        std::size_t reserved{},retained{},tickets{};};
    class Token {
        friend class Pool;
        const std::weak_ptr<const Pool> pool_;
        const std::size_t slot_;
        const std::uint64_t epoch_;
        Token(const std::shared_ptr<Pool>& p,std::size_t i,std::uint64_t e)noexcept:pool_(p),slot_(i),epoch_(e){}
    public:
        Token(const Token&)=default;
        std::size_t slot()const noexcept{return slot_;}
        std::uint64_t epoch()const noexcept{return epoch_;}
    };
    class Slice {
        friend class Pool;
        const Token token_;
        const std::size_t offset_,bytes_;
        Slice(const Token& t,std::size_t o,std::size_t b):token_(t),offset_(o),bytes_(b){}
    public:
        Slice(const Slice&)=default;
        std::size_t offset()const noexcept{return offset_;}
        std::size_t size()const noexcept{return bytes_;}
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
    class CodecSlice {
        friend class Pool;
        const Slice slice_;
        explicit CodecSlice(const Slice& s):slice_(s){}
    public:
        CodecSlice(const CodecSlice&)=default;
    };
#endif
    class Lease;
    class Ticket {
        friend class Pool;
        const std::shared_ptr<Pool> pool_;
        const std::size_t transient_;
        const Token token_;
        bool published_{};
        bool inject_reset_failure_{};
        std::shared_ptr<ResetPause> pause_;
        std::shared_ptr<const Lease> published_lease_; // retained through transient destructor
        Ticket(std::shared_ptr<Pool> p,std::size_t t,std::size_t s,std::uint64_t e)noexcept
            :pool_(std::move(p)),transient_(t),token_(pool_,s,e){}
    public:
        Ticket(const Ticket&)=delete;Ticket& operator=(const Ticket&)=delete;
        Ticket(Ticket&&)=delete;Ticket& operator=(Ticket&&)=delete;
        ~Ticket(){pool_->finish_ticket(*this);}
        Token token()const noexcept{return token_;}
        void pause_reset(std::shared_ptr<ResetPause> p){need(!published_&&!pause_&&p,"PBP fixed reset pause");pause_=std::move(p);}
        void inject_reset_failure(){need(!published_&&!inject_reset_failure_,"PBP fixed reset fault");inject_reset_failure_=true;}
        Slice allocate(std::size_t n,std::size_t width,std::size_t align){return pool_->allocate(*this,n,width,align);}
        void fill(const Slice& s,unsigned char b){pool_->fill(*this,s,b);}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
        CodecSlice build_codec(std::span<const Pair> rows,bool object_first,std::stop_token stop={}){
            return pool_->build_codec(*this,rows,object_first,stop);
        }
#endif
        void seal(){pool_->seal(*this);}
        std::shared_ptr<const Lease> publish(){return pool_->publish(*this);}
    };
    class Lease {
        friend class Pool;
        const std::shared_ptr<Pool> pool_;
        const Token token_;
        bool active_{};
        Lease(std::shared_ptr<Pool> p,Token t):pool_(std::move(p)),token_(std::move(t)){}
    public:
        Lease(const Lease&)=delete;Lease& operator=(const Lease&)=delete;
        ~Lease(){if(active_)pool_->finish_lease(token_);}
        Token token()const noexcept{return token_;}
        unsigned char read(const Slice& s,std::size_t i)const{return pool_->read(*this,s,i);}
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
        void verify_codec(const CodecSlice& s,std::span<const Pair> rows,bool object_first,
                          std::span<const std::uint8_t> bytes,std::span<const std::uint16_t> restarts)const{
            pool_->verify_codec(*this,s,rows,object_first,bytes,restarts);
        }
#endif
    };
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
    class BoundBlock {
        friend class Pool;
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_RESIDENT_BLOCK_VIEW_REFERENCE
        friend struct triplebit::detail::ApcResidentBlockViewTestAccess;
#endif
        const std::shared_ptr<const Lease> lease_;
        const triplebit::detail::apc_block_codec::Payload* const payload_;
        BoundBlock(std::shared_ptr<const Lease> lease,const triplebit::detail::apc_block_codec::Payload& payload)
            :lease_(std::move(lease)),payload_(&payload){}
    public:
        BoundBlock(const BoundBlock&)=delete;
        BoundBlock& operator=(const BoundBlock&)=delete;
        BoundBlock(BoundBlock&&)=delete;
        BoundBlock& operator=(BoundBlock&&)=delete;
        std::size_t size()const noexcept{return payload_->rows;}
        Id min_key()const noexcept{return payload_->min_key;}
        Id max_key()const noexcept{return payload_->max_key;}
        bool object_first()const noexcept{return payload_->object_first;}
        std::size_t byte_size()const noexcept{return payload_->bytes.used;}
        std::size_t restart(std::size_t i)const{
            if(i>=payload_->restarts.used)throw Invalid("PBP bound block restart");
            return payload_->restarts.data[i];
        }
        Pair decode(std::size_t& offset)const{
            return triplebit::detail::apc_block_codec::decode(payload_->bytes.view(),offset,payload_->object_first);
        }
        Pair at(std::size_t row,QueryProfile::Scan* stats=nullptr)const{
            if(row>=size())throw Invalid("PBP bound block row");
            const auto start=restart(row/8);std::size_t offset=start;
            for(std::size_t i=0;i<row%8;++i)(void)decode(offset);
            const auto result=decode(offset);
            if(stats)stats->decoded_bytes+=offset-start;
            return result;
        }
        // No data pointer, span, mutable payload, or detached iterator escapes.
    };
    static std::unique_ptr<const BoundBlock> bind_codec(std::shared_ptr<const Lease> lease,const CodecSlice& slice){
        if(!lease)throw Invalid("PBP null codec lease");
        return lease->pool_->bind_codec_impl(lease,slice);
    }
#endif
    static std::shared_ptr<Pool> create(const std::shared_ptr<Outcome>& out,bool exhaust_first_epoch=false){
        need(bool(out),"PBP outcome");
        return std::shared_ptr<Pool>(new Pool(out,exhaust_first_epoch));
    }
    Pool(const Pool&)=delete;Pool& operator=(const Pool&)=delete;
    ~Pool(){
        // No ticket or lease can still own the pool when destructor executes.
        for(const auto& s:slots_)if(s.phase!=Phase::Free&&s.phase!=Phase::Quarantined)std::terminate();
        for(const auto& t:transients_)if(t.active)std::terminate();
        if(reserved_||retained_)std::terminate();
        if(::munmap(map_,length_)==0)++out_->unmap_ok;else ++out_->unmap_error;
    }
    std::size_t page()const noexcept{return page_;}
    std::size_t slab()const noexcept{return slab_;}
    std::size_t mapped_bytes()const noexcept{return length_;}
    Snapshot snapshot()const{
        std::lock_guard lock(mu_);
        return {{slots_[0].phase,slots_[1].phase},{slots_[0].epoch,slots_[1].epoch},
            reserved_,retained_,std::size_t(transients_[0].active)+std::size_t(transients_[1].active)};
    }
    Ticket reserve(){
        auto self=shared_from_this();
        std::lock_guard lock(mu_);
        if(reserved_+retained_>=2)throw Busy("PBP logical credit");
        std::size_t ti=2,si=2;
        for(std::size_t i=0;i<2;++i)if(!transients_[i].active){ti=i;break;}
        for(std::size_t i=0;i<2;++i)if(slots_[i].phase==Phase::Free){
            if(slots_[i].epoch==std::numeric_limits<std::uint64_t>::max()){
                slots_[i].phase=Phase::Quarantined;++out_->quarantine;continue;
            }
            si=i;break;
        }
        if(ti==2||si==2)throw Busy("PBP no physical free slot or transient");
        auto& s=slots_[si];++s.epoch;s.phase=Phase::Reserved;s.cursor=0;
        transients_[ti]={true,si,s.epoch};++reserved_;
        return Ticket(std::move(self),ti,si,s.epoch);
    }
    bool accepts_build_token(const Token& t)const{
        if(!same_pool(t)||t.slot_>=2)return false;
        std::lock_guard lock(mu_);const auto& s=slots_[t.slot_];
        return s.epoch==t.epoch_&&(s.phase==Phase::Reserved||s.phase==Phase::Building);
    }
private:
    struct Slot{Phase phase=Phase::Free;std::uint64_t epoch{};std::size_t cursor{};};
    struct Transient{bool active{};std::size_t slot{};std::uint64_t epoch{};};
    std::shared_ptr<Outcome> out_;void* map_{MAP_FAILED};std::uintptr_t base_{};
    std::size_t page_{},slab_{},length_{};
    mutable std::mutex mu_;std::array<Slot,2> slots_{};std::array<Transient,2> transients_{};
    std::size_t reserved_{},retained_{};
    // Read an actual bounded /proc/self/maps snapshot. Whole interval coverage
    // permits VMA merge/split. Strict sorted disjoint ranges, no executable or
    // inconsistent permissions for any covered byte. No memory fault probes.
    static bool maps_cover(std::uintptr_t begin,std::size_t bytes,bool readonly){
        if(!bytes||bytes>std::numeric_limits<std::uintptr_t>::max()-begin)return false;
        const auto end=begin+bytes;
        std::array<char,1024*1024> data;
#ifdef TRIPLEBIT_PRIVATE_APC_FINITE_STABLE_MAPS_FD
        std::size_t used=0;bool eof=false;
        try{
            // Serialize only the shared open-file offset and bounded read.
            // Parse our private stack buffer after releasing this lock.
            std::lock_guard lock(stable_maps_read_mutex);
            off_t seek_result;
            do{seek_result=::lseek(stable_maps_fd,0,SEEK_SET);}while(seek_result<0&&errno==EINTR);
            if(seek_result!=0)return false;
            while(used<data.size()){
                const auto n=::read(stable_maps_fd,data.data()+used,data.size()-used);
                if(n<0){if(errno==EINTR)continue;break;}
                if(!n){eof=true;break;}used+=static_cast<std::size_t>(n);
            }
        }catch(const std::system_error&){return false;}
        if(!eof||!used||data[used-1]!='\n')return false;
#else
        int fd=::open("/proc/self/maps",O_RDONLY|O_CLOEXEC);
        if(fd<0)return false;
        std::size_t used=0;bool eof=false;
        while(used<data.size()){
            const auto n=::read(fd,data.data()+used,data.size()-used);
            if(n<0){if(errno==EINTR)continue;break;}
            if(!n){eof=true;break;}used+=static_cast<std::size_t>(n);
        }
        const auto close_result=::close(fd);
        if(!eof||close_result!=0||!used||data[used-1]!='\n')return false;
#endif
        std::string_view raw(data.data(),used);std::uintptr_t cursor=begin,previous=0;bool first=true;
        while(!raw.empty()){
            const auto nl=raw.find('\n');if(nl==std::string_view::npos)return false;
            const auto line=raw.substr(0,nl);raw.remove_prefix(nl+1);
            const auto dash=line.find('-'),space=line.find(' ');
            if(dash==std::string_view::npos||space==std::string_view::npos||!dash||dash+1>=space||space+5>=line.size())return false;
            std::uintptr_t lo{},hi{};
            auto a=std::from_chars(line.data(),line.data()+dash,lo,16);
            auto b=std::from_chars(line.data()+dash+1,line.data()+space,hi,16);
            if(a.ec!=std::errc{}||b.ec!=std::errc{}||a.ptr!=line.data()+dash||b.ptr!=line.data()+space||
               hi<=lo||(!first&&lo<previous))return false;
            previous=hi;first=false;
            const auto perm=line.substr(space+1,4);
            if((perm[0]!='r'&&perm[0]!='-')||(perm[1]!='w'&&perm[1]!='-')||
               (perm[2]!='x'&&perm[2]!='-')||(perm[3]!='p'&&perm[3]!='s')||line[space+5]!=' ')return false;
            if(hi<=cursor||lo>=end)continue;
            if(lo>cursor||perm[0]!='r'||perm[1]!=(readonly?'-':'w')||perm[2]!='-'||perm[3]!='p')return false;
            cursor=hi<end?hi:end;
        }
        return cursor==end;
    }
    Pool(std::shared_ptr<Outcome> o,bool exhaust):out_(std::move(o)){
        const auto p=::sysconf(_SC_PAGESIZE);
        need(p>=4096&&p<=65536&&power2(static_cast<std::size_t>(p)),"PBP actual page");
        page_=static_cast<std::size_t>(p);slab_=ticket_credit/page_*page_;length_=2*slab_;
        need(slab_&&length_<=total_cap,"PBP exact mapped cap");
        ++out_->map_attempt;
        map_=::mmap(nullptr,length_,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
        if(map_==MAP_FAILED)throw std::runtime_error("PBP fixed mmap failure");
        ++out_->map_ok;
        base_=reinterpret_cast<std::uintptr_t>(map_);
        if(!base_||base_%page_||length_>std::numeric_limits<std::uintptr_t>::max()-base_||
           !maps_cover(base_,length_,false)){
            if(::munmap(map_,length_)==0)++out_->unmap_ok;else ++out_->unmap_error;
            map_=MAP_FAILED;throw std::runtime_error("PBP exact actual RW/nonexec map refusal");
        }
        ++out_->map_rw_verified;
        if(exhaust)slots_[0].epoch=std::numeric_limits<std::uint64_t>::max();
    }
    Slot& ticket_locked(const Ticket& t){
        const auto& q=transients_.at(t.transient_);
        if(t.pool_.get()!=this||!q.active||q.slot!=t.token_.slot_||q.epoch!=t.token_.epoch_)throw Invalid("PBP transient identity");
        auto& s=slots_.at(q.slot);if(s.epoch!=q.epoch)throw Invalid("PBP stale slab epoch");return s;
    }
    bool same_pool(const Token& t)const noexcept{
        // Compare control-block identity without creating a foreign strong
        // owner whose destructor could unmap under this ledger mutex.
        const std::weak_ptr<const Pool> self=weak_from_this();
        return !self.owner_before(t.pool_)&&!t.pool_.owner_before(self);
    }
    bool slice_matches(const Slice& s,const Token& t,const Slot& slot)const{
        return same_pool(s.token_)&&same_pool(t)&&
            s.token_.slot_==t.slot_&&s.token_.epoch_==t.epoch_&&
            s.offset_<=slot.cursor&&s.bytes_<=slot.cursor-s.offset_;
    }
    std::uintptr_t slab_address(std::size_t i)const noexcept{return base_+i*slab_;}
    Slice allocate(Ticket& t,std::size_t n,std::size_t width,std::size_t align){
        std::lock_guard lock(mu_);auto& s=ticket_locked(t);
        if(t.published_||(s.phase!=Phase::Reserved&&s.phase!=Phase::Building))throw Invalid("PBP nonbuilding allocation");
        auto next=checked_end(slab_address(t.token_.slot_),page_,s.cursor,n,width,align,slab_);
        if(!next)throw Bound("PBP slab bound/alignment");
        const auto bytes=n*width,offset=*next-bytes;
        s.cursor=*next;s.phase=Phase::Building;
        return Slice(t.token_,offset,bytes);
    }
    void fill(Ticket& t,const Slice& r,unsigned char value){
        // Ticket is noncopyable, thread-confined, and caller owns it throughout.
        // Validate metadata under ledger, actual raw payload operation outside.
        {std::lock_guard lock(mu_);auto& s=ticket_locked(t);
         if(s.phase!=Phase::Building||!slice_matches(r,t.token_,s))throw Invalid("PBP mismatched building slice");}
        if(r.bytes_)std::memset(reinterpret_cast<void*>(slab_address(t.token_.slot_)+r.offset_),value,r.bytes_);
    }
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
    CodecSlice build_codec(Ticket& t,std::span<const Pair> rows,bool object_first,std::stop_token stop){
        namespace codec=triplebit::detail::apc_block_codec;
        codec::check_input(rows);
        if(stop.stop_requested())throw std::runtime_error("query cancelled");
        // Exactly one actual typed object, no vector then slab copy. The caller
        // cannot obtain a raw Slice or address from CodecSlice.
        const auto s=allocate(t,1,sizeof(codec::Payload),alignof(codec::Payload));
        const auto address=slab_address(t.token_.slot_)+s.offset_;
        auto* payload=std::construct_at(reinterpret_cast<codec::Payload*>(address));
        codec::encode(*payload,rows,object_first,stop);
        return CodecSlice(s);
    }
    void verify_codec(const Lease& l,const CodecSlice& c,std::span<const Pair> rows,bool object_first,
                      std::span<const std::uint8_t> bytes,std::span<const std::uint16_t> restarts)const{
        namespace codec=triplebit::detail::apc_block_codec;
        const auto& r=c.slice_;
        {std::lock_guard lock(mu_);const auto& s=slots_.at(l.token_.slot_);
         if(!l.active_||s.epoch!=l.token_.epoch_||s.phase!=Phase::Published||
            !slice_matches(r,l.token_,s)||r.bytes_!=sizeof(codec::Payload))
            throw Invalid("PBP retained codec identity/bound");}
        const auto address=slab_address(l.token_.slot_)+r.offset_;
        if(address%alignof(codec::Payload))throw Invalid("PBP retained codec alignment");
        // Strong Lease custody throughout; never return a pointer or span.
        const auto& b=*std::launder(reinterpret_cast<const codec::Payload*>(address));
        need(!rows.empty()&&b.rows==rows.size()&&b.rows<=codec::max_rows&&
             b.min_key==rows.front().first&&b.max_key==rows.back().first&&b.object_first==object_first&&
             b.bytes.used<=codec::max_bytes&&b.restarts.used<=codec::max_restarts&&
             std::ranges::equal(b.bytes.view(),bytes)&&std::ranges::equal(b.restarts.view(),restarts),
             "APC bounded codec exact metadata and wire");
        std::size_t offset=0;
        for(std::size_t i=0;i<rows.size();++i){
            if(i%8==0)need(b.restarts.data[i/8]==offset,"APC exact restart offset");
            need(codec::decode(b.bytes.view(),offset,object_first)==rows[i]&&codec::at(b,i)==rows[i],
                 "APC exact sequential and restart decode");
        }
        need(offset==b.bytes.used,"APC exact byte consumption");
    }
#endif
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_VIEW_REFERENCE
    std::unique_ptr<const BoundBlock> bind_codec_impl(const std::shared_ptr<const Lease>& lease,const CodecSlice& c){
        namespace codec=triplebit::detail::apc_block_codec;
        const auto& r=c.slice_;
        {std::lock_guard lock(mu_);const auto& s=slots_.at(lease->token_.slot_);
         if(lease->pool_.get()!=this||!lease->active_||s.epoch!=lease->token_.epoch_||s.phase!=Phase::Published||
            !slice_matches(r,lease->token_,s)||r.bytes_!=sizeof(codec::Payload))
            throw Invalid("PBP typed block retained identity/bound");}
        const auto address=slab_address(lease->token_.slot_)+r.offset_;
        if(address%alignof(codec::Payload))throw Invalid("PBP typed block alignment");
        const auto& b=*std::launder(reinterpret_cast<const codec::Payload*>(address));
        need(b.rows&&b.rows<=codec::max_rows&&b.bytes.used&&b.bytes.used<=codec::max_bytes&&
             b.restarts.used==(b.rows+7)/8&&b.restarts.used<=codec::max_restarts&&b.min_key&&b.max_key>=b.min_key,
             "APC typed block exact metadata bounds");
        // One complete read-only validation before publishing this descriptor,
        // strong lease custody covers all offsets. No later mutable access.
        std::size_t offset=0;Pair previous{};
        for(std::size_t i=0;i<b.rows;++i){
            if(i%8==0)need(b.restarts.data[i/8]==offset,"APC typed block exact restart");
            const auto pair=codec::decode(b.bytes.view(),offset,b.object_first);
            need((i==0?pair.first==b.min_key:previous<pair),"APC typed block exact sorted rows");
            previous=pair;
        }
        need(offset==b.bytes.used&&previous.first==b.max_key,"APC typed block exact final metadata");
        return std::unique_ptr<const BoundBlock>(new BoundBlock(lease,b));
    }
#endif
    void seal(Ticket& t){
        const auto i=t.token_.slot_;
        {std::lock_guard lock(mu_);auto& s=ticket_locked(t);
         if(s.phase!=Phase::Building)throw Invalid("PBP seal phase");s.phase=Phase::Sealing;}
        auto address=reinterpret_cast<void*>(slab_address(i));
        const bool ok=::mprotect(address,slab_,PROT_READ)==0&&maps_cover(slab_address(i),slab_,true);
        if(!ok)throw std::runtime_error("PBP actual readonly/nonexec seal refusal");
        ++out_->ro_ok;
        {std::lock_guard lock(mu_);auto& s=ticket_locked(t);
         need(s.phase==Phase::Sealing,"PBP exact sealing epoch");s.phase=Phase::Ready;}
    }
    std::shared_ptr<const Lease> publish(Ticket& t){
        // External control block allocated before ledger; destructor inactive
        // until exact transfer, no slot metadata embedded in mapped storage.
        auto result=std::shared_ptr<Lease>(new Lease(t.pool_,t.token_));
        {std::lock_guard lock(mu_);auto& s=ticket_locked(t);
         if(s.phase!=Phase::Ready||t.published_||t.inject_reset_failure_||t.pause_||!reserved_||retained_>=2)throw Invalid("PBP publish phase");
         --reserved_;++retained_;s.phase=Phase::Published;t.published_=true;result->active_=true;}
        t.published_lease_=result; // copy noexcept, sole thread-owned ticket
        return result;
    }
    unsigned char read(const Lease& l,const Slice& r,std::size_t index)const{
        {std::lock_guard lock(mu_);const auto& s=slots_.at(l.token_.slot_);
         if(!l.active_||s.epoch!=l.token_.epoch_||s.phase!=Phase::Published||
            !slice_matches(r,l.token_,s)||index>=r.bytes_)throw Invalid("PBP retained slice identity/bound");}
        // Lease strong custody excludes reset until this call returns.
        unsigned char byte{};std::memcpy(&byte,reinterpret_cast<const void*>(slab_address(l.token_.slot_)+r.offset_+index),1);return byte;
    }
    void reset_slot(std::size_t i,std::uint64_t epoch,bool published,bool inject,
                    const std::shared_ptr<ResetPause>& pause,std::optional<std::size_t> transient,std::size_t used)noexcept{
#ifdef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
        // The only additional typed payload is explicitly constructed and
        // trivially destructible; no destructor callback is required. Storage
        // is reused only after all prior holders release access.
#else
        // Payload consists of raw bytes only; no destructors/callbacks. At
        // RESETTING all prior holders have actually released payload access.
#endif
        // Both protection syscall and maps proof occur outside ledger mutex.
        bool ok=true;
        try{
            if(pause)ok=pause->park();
            if(ok&&!inject)ok=::mprotect(reinterpret_cast<void*>(slab_address(i)),slab_,PROT_READ|PROT_WRITE)==0
                                  &&maps_cover(slab_address(i),slab_,false);
            else ok=false;
            if(ok){if(used>slab_)std::terminate();if(used)std::memset(reinterpret_cast<void*>(slab_address(i)),0,used);}
        }catch(...){ok=false;}
        if(ok)++out_->rw_reset_ok;else ++out_->quarantine;
        std::lock_guard lock(mu_);auto& s=slots_[i];
        if(s.phase!=Phase::Resetting||s.epoch!=epoch)std::terminate();
        auto& credit=published?retained_:reserved_;if(!credit)std::terminate();--credit;
        if(transient){
            auto& q=transients_.at(*transient);
            if(!q.active||q.slot!=i||q.epoch!=epoch)std::terminate();
            q={};
        }
        s.cursor=0;s.phase=ok?Phase::Free:Phase::Quarantined;
    }
    void finish_ticket(Ticket& t)noexcept{
        std::size_t i=t.token_.slot_,used=0;auto epoch=t.token_.epoch_;
        {std::lock_guard lock(mu_);auto& s=ticket_locked(t);
         if(t.published_){
            // Ticket keeps its own strong published lease through this body.
            // Only transient custody ends here; member destruction after lock
            // release may then drop the last lease and reset independently.
            if(s.phase!=Phase::Published||!t.published_lease_)std::terminate();
            transients_[t.transient_]={};return;
         }
         if(s.phase!=Phase::Reserved&&s.phase!=Phase::Building&&s.phase!=Phase::Sealing&&s.phase!=Phase::Ready)std::terminate();
         used=s.cursor;s.phase=Phase::Retiring;s.phase=Phase::Destroyed;s.phase=Phase::Resetting;
         // Keep transient occupied during outside-lock reset; admission checks
         // logical credit and physical state in the same ledger.
        }
        reset_slot(i,epoch,false,t.inject_reset_failure_,t.pause_,t.transient_,used);
    }
    void finish_lease(const Token& t)noexcept{
        const auto i=t.slot_;const auto epoch=t.epoch_;std::size_t used=0;
        {std::lock_guard lock(mu_);auto& s=slots_[i];
         if(s.phase!=Phase::Published||s.epoch!=epoch)std::terminate();
         used=s.cursor;s.phase=Phase::Destroyed;s.phase=Phase::Resetting;}
        reset_slot(i,epoch,true,false,{},{},used);
    }
};
} // namespace triplebit::experimental::apc_pool_reference
