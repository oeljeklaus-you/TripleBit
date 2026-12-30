#pragma once
#include "apc_payload_pool_reference.hpp"
#include <thread>
#include <iostream>
#include <algorithm>

namespace triplebit::experimental::apc_pool_reference {
template<class E,class F> void refuses(F&& call,const char* why){
    bool yes=false;try{call();}catch(const E&){yes=true;}need(yes,why);
}
inline void exact_pool_trial(){
    using Phase=Pool::Phase;
    auto out=std::make_shared<Outcome>();auto owner=Pool::create(out);
    const auto page=owner->page(),slab=owner->slab(),mapped=owner->mapped_bytes();
    need(mapped==2*slab&&mapped==(page==65536?20971520u:21037056u),"PBP actual page-floor cap");
    need(out->map_attempt==1&&out->map_ok==1&&out->map_rw_verified==1&&out->unmap_ok==0,"PBP one successful map attempt");
    unsigned bounds=0,invalid=0,busy=0,overlap=0,resetting=0,stales=0,zeroed=0,lease_after_owner=0;
    std::optional<Pool::Token> old_token;std::optional<Pool::Slice> old_first;
    std::shared_ptr<const Pool::Lease> old_lease;
    const auto refuse_bound=[&](auto&& call){refuses<Bound>(call,"PBP exact bound refusal");++bounds;};
    const auto refuse_invalid=[&](auto&& call){refuses<Invalid>(call,"PBP exact invalid refusal");++invalid;};
    const auto refuse_busy=[&](const std::shared_ptr<Pool>& p){refuses<Busy>([&]{(void)p->reserve();},"PBP exact Busy");++busy;};
    {
        auto t=owner->reserve();old_token.emplace(t.token());need(t.token().slot()==0&&t.token().epoch()==1,"PBP first exact epoch");
        const auto empty=t.allocate(0,1,1);need(empty.offset()==0&&empty.size()==0,"PBP zero bytes");
        const auto first=t.allocate(1,1,1);old_first.emplace(first);t.fill(first,0xa1);
        const auto aligned=t.allocate(17,1,page);need(aligned.offset()==page,"PBP actual page alignment");t.fill(aligned,0xb2);
        const auto space=t.allocate(slab-page-18,1,1);need(space.offset()==page+17,"PBP exact tail reservation");
        const auto last=t.allocate(1,1,1);need(last.offset()==slab-1,"PBP actual final byte");t.fill(last,0xc3);
        refuse_bound([&]{(void)t.allocate(1,1,1);});
        refuse_bound([&]{(void)t.allocate(0,1,2*page);});
        refuse_bound([&]{(void)t.allocate(std::numeric_limits<std::size_t>::max(),8,8);});
        refuse_bound([&]{(void)t.allocate(1,1,3);});
        refuse_bound([&]{(void)t.allocate(1,0,1);});
        refuse_invalid([&]{(void)t.publish();});
        t.seal();need(out->ro_ok==1&&owner->snapshot().phases[0]==Phase::Ready,"PBP actual readonly scope");
        refuse_invalid([&]{t.fill(first,0);});
        refuse_invalid([&]{(void)t.allocate(1,1,1);});
        old_lease=t.publish();
        need(old_lease->read(first,0)==0xa1&&old_lease->read(aligned,16)==0xb2&&old_lease->read(last,0)==0xc3,"PBP exact retained raw bytes");
        refuse_invalid([&]{(void)old_lease->read(last,1);});
        {
            auto other=owner->reserve();need(other.token().slot()==1&&other.token().epoch()==1,"PBP separate physical slot");
            auto s=other.allocate(32,1,1);other.fill(s,0x51);
            refuse_invalid([&]{other.fill(first,0);});
            refuse_invalid([&]{(void)old_lease->read(s,0);});
            refuse_busy(owner);
        }
        need(owner->snapshot().tickets==1&&owner->snapshot().retained==1,"PBP retained credit prior transient finish");
    }
    auto snap=owner->snapshot();
    need(snap.tickets==0&&snap.retained==1&&snap.phases[0]==Phase::Published,"PBP transient freed while physical lease retained");
    {
        auto t=owner->reserve();need(t.token().slot()==1&&t.token().epoch()==2,"PBP separate ticket/physical identities");
        refuse_busy(owner);
    }
    old_lease.reset();
    need(owner->snapshot().retained==0&&owner->snapshot().phases[0]==Phase::Free,"PBP last actual alias frees slab");
    {
        auto t=owner->reserve();need(t.token().slot()==0&&t.token().epoch()==2,"PBP actual epoch reuse");
        need(!owner->accepts_build_token(*old_token)&&owner->accepts_build_token(t.token()),"PBP exact stale build epoch");++stales;
        auto b=t.allocate(1,1,1);
        refuse_invalid([&]{t.fill(*old_first,0);});t.seal();
        auto lease=t.publish();
        need(lease->read(b,0)==0,"PBP scrub before reuse");++zeroed;
        // External alias can disappear while transient ticket still lives;
        // its retained strong payload remains until transient cleanup.
        lease.reset();need(owner->snapshot().retained==1&&owner->snapshot().tickets==1,"PBP publisher private lease still held");
    }
    need(owner->snapshot().retained==0&&owner->snapshot().tickets==0,"PBP publisher and lease cleanup");

    // Two distinct thread-owned building tickets, exact live disjoint slabs.
    struct Rendezvous{std::mutex mu;std::condition_variable cv;unsigned ready{};bool release{},failed{};
        std::array<std::size_t,2> slots{};std::array<std::thread::id,2> ids{};std::array<std::exception_ptr,2> errors{};} gate;
    const auto work=[&](unsigned a){
        try{
            auto t=owner->reserve();auto bytes=t.allocate(64,1,8);t.fill(bytes,static_cast<unsigned char>(0x40+a));
            std::unique_lock l(gate.mu);gate.slots[a]=t.token().slot();gate.ids[a]=std::this_thread::get_id();++gate.ready;gate.cv.notify_all();
            if(!gate.cv.wait_for(l,std::chrono::seconds(5),[&]{return gate.release||gate.failed;}))
                throw std::runtime_error("PBP bounded two-builder barrier");
        }catch(...){std::lock_guard l(gate.mu);gate.errors[a]=std::current_exception();gate.failed=true;gate.cv.notify_all();}
    };
    {
        std::jthread a(work,0),b(work,1);
        {
            std::unique_lock l(gate.mu);
            const bool reached=gate.cv.wait_for(l,std::chrono::seconds(5),[&]{return gate.ready==2||gate.failed;});
            if(!reached||gate.failed){gate.release=true;gate.cv.notify_all();throw std::runtime_error("PBP actual two-builder barrier failure");}
            snap=owner->snapshot();
            need(gate.ids[0]!=gate.ids[1]&&gate.slots[0]!=gate.slots[1]&&snap.reserved==2&&snap.tickets==2,"PBP actual distinct live builders");
            refuse_busy(owner);++overlap;gate.release=true;gate.cv.notify_all();
        }
        a.join();b.join();
    }
    for(const auto& e:gate.errors)if(e)std::rethrow_exception(e);
    need(owner->snapshot().reserved==0&&owner->snapshot().tickets==0,"PBP exact builders released");

    // Reset pauses after physical state X, before syscall, outside ledger.
    auto pause=std::make_shared<ResetPause>();std::exception_ptr reset_error;
    std::size_t reset_slot=2;
    {
        std::jthread reset([&]{
            try{auto t=owner->reserve();reset_slot=t.token().slot();auto b=t.allocate(64,1,1);t.fill(b,0x72);t.pause_reset(pause);}
            catch(...){reset_error=std::current_exception();}
        });
        need(pause->wait_entered(),"PBP actual resetting barrier");
        snap=owner->snapshot();
        need(reset_slot<2&&snap.phases[reset_slot]==Phase::Resetting&&snap.reserved==1&&snap.tickets==1,"PBP unavailable resetting slot");
        {
            auto other=owner->reserve();need(other.token().slot()!=reset_slot,"PBP concurrent admission only other slot");
            auto b=other.allocate(32,1,1);other.fill(b,0x73);
            refuse_busy(owner);++resetting;
            pause->resume();reset.join();
            if(reset_error)std::rethrow_exception(reset_error);
            snap=owner->snapshot();need(snap.phases[reset_slot]==Phase::Free&&snap.reserved==1&&snap.tickets==1,"PBP FREE only after actual reset success");
        }
    }
    // Inject failure before reset syscall, not a fabricated OS failure. A
    // sealed slot is quarantined, logical credit released only after reset path.
    std::size_t quarantined{};
    {
        auto t=owner->reserve();quarantined=t.token().slot();
        auto b=t.allocate(16,1,1);t.fill(b,0x82);t.seal();t.inject_reset_failure();
    }
    snap=owner->snapshot();
    need(snap.phases[quarantined]==Phase::Quarantined&&snap.reserved==0&&snap.retained==0&&out->quarantine==1,
         "PBP injected reset quarantine with logical credit released");
    std::shared_ptr<const Pool::Lease> pin;std::optional<Pool::Slice> pin_bytes;
    {
        auto t=owner->reserve();need(t.token().slot()!=quarantined,"PBP quarantine never reused");
        auto b=t.allocate(16,1,1);pin_bytes.emplace(b);t.fill(b,0x93);
        refuse_busy(owner); // only one logical credit; other physical slot Q
        t.seal();pin=t.publish();
    }
    need(owner->snapshot().tickets==0&&owner->snapshot().retained==1,"PBP no outstanding tickets before holder destruction");
    std::weak_ptr<Pool> weak_owner=owner;owner.reset();
    need(!weak_owner.expired()&&pin->read(*pin_bytes,15)==0x93,"PBP retained actual pool lifetime after holder destruction");++lease_after_owner;
    pin.reset();need(weak_owner.expired()&&out->unmap_ok==1&&out->unmap_error==0,"PBP last retained alias unmaps");
    need(out->map_attempt==1&&out->map_ok==1&&out->map_rw_verified==1&&out->ro_ok==4&&out->rw_reset_ok==9&&out->quarantine==1,"PBP exact first pool resource witnesses");

    // Distinct sequential pool (no overlapping map budget); old weak token
    // cannot alias a relocated/recycled pool address, even with same slot.
    auto second_out=std::make_shared<Outcome>();auto second=Pool::create(second_out,true);
    need(!second->accepts_build_token(*old_token),"PBP expired foreign pool identity");++stales;
    {
        auto t=second->reserve();need(t.token().slot()==1&&t.token().epoch()==1&&
            second->snapshot().phases[0]==Phase::Quarantined,"PBP unexposed epoch exhaustion no wrap");
        refuse_busy(second);
    }
    second.reset();
    need(second_out->map_attempt==1&&second_out->map_ok==1&&second_out->map_rw_verified==1&&second_out->unmap_ok==1&&
         second_out->unmap_error==0&&second_out->quarantine==1&&second_out->rw_reset_ok==1,"PBP exact sequential epoch pool");
    need(bounds==5&&invalid==7&&busy==6&&overlap==1&&resetting==1&&stales==2&&zeroed==1&&lease_after_owner==1,"PBP exact primitive counters");
    std::cout<<"APC_PAYLOAD_POOL_REFERENCE "<<page<<' '<<slab<<' '<<mapped<<' '
        <<bounds<<' '<<invalid<<' '<<busy<<' '<<overlap<<' '<<resetting<<' '<<stales<<' '<<zeroed<<' '
        <<lease_after_owner<<' '<<out->map_attempt<<' '<<out->map_ok<<' '<<out->map_rw_verified<<' '<<out->ro_ok<<' '
        <<out->rw_reset_ok<<' '<<out->quarantine<<' '<<out->unmap_ok<<' '
        <<second_out->map_attempt<<' '<<second_out->map_ok<<' '<<second_out->map_rw_verified<<' '<<second_out->rw_reset_ok<<' '
        <<second_out->quarantine<<' '<<second_out->unmap_ok
        <<" private raw slab primitive only; no codec, owner quota or timing\n";
}
}
