// Private build-only qualification. Apply friend-only.patch consistently
// to a fresh copy for every TU. Product header and ABI remain unchanged.
#include "storage/graph.hpp"
#include "storage/memory_session.hpp"
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <tuple>
#include <vector>
namespace {
using triplebit::Id;
using triplebit::Store;
using Lex=std::array<std::string,3>;
using Facts=std::set<Lex>;
void need(bool b,const char* s){if(!b)throw std::runtime_error(s);}
std::string nt(const Facts& facts){std::string body;for(auto& r:facts)body+=r[0]+" "+r[1]+" "+r[2]+" .\n";return body;}
std::string pred(unsigned i){return std::string("<urn:p")+char('a'+i)+">";}
const std::string A="<urn:a>", B="<urn:b>", X="<urn:x>", Y="<urn:y>";
using Degree=std::map<Id,Id>;
using Logical=std::map<Id,Degree>;
}
namespace triplebit::detail {
struct PostingDeltaTestAccess {
    using Map=Graph::Postings;
    static Degree inspect(const Graph::Posting& p){
        Degree out;
        Graph::Posting::Iterator it;
        std::uint64_t total=0;
        Id last=0;
        for(std::size_t rank=0;rank<p.size();++rank){
            auto id=it.next(p);
            need(id>last,"posting order");
            const auto count=p.bits.empty()?p.entries.at(rank).second:p.counts.at(rank);
            need(count&&p.degree(id)==count&&out.emplace(id,count).second,"posting count");
            total+=count;last=id;
        }
        need(it.next(p)==0&&total==p.total,"posting total");
        return out;
    }
    static Logical logical(const Map& map){
        Logical r;
        for(const auto& [id,p]:map){need(id&&p.size(),"invalid endpoint");r.emplace(id,inspect(p));}
        return r;
    }
    static void oracle(const Graph& g,const Facts& f){
        Logical out,in;
        for(const auto& t:f){
            auto s=g.lookup(t[0]),p=g.lookup(t[1]),o=g.lookup(t[2]);
            need(s&&p&&o,"missing lexical id");
            ++out[s][p];++in[o][p];
        }
        need(logical(g.outgoing_)==out&&logical(g.incoming_)==in&&g.size()==f.size(),"exact independent RDF postings");
        for(bool incoming:{false,true}){
            auto& want=incoming?in:out;
            for(const auto& [endpoint,predicates]:want){
                for(auto [p,n]:predicates)
                    need(g.eager_count(incoming?0:endpoint,p,incoming?endpoint:0)==n,"eager degree mismatch");
                Facts expected,found;
                for(const auto& t:f)
                    if(g.lookup(t[incoming?2:0])==endpoint)expected.insert(t);
                Graph::Cursor c;Triple triple;
                c.reset(g,incoming?Triple{0,0,endpoint}:Triple{endpoint,0,0});
                while(c.next(triple))
                    need(found.insert({std::string(g.term(triple[0])),std::string(g.term(triple[1])),std::string(g.term(triple[2]))}).second,"duplicate cursor");
                need(found==expected,"exact endpoint cursor");
            }
        }
    }
    static Graph build(const Facts& f){std::istringstream in(nt(f));return Graph::build(in);}
    static Graph::Posting& at(Graph& g,bool incoming,const std::string& term){
        auto& map=incoming?g.incoming_:g.outgoing_;
        auto i=map.find(g.lookup(term));need(i!=map.end(),"posting missing");return i->second;
    }
    struct BufferIdentity {
        std::uintptr_t entries,bits,counts;
        std::uint64_t first_group;
        std::vector<std::uint8_t> encoded;
    };
    static BufferIdentity identity(const Graph::Posting& p){
        return {reinterpret_cast<std::uintptr_t>(p.entries.data()),
                reinterpret_cast<std::uintptr_t>(p.bits.data()),
                reinterpret_cast<std::uintptr_t>(p.counts.data()),p.first_group,p.bits};
    }
    static void unchanged_buffer(const Graph::Posting& p,const BufferIdentity& i){
#ifdef TRIPLEBIT_PRIVATE_MEMORY_POSTING_DEGREE_ONLY
        auto j=identity(p);
        need(j.entries==i.entries&&j.bits==i.bits&&j.counts==i.counts&&j.first_group==i.first_group&&j.encoded==i.encoded,"degree-only edit reallocated or resealed");
#else
        // For the prior generic merge, a new nonempty vector is allocated
        // while the old one remains alive, hence a different buffer address.
        auto j=identity(p);
        need(p.bits.empty()?j.entries!=i.entries:j.counts!=i.counts,"unexpected generic merge identity");
#endif
    }
    static void exact_edit(Graph& next,const Facts& old,const Lex& row,Store::Edit edit,
                           bool protect_buffers){
        auto prior=next;auto full=next;auto want=old;
        const bool ins=edit==Store::Edit::Insert;
        need(ins?want.insert(row).second:want.erase(row)==1,"actual edit fixture");
        auto so=identity(at(next,false,A));auto os=identity(at(next,true,X));
        Graph::PostingDelta delta;
        std::istringstream d(nt(Facts{row})),f(nt(Facts{row}));
        need(next.apply_changes(d,edit,nullptr,{},&delta)==1&&full.apply_changes(f,edit)==1,"exact receipt");
        need(logical(next.outgoing_)==logical(prior.outgoing_)&&logical(next.incoming_)==logical(prior.incoming_),"index changed before apply");
        need(next.apply_posting_delta(delta,{}),"unexpected fallback");
        full.rebuild_postings();
        oracle(next,want);oracle(full,want);oracle(prior,old);
        if(protect_buffers){
            unchanged_buffer(at(next,false,A),so);unchanged_buffer(at(next,true,X),os);
        }
    }
    static void scenario(unsigned n){
        Facts f;
        for(unsigned i=0;i<n;++i)f.insert({A,pred(i),X});
        f.insert({A,pred(0),Y});f.insert({B,pred(0),X});
        auto g=build(f);
        // Actual encoding and first rank verified, not inferred from lexical order.
        for(bool incoming:{false,true}){
            auto& p=at(g,incoming,incoming?X:A);
            Graph::Posting::Iterator it;
            need(it.next(p)==g.lookup(pred(0))&&p.degree(g.lookup(pred(0)))==2,"first predicate precondition");
            need((!p.bits.empty())==(n>=8),"compressed/literal precondition");
        }
        oracle(g,f);
        const Lex row{A,pred(0),X};
        exact_edit(g,f,row,Store::Edit::Delete,true);
        auto removed=f;removed.erase(row);
        exact_edit(g,removed,row,Store::Edit::Insert,true);
        oracle(g,f);
        // A degree reaching zero must remove membership; a missing predicate
        // must be created; the generic merge path must remain authoritative.
        if(n>1){
            const Lex last{A,pred(n-1),X};
            exact_edit(g,f,last,Store::Edit::Delete,false);
            auto after=f;after.erase(last);
            exact_edit(g,after,last,Store::Edit::Insert,false);
        }
        // A positive non-first existing rank remains correct via generic merge.
        if(n>2){
            auto extra=f;
            extra.insert({A,pred(1),Y});extra.insert({B,pred(1),X});
            auto other=build(extra);
            exact_edit(other,extra,{A,pred(1),X},Store::Edit::Delete,false);
        }
    }
    static void invalid_and_caps(){
        const Facts f{{A,pred(0),X},{A,pred(0),Y},{B,pred(0),X}};
        auto g=build(f);auto original=g;
        auto a=g.lookup(A),p=g.lookup(pred(0));
        // True unchanged operations never create a delta, and net-zero
        // ordered changes preserve the old posting buffers without allocation.
        Graph::PostingDelta noop;
        auto old_so=identity(at(g,false,A));auto old_os=identity(at(g,true,X));
        std::istringstream dup(nt(Facts{{A,pred(0),X}})),
                           missing(nt(Facts{{A,pred(0),"<urn:missing>"}}));
        need(g.apply_changes(dup,Store::Edit::Insert,nullptr,{},&noop)==0&&
             g.apply_changes(missing,Store::Edit::Delete,nullptr,{},&noop)==0&&
             noop.size==0&&g.apply_posting_delta(noop,{}),"true no-op should not touch posting");
        need(identity(at(g,false,A)).entries==old_so.entries&&identity(at(g,true,X)).entries==old_os.entries,"no-op changed buffers");
        Graph::PostingDelta net;
        std::istringstream del(nt(Facts{{A,pred(0),X}})),ins(nt(Facts{{A,pred(0),X}}));
        need(g.apply_changes(del,Store::Edit::Delete,nullptr,{},&net)==1&&
             g.apply_changes(ins,Store::Edit::Insert,nullptr,{},&net)==1&&
             g.apply_posting_delta(net,{}),"net-zero actual receipts");
        need(identity(at(g,false,A)).entries==old_so.entries&&identity(at(g,true,X)).entries==old_os.entries,"net-zero changed buffers");
        oracle(g,f);oracle(original,f);
        // The candidate cannot skip old-total validation on the fast shape.
        ++g.outgoing_.at(a).total;
        Graph::PostingDelta corrupt;
        corrupt.size=1;corrupt.entries[0]={false,a,p,1};
        bool rejected=false;
        try{(void)g.apply_posting_delta(corrupt,{});}
        catch(const std::logic_error& e){rejected=std::string(e.what())=="posting delta old total mismatch";}
        need(rejected,"old total mismatch not rejected");
        // Overflow remains a generic-path failure, never a fast mutation.
        g=original;
        auto& post=g.outgoing_.at(a);post.entries[0].second=std::numeric_limits<Id>::max();post.total=std::numeric_limits<Id>::max();
        Graph::PostingDelta over;over.size=1;over.entries[0]={false,a,p,1};
        rejected=false;
        try{(void)g.apply_posting_delta(over,{});}
        catch(const std::logic_error& e){rejected=std::string(e.what())=="posting delta degree overflow";}
        need(rejected,"degree overflow not rejected");
        // Cancellation and explicit collection-disabled path retain their old behavior.
        g=original;Graph::PostingDelta stop_delta;stop_delta.size=1;stop_delta.entries[0]={false,a,p,1};
        std::stop_source stop;stop.request_stop();rejected=false;
        try{(void)g.apply_posting_delta(stop_delta,stop.get_token());}
        catch(const std::runtime_error& e){rejected=std::string(e.what())=="query cancelled";}
        need(rejected,"cancel not rejected");oracle(g,f);oracle(original,f);
        Graph::PostingDelta disabled;disabled.eligible=false;
        need(!g.apply_posting_delta(disabled,{}),"collection-disabled changed");
        oracle(g,f);
    }
};
}
int main(){try{
    std::string start;need(static_cast<bool>(std::getline(std::cin,start))&&start=="START","expected START");
    std::cout<<"READY posting-degree-test-v1\n"<<std::flush;
    triplebit::detail::PostingDeltaTestAccess::scenario(1);
    triplebit::detail::PostingDeltaTestAccess::scenario(3);
    triplebit::detail::PostingDeltaTestAccess::scenario(12);
    triplebit::detail::PostingDeltaTestAccess::invalid_and_caps();
    std::cout<<"PASS exact degree-only posting, buffers, generic fallback and invariants\n"<<std::flush;
    std::string gate;need(static_cast<bool>(std::getline(std::cin,gate))&&gate=="EXIT","expected EXIT");
    return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
