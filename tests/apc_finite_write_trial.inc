// Source-only private benchmark draft. Include only inside ApcResidentBlockViewTestAccess
// after the exact reviewed owner_* helpers, behind a benchmark-only macro.
    // Exact deterministic distinct graph shapes. Every measured predicate has 1,029 unique edges.
    // Sparse uses the already-qualified anchor; D and H need their own native correctness proof.
    static Rows finite_rows(char shape,unsigned mask){
        if(shape=='U')return owner_oracle(mask);
        need(shape=='D'||shape=='H',"APC finite graph shape");
        Rows out;
        const auto put=[&](unsigned p,unsigned i,unsigned j){
            need(out.emplace(owner_term(p,i),owner_pred(p),owner_term(p,j)).second,"APC finite unique shape row");
        };
        for(unsigned p=0;p<2;++p){
            if(shape=='D'){
                // 32 subjects x 33 objects minus 27 diagonal cells = 1029.
                for(unsigned i=0;i<32;++i)for(unsigned j=0;j<33;++j)
                    if(!(i==j&&i<27))put(p,i,j);
            }else{
                // Two directional hubs of degree512 plus five exact low-degree edges.
                for(unsigned i=1;i<=512;++i){put(p,0,i);put(p,i,0);}
                put(p,8,17);put(p,17,8);put(p,1,2);put(p,2,3);put(p,3,4);
            }
            if(mask&(1u<<p)){
                need(out.erase({owner_term(p,8),owner_pred(p),owner_term(p,17)})==1&&
                     out.erase({owner_term(p,17),owner_pred(p),owner_term(p,8)})==1,"APC finite old exact swap");
                put(p,8,8);put(p,17,17);
            }
        }
        for(unsigned i=0;i<6144;++i)put(2,i,i);
        need(out.size()==8202,"APC finite shape size");return out;
    }
    static std::shared_ptr<const Graph> finite_anchor(char shape){
        if(shape=='U')return owner_anchor();
        const auto rows=finite_rows(shape,0);std::ostringstream text;
        for(const auto& [a,p,b]:rows)text<<a<<' '<<p<<' '<<b<<" .\n";
        std::istringstream in(text.str());auto g=Graph::build(in);g.freeze_inline_dictionary();
        need(g.size()==8202&&g.dictionary_view().size()<=65536&&g.buckets_.size()==3&&g.frozen_dictionary_&&
             g.dictionary_.empty()&&g.ids_.empty()&&g.statistics_.empty()&&!g.apc_read_shell()&&!g.on_disk()&&
             !g.has_dataset_blanks()&&g.canonical_terms_&&!g.wal_terms_.size()&&!g.disk_changes_.size()&&!g.disk_insertions_&&!g.overlay_estimates_,
             "APC finite shape bounded exact frozen anchor");
#ifdef TRIPLEBIT_PRIVATE_MEMORY_ENDPOINT_DELTA
        need(!g.frozen_endpoints_&&g.incoming_overrides_.empty(),"APC finite inline endpoint metadata");
#endif
        return std::make_shared<const Graph>(std::move(g));
    }
    static bool finite_check(const Graph& g,char shape,unsigned mask,std::size_t& fixed){
        const auto want=finite_rows(shape,mask);
        if(owner_read(g)!=want)return false;
        for(unsigned p:{0u,1u}){
            const auto pred=owner_pred(p);Rows filtered;
            for(const auto& row:want)if(std::get<1>(row)==pred)filtered.insert(row);
            for(bool os:{false,true}){
                auto rows=drain(g,{0,g.lookup(pred),0},os);
                if(lexical(g,rows)!=filtered||!std::is_sorted(rows.begin(),rows.end(),[&](const Triple& a,const Triple& b){
                    return os?std::tie(a[2],a[1],a[0])<std::tie(b[2],b[1],b[0]):std::tie(a[0],a[1],a[2])<std::tie(b[0],b[1],b[2]);}))return false;
                ++fixed;
            }
        }
        return true;
    }
    struct FiniteWriteSample {
        // Relative steady-clock nanoseconds after synchronized t0.
        // All four endpoint swaps retain exact degree and graph size.
        std::uint64_t wall{},burst{};
        std::array<std::uint64_t,2> accepted{};
        std::array<std::uint64_t,3> attempt_start{},build_start{},build_end{},publish_start{},publish_end{},attempt_end{};
        std::uint64_t reader_drain_start{},reader_drain_end{},reclaim_start{},reclaim_end{};
        std::array<unsigned,3> status{}; // 1 accepted, 2 stale, zero unused
        unsigned builds{},stales{},overlap{};
    };
    template<bool Measure,bool Diagnostic=false>
    static FiniteWriteSample finite_write_burst(char mode,char shape,unsigned winner,const std::shared_ptr<const Graph>& anchor,
                                               const std::array<std::string,2>& requests){
        using Clock=std::chrono::steady_clock;
        need(mode=='P'||mode=='M'||mode=='S',"APC finite mode");
        static_assert(!Diagnostic||Measure);
        Clock::time_point class_begin{};if constexpr(Measure)class_begin=Clock::now();const auto loser=1-winner;
        auto outcome=std::make_shared<Outcome>();auto pool=Pool::create(outcome);
        TypedOwner::Limits limits;limits.readers=3;limits.generations=3;limits.graph_triples=16384;
        auto owner=std::unique_ptr<TypedOwner>(new TypedOwner(limits,Store(anchor),anchor.get(),TypedOwner::TypedTag{}));
        auto ledger=owner->bridge_ledger_;
        auto initial=owner->version();
        std::optional<TypedOwner::ReadPin> old_pin(owner->pin()),first_pin,final_pin;
        need(initial.revision==0&&owner_read_pin(*old_pin).size()==8202,"APC finite actual V0");
        std::shared_ptr<const OwnerRoot> first_root;
        std::mutex mu;std::condition_variable cv;
        bool abort=false,held=false,start=false,finish=false,winner_done=false;
        std::array<bool,2> waiting{},reserved{},ready{};
        std::exception_ptr error;
        Clock::time_point t0;
        FiniteWriteSample r;
        const auto fail=[&]{
            std::lock_guard lk(mu);if(!error)error=std::current_exception();abort=true;cv.notify_all();
        };
        const auto wait=[&](std::unique_lock<std::mutex>& lk,auto predicate){
            if(!cv.wait_for(lk,std::chrono::seconds(10),[&]{return abort||predicate();}))
                throw std::runtime_error("APC finite barrier timeout");
            if(abort)throw std::runtime_error("APC finite peer aborted");
        };
        const auto tick=[&]{
            if constexpr(Measure){const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-t0).count();
                need(ns>0,"APC finite positive monotonic duration");return static_cast<std::uint64_t>(ns);}
            else return std::uint64_t{};
        };
        [[maybe_unused]] const auto phase=[&](){if constexpr(Diagnostic)return tick();else return std::uint64_t{};};
        const auto ack=[&](const auto& result,const auto& expected,unsigned rev){
            need(result.previous==expected&&result.current.revision==rev&&
                 result.current.epoch==initial.epoch&&result.changes.deleted==2&&result.changes.inserted==2,
                 "APC finite exact accepted ACK");
        };
        const auto reader=[&]{
            try{
                const auto& g=owner_read_pin(*old_pin);Graph::Cursor cursor;const auto p=g.lookup(owner_pred(0));
                cursor.reset(g,{0,p,0});Triple row{};std::vector<Triple> rows;rows.reserve(1029);
                need(cursor.next(row),"APC finite old first row");rows.push_back(row);
                {std::unique_lock lk(mu);held=true;cv.notify_all();wait(lk,[&]{return finish;});}
                if constexpr(Diagnostic)r.reader_drain_start=phase();
                while(cursor.next(row)){rows.push_back(row);need(rows.size()<=1029,"APC finite old cursor cap");}
                if constexpr(Diagnostic)r.reader_drain_end=phase();
                Rows expected;for(const auto& x:finite_rows(shape,0))if(std::get<1>(x)==owner_pred(0))expected.insert(x);
                need(rows.size()==1029&&lexical(g,rows)==expected,"APC finite actual held old cursor exact");
            }catch(...){fail();}
        };
        const auto worker=[&](unsigned actor){
            try{
                {std::unique_lock lk(mu);waiting[actor]=true;cv.notify_all();wait(lk,[&]{return start;});}
                // First two strict V0 attempts, or only winner in ordinary serial.
                if(mode!='S'||actor==winner){
                    const unsigned n=(actor==winner?0u:1u);
                    if constexpr(Diagnostic)r.attempt_start[n]=phase();
                    {
                        // The existing reserve uses try_lock on the owner writer.
                        // Both strict-V0 modes reserve deterministically winner then loser,
                        // before either staging call. No Busy/retry caused by reservation scheduling.
                        if(mode!='S'&&actor==loser){
                            std::unique_lock lk(mu);wait(lk,[&]{return reserved[winner];});
                        }
                        auto ticket=owner->bridge_reserve(requests[actor],initial,{});
                        {std::unique_lock lk(mu);reserved[actor]=true;cv.notify_all();
                         if(mode!='S')wait(lk,[&]{return reserved[0]&&reserved[1]&&(mode=='P'||actor==winner||ready[winner]);});}
                        if constexpr(Diagnostic)r.build_start[n]=phase();
                        auto candidate=owner_build(*owner,ticket,anchor,pool,{});
                        if constexpr(Diagnostic)r.build_end[n]=phase();
                        {std::unique_lock lk(mu);ready[actor]=true;cv.notify_all();
                         if(mode!='S')wait(lk,[&]{return ready[0]&&ready[1]&&(actor==winner||winner_done);});}
                        if(actor==winner){
                            if constexpr(Diagnostic)r.publish_start[n]=phase();
                            const auto result=owner->bridge_publish(ticket,candidate.image,candidate.lease,{});
                            r.accepted[winner]=tick();if constexpr(Diagnostic)r.publish_end[n]=r.accepted[winner];r.status[n]=1;
                            ack(result,initial,1);
                            first_root=candidate.root;first_pin.emplace(owner->pin());
                            need(owner_read_pin(*first_pin).size()==8202,"APC finite real V1 pin");
                            candidate={};owner->bridge_destroyed(ticket);
                        }else{
                            bool stale=false;
                            if constexpr(Diagnostic)r.publish_start[n]=phase();
                            try{(void)owner->bridge_publish(ticket,candidate.image,candidate.lease,{});}
                            catch(const TypedOwner::Stale&){stale=true;}
                            if constexpr(Diagnostic)r.publish_end[n]=phase();r.status[n]=2;
                            need(stale&&owner->version().revision==1,"APC finite real strict V0 stale");
                            owner->bridge_retire(ticket);const std::weak_ptr<const OwnerRoot> old_root=candidate.root;
                            const std::weak_ptr<const TypedOwner::Generation> old_image=candidate.image;
                            candidate={};need(old_root.expired()&&old_image.expired(),"APC finite stale candidate destroyed before credit");
                            owner->bridge_destroyed(ticket);
                        }
                    } // actual BridgeTicket releases slot/credits, before next retry
                    if constexpr(Diagnostic)r.attempt_end[n]=phase();
                    if(actor==winner){
                        {std::lock_guard lk(mu);winner_done=true;cv.notify_all();}
                        return;
                    }
                }
                // Only loser reaches here. In S there is no initial stale attempt.
                {std::unique_lock lk(mu);wait(lk,[&]{return winner_done;});}
                const unsigned n=mode=='S'?1u:2u;
                if constexpr(Diagnostic)r.attempt_start[n]=phase();
                const auto v1=owner->version();
                need(v1.revision==1&&v1.epoch==initial.epoch&&first_root&&first_pin.has_value(),"APC finite exact fresh V1");
                need(owner->bridge_snapshot().pending==0&&pool->snapshot().retained==1,"APC finite previous ticket cleanup and retained patch");
                {
                    auto ticket=owner->bridge_reserve(requests[actor],v1,{});
                    if constexpr(Diagnostic)r.build_start[n]=phase();
                    auto candidate=owner_build(*owner,ticket,anchor,pool,first_root);
                    if constexpr(Diagnostic)r.build_end[n]=phase();
                    if constexpr(Diagnostic)r.publish_start[n]=phase();
                    const auto result=owner->bridge_publish(ticket,candidate.image,candidate.lease,{});
                    r.accepted[loser]=tick();if constexpr(Diagnostic)r.publish_end[n]=r.accepted[loser];r.status[n]=1;ack(result,v1,2);
                    final_pin.emplace(owner->pin());candidate={};owner->bridge_destroyed(ticket);
                }
                if constexpr(Diagnostic){r.attempt_end[n]=phase();r.burst=r.attempt_end[n];}else if constexpr(Measure)r.burst=tick();
            }catch(...){fail();}
        };
        // Thread creation/launch remains outside burst time but inside direct wall.
        // Explicitly notify and join on partially created workers; no deadlock on creation failure.
        std::jthread rd,a,b;
        try{
            rd=std::jthread(reader);a=std::jthread(worker,0);b=std::jthread(worker,1);
            {std::unique_lock lk(mu);wait(lk,[&]{return held&&waiting[0]&&waiting[1];});if constexpr(Measure)t0=Clock::now();start=true;cv.notify_all();}
            a.join();b.join();
            {std::unique_lock lk(mu);if(error)std::rethrow_exception(error);finish=true;cv.notify_all();}
            rd.join();
            {std::lock_guard lk(mu);if(error)std::rethrow_exception(error);}
        }catch(...){
            auto e=std::current_exception();
            {std::lock_guard lk(mu);abort=true;finish=true;cv.notify_all();}
            if(a.joinable())a.join();if(b.joinable())b.join();if(rd.joinable())rd.join();
            std::rethrow_exception(e);
        }
        // No result-time output, full exact RDF verification outside burst clock.
        need(first_pin&&final_pin&&owner->version().revision==2&&
             owner->bridge_snapshot().pending==0&&owner->bridge_snapshot().retained_credit==2*TypedOwner::bridge_ticket_credit&&
             pool->snapshot().retained==2,"APC finite accepted work/retained roots");
        std::size_t fixed=0;
        need(finite_check(owner_read_pin(*old_pin),shape,0,fixed)&&finite_check(owner_read_pin(*first_pin),shape,1u<<winner,fixed)&&
             finite_check(owner_read_pin(*final_pin),shape,3,fixed)&&fixed==12,"APC finite exact old/V1/V2 complete RDF and ordered SO/OS");
        for(const auto status:r.status){if(status){++r.builds;if(status==2)++r.stales;}}
        need(r.status==(mode=='S'?std::array<unsigned,3>{1,1,0}:std::array<unsigned,3>{1,2,1}),"APC finite actual exact status sequence");
        if constexpr(Measure)need(r.burst&&r.accepted[0]&&r.accepted[1]&&r.accepted[0]<=r.burst&&r.accepted[1]<=r.burst,"APC finite exact accepted timestamps");
        if constexpr(Diagnostic){for(unsigned i=0;i<r.builds;++i)
            need(r.attempt_start[i]<=r.build_start[i]&&r.build_start[i]<r.build_end[i]&&r.build_end[i]<=r.publish_start[i]&&r.publish_start[i]<=r.publish_end[i]&&
                 r.publish_end[i]<=r.attempt_end[i]&&r.attempt_end[i]<=r.burst,"APC finite chrono");
        // Diagnostic interval witness only: P permits overlap, not a guarantee of it.
        r.overlap=mode!='S'&&r.build_start[0]<r.build_end[1]&&r.build_start[1]<r.build_end[0];
        need(mode=='P'||!r.overlap,"APC finite serial no initial build overlap");}
        // Last lease releases actual two patches while old V0 remains pinned; then old owner/anchor scope ends.
        if constexpr(Diagnostic)r.reclaim_start=phase();
        first_root.reset();first_pin.reset();final_pin.reset();owner.reset();
        need(pool->snapshot().retained==0&&pool->snapshot().reserved==0&&ledger->retained==0&&ledger->reserved==0,
             "APC finite actual physical/logical credit retirement");
        std::weak_ptr<Pool> weak=pool;pool.reset();
        need(weak.expired()&&outcome->unmap_ok==1&&outcome->unmap_error==0,"APC finite exact pool unmap");
        old_pin.reset();
        if constexpr(Diagnostic){r.reclaim_end=phase();need(r.burst<=r.reader_drain_start&&r.reader_drain_start<=r.reader_drain_end&&r.reader_drain_end<=r.reclaim_start&&r.reclaim_start<=r.reclaim_end,"APC finite diagnostic lifetime chrono");}
        if constexpr(Measure){const auto wall=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-class_begin).count();
            need(wall>0&&static_cast<std::uint64_t>(wall)>=r.burst,"APC finite direct wall bound");r.wall=static_cast<std::uint64_t>(wall);}
        return r;
    }
    template<bool Diagnostic=false>
    static void finite_write_timing(char mode,char shape){
        using Clock=std::chrono::steady_clock;constexpr unsigned samples=128;
        const auto begin=Clock::now();auto anchor=finite_anchor(shape);const std::array<std::string,2> requests{owner_request(0),owner_request(1)};
        std::array<FiniteWriteSample,samples> results{};
        for(unsigned i=0;i<samples;++i)results[i]=finite_write_burst<true,Diagnostic>(mode,shape,i%2,anchor,requests);
        anchor.reset();const auto total=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-begin).count();
        need(total>0,"APC finite complete direct class wall");
        std::cout<<"APC_FINITE_WRITE_V2 "<<(Diagnostic?1:0)<<' '<<mode<<' '<<shape<<' '<<samples<<' '<<total<<'\n';
        for(unsigned i=0;i<samples;++i){
            const auto& r=results[i];std::cout<<"B "<<i<<' '<<i%2<<' '<<r.builds<<' '<<r.stales<<' '<<r.overlap<<' '<<r.wall<<' '<<r.burst
                      <<' '<<r.accepted[0]<<' '<<r.accepted[1];
            for(auto status:r.status)std::cout<<' '<<status;
            if constexpr(Diagnostic){for(unsigned k=0;k<3;++k)std::cout<<' '<<r.attempt_start[k]<<' '<<r.build_start[k]<<' '<<r.build_end[k]<<' '<<r.publish_start[k]<<' '<<r.publish_end[k]<<' '<<r.attempt_end[k];
                std::cout<<' '<<r.reader_drain_start<<' '<<r.reader_drain_end<<' '<<r.reclaim_start<<' '<<r.reclaim_end;}
            std::cout<<" 2 4 4 8202 1029 12 1\n";
        }
        std::cout<<"APC_FINITE_WRITE_END "<<mode<<' '<<shape<<' '<<samples<<'\n';std::cout.flush();need(bool(std::cout),"APC finite complete output");
    }
    static void finite_write_correctness(char shape){
        // No benchmark clock is read in the native correctness instantiation; the bounded barrier remains.
        auto anchor=finite_anchor(shape);const std::array<std::string,2> requests{owner_request(0),owner_request(1)};
        for(char mode:{'P','M','S'})for(unsigned winner:{0u,1u}){
            const auto r=finite_write_burst<false>(mode,shape,winner,anchor,requests);
            std::cout<<"APC_FINITE_WRITE_CORRECT "<<shape<<' '<<mode<<' '<<winner<<' '<<r.builds<<' '<<r.stales
                     <<" 2 4 4 8202 1029 12 1\n";
        }
    }
