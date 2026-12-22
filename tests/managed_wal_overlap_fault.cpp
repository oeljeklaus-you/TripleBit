#include "triplebit.hpp"
#include "storage/recovery_test.hpp"
#include <array>
#include <cerrno>
#include <csignal>
#include <filesystem>
#include <fstream>
#include <functional>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <system_error>
#include <vector>
#include <fcntl.h>
#include <sys/vfs.h>
#include <sys/wait.h>
#include <unistd.h>
using namespace triplebit;
using detail::RecoveryStage;
namespace fs=std::filesystem;
constexpr std::size_t budget=1024*1024;
void check(bool valid,const char* why){if(!valid) throw std::runtime_error(why);}
auto bytes(const fs::path& p) {
    std::ifstream input(p,std::ios::binary);
    check(input.is_open(),"failed to read file");
    return std::string(std::istreambuf_iterator<char>(input),{});
}
auto files(const fs::path& p) {
    std::set<std::string> out;
    for (const auto& e:fs::directory_iterator(p)) out.insert(e.path().filename().string());
    return out;
}
bool ask(const fs::path& root,const char* text){
    std::istringstream input(text);
    return DatasetStore::open_disk(root,budget).ask(parse_query(input));
}
void edit(const fs::path& root,const char* text,Store::Edit mode) {
    auto tx=DatasetStore::begin_graph_edits(root,budget);
    for (auto graph:{"","<urn:other>"}) {
        std::istringstream input(text);
        check(tx.apply(graph,input,mode)==1,"unexpected effective edit");
    }
    const auto changes=tx.commit();
    check(changes.inserted+changes.deleted==2,"commit not acknowledged");
}
void fill(const fs::path& f, bool one_page) {
    auto fd=::open(f.c_str(),O_CREAT|O_EXCL|O_WRONLY,0600);
    check(fd>=0,"filler create");
    std::array<char,65536> data{};
    std::size_t allocated=0;
    int code=0;
    while(allocated<8*budget) {
        auto n=::write(fd,data.data(),data.size());
        if(n<0){code=errno;break;}
        check(n>0,"filler made no progress");
        allocated+=static_cast<std::size_t>(n);
    }
    check(::close(fd)==0 && code==ENOSPC,"kernel did not return ENOSPC");
    if(one_page) {
        struct statfs s{};
        check(::statfs(f.c_str(),&s)==0 && s.f_bavail==0,"not full");
        fs::resize_file(f,allocated-static_cast<std::uintmax_t>(s.f_bsize));
        check(::statfs(f.c_str(),&s)==0 && s.f_bavail==1,"expected exactly one free page");
    }
}
thread_local const std::function<void(RecoveryStage)>* event;
void install(const std::function<void(RecoveryStage)>& hook) {
    event=&hook;
    detail::recovery_test_hook=[](RecoveryStage p){(*event)(p);};
}
// Fill the volume only after the new receipt page and both WAL components
// have been synced, but before writing the replacement HEAD. No synthetic
// error is injected: the engine must encounter a real kernel ENOSPC.
void recorded_late(const fs::path& volume) {
    const auto root=volume/"store", filler=volume/"filler";
    Dataset initial(Store{});
    initial.add_graph("<urn:other>",Store{});
    DatasetStore::create(root,initial);
    const auto key=[](unsigned n) {
        const std::string_view digits="0123456789abcdef";
        std::string id(32,'0');
        id[30]=digits.at(n/16); id[31]=digits.at(n%16);
        return id;
    };
    const std::string digest(64,'a');
    using Receipt=DatasetStore::RecordedWrite;
    const auto equivalent=[](const Receipt& a,const Receipt& b) {
        return a.digest==b.digest && a.previous_version==b.previous_version &&
               a.committed_version==b.committed_version &&
               a.changes.inserted==b.changes.inserted && a.changes.deleted==b.changes.deleted;
    };
    const auto submit=[&](unsigned n,bool write,std::string_view fingerprint) {
        auto tx=DatasetStore::begin(root);
        if(n==0) {
            std::istringstream seed(R"(INSERT DATA {
                <urn:seed> <urn:p> "old" .
                GRAPH <urn:other> { <urn:seed> <urn:q> "old" }
            })");
            tx.apply_sparql(seed);
        } else if(write) {
            std::istringstream request(R"(INSERT DATA {
                _:shared <urn:p> "default" .
                GRAPH <urn:other> { _:shared <urn:q> "named" }
            })");
            tx.apply_sparql(request);
        }
        return tx.commit_recorded(key(n),fingerprint);
    };
    std::vector<Receipt> receipts;
    for(unsigned n=0;n<40;++n) receipts.push_back(submit(n,false,digest));
    DatasetStore::vacuum(root);
    const auto old_head=bytes(root/"HEAD");
    const auto old_version=DatasetStore::committed_version(root);
    const auto prior=files(root);
    std::set<std::string> staged;
    unsigned reached=0;
    const std::function<void(RecoveryStage)> hook=[&](RecoveryStage stage) {
        if(stage!=RecoveryStage::DatasetWriteComponentsSynced) return;
        ++reached;
        check(bytes(root/"HEAD")==old_head,"old HEAD must still be visible at fault");
        auto current=files(root);
        unsigned wal=0,pages=0;
        for(const auto& name:current) {
            if(prior.contains(name)) continue;
            staged.insert(name);
            wal += name.ends_with(".txn");
            pages += name.ends_with(".tbp");
        }
        check(wal==2 && pages>=1,"both WAL components and a receipt page must be staged");
        fill(filler,false);
    };
    install(hook);
    bool enospc=false;
    try { (void)submit(40,true,digest); }
    catch(const std::system_error& error) { enospc=error.code()==std::errc::no_space_on_device; }
    detail::recovery_test_hook=nullptr;
    check(enospc && reached==1 && bytes(root/"HEAD")==old_head,"late ENOSPC changed committed HEAD");
    const auto count_rows=[&](const fs::path& path,const char* query) {
        std::istringstream input(query);
        std::size_t count=0;
        DatasetStore::open_disk(path,budget).select(parse_query(input),[&](const auto&){++count;});
        return count;
    };
    const auto verify=[&](const fs::path& path,bool committed) {
        const auto usage=DatasetStore::write_receipt_usage(path);
        check(usage.used==receipts.size() && DatasetStore::verify(path)==2,"wrong receipt count or graph inventory");
        for(unsigned n=0;n<receipts.size();++n) {
            const auto observed=DatasetStore::recorded_write(path,key(n));
            check(observed && equivalent(*observed,receipts[n]),"a committed receipt changed");
        }
        check(bool(DatasetStore::recorded_write(path,key(40)))==committed,"wrong target receipt state");
        const unsigned expected=committed?1:0;
        check(count_rows(path,"SELECT * { ?s ?p ?o }")==1+expected &&
              count_rows(path,"SELECT * { GRAPH <urn:other> { ?s ?p ?o } }")==1+expected &&
              ask(path,R"(ASK { <urn:seed> <urn:p> "old" . GRAPH <urn:other> { <urn:seed> <urn:q> "old" } })") &&
              count_rows(path,R"(SELECT ?s { ?s <urn:p> "default" . GRAPH <urn:other> { ?s <urn:q> "named" } })")==expected,
              "wrong reopened graph contents or shared blank identity");
    };
    verify(root,false);
    check(DatasetStore::committed_version(root)==old_version,"failed commit changed catalog version");
    check(fs::remove(filler),"remove filler");
    const auto saved=submit(40,true,digest);
    check(saved.previous_version==old_version && saved.committed_version==DatasetStore::committed_version(root) &&
          saved.changes.inserted==2 && saved.changes.deleted==0,"retry did not commit the exact two edits");
    receipts.push_back(saved);
    const auto new_head=bytes(root/"HEAD");
    check(equivalent(saved,submit(40,true,digest)) && bytes(root/"HEAD")==new_head,
          "same id and digest must not publish another blank node");
    bool mismatch=false;
    try { (void)submit(40,true,std::string(64,'b')); }
    catch(const std::invalid_argument&) { mismatch=true; }
    check(mismatch && bytes(root/"HEAD")==new_head,"changed digest was accepted");
    verify(root,true);
    DatasetStore::vacuum(root);
    for(const auto& name:staged)
        check(!fs::exists(root/name),"failed commit left an orphan after vacuum");
    verify(root,true);
    const auto backup=volume/"backup", restored=volume/"restored";
    DatasetStore::backup(root,backup);
    DatasetStore::restore(backup,restored);
    verify(restored,true);
    std::cout<<"late: confirmed two synced WAL components and receipt page before real ENOSPC; "
                "unchanged old HEAD, 40 prior receipts, retry exactly once, 41 restored receipts, two old quads and two shared-blank quads\n";
}
int main(int argc,char** argv) try {
    check(argc==3,"isolated scratch volume and mode required");
    const fs::path volume(argv[1]);
    std::string_view mode(argv[2]);
    check(mode=="zero" || mode=="one" || mode=="before" || mode=="after" || mode=="late","unknown test mode");
    struct statfs st{};
    check(::statfs(volume.c_str(),&st)==0 && st.f_type==0x01021994 &&
          static_cast<std::uint64_t>(st.f_blocks)*st.f_bsize==8*budget && fs::is_empty(volume),
          "scratch volume must be a dedicated fresh 8 MiB tmpfs");
    if(mode=="late") { recorded_late(volume); return 0; }
    auto root=volume/"store";
    auto filler=volume/"filler";
    Dataset initial(Store{});
    initial.add_graph("<urn:other>",Store{});
    DatasetStore::create(root,initial);
    // The net prefix cancels entirely in both graphs. A different fixture
    // retains one net operation when testing partial installation.
    edit(root,"<urn:mix> <urn:p> <urn:o> .",Store::Edit::Insert);
    edit(root,"<urn:mix> <urn:p> <urn:o> .",Store::Edit::Delete);
    if(mode=="zero" || mode=="one")
        edit(root,"<urn:prefix> <urn:p> <urn:o> .",Store::Edit::Insert);
    const auto append=[&] { edit(root,"<urn:tail> <urn:p> <urn:o> .",Store::Edit::Insert); };
    if(mode=="zero" || mode=="one") {
        std::string acknowledged_head;
        std::set<std::string> before;
        const std::function<void(RecoveryStage)> hook=[&](RecoveryStage stage){
            if(stage!=RecoveryStage::DatasetWalCompactionStaged) return;
            append();
            acknowledged_head=bytes(root/"HEAD");
            before=files(root);
            fill(filler,mode=="one");
        };
        install(hook);
        bool enospc=false;
        try { DatasetStore::compact_wal(root,budget); }
        catch(const std::system_error& error){ enospc=error.code()==std::errc::no_space_on_device; }
        detail::recovery_test_hook=nullptr;
        check(enospc && !acknowledged_head.empty() && acknowledged_head==bytes(root/"HEAD") &&
              before==files(root) && DatasetStore::health(root).wal_segments==8,
              "failed installation changed acknowledged HEAD or file set");
        check(fs::remove(filler) && DatasetStore::compact_wal(root,budget)==2,"retry");
    } else {
        const auto pid=::fork();
        check(pid>=0,"fork");
        if(pid==0) {
            const std::function<void(RecoveryStage)> hook=[&](RecoveryStage stage) {
                if(stage==RecoveryStage::DatasetWalCompactionStaged) {
                    detail::recovery_test_hook=nullptr;
                    append();
                    install(*event);
                } else if ((stage==RecoveryStage::DatasetBeforePublish && mode=="before") ||
                           (stage==RecoveryStage::DatasetPublished && mode=="after")) {
                    ::kill(::getpid(),SIGKILL);
                }
            };
            install(hook);
            try {DatasetStore::compact_wal(root,budget);} catch(...){::_exit(2);}
            ::_exit(3);
        }
        int status=0;
        check(::waitpid(pid,&status,0)==pid && WIFSIGNALED(status) && WTERMSIG(status)==SIGKILL &&
              DatasetStore::health(root).wal_segments==(mode=="before" ? 6U : 2U),
              "unexpected crash boundary or old/new WAL count");
    }
    check(ask(root,"ASK { <urn:tail> <urn:p> <urn:o> . GRAPH <urn:other> { <urn:tail> <urn:p> <urn:o> } }") &&
          !ask(root,"ASK { <urn:mix> <urn:p> <urn:o> }") && DatasetStore::verify(root)==2,"wrong reopened graph contents");
    DatasetStore::vacuum(root);
    check(ask(root,"ASK { GRAPH <urn:other> { <urn:tail> <urn:p> <urn:o> } }"),"vacuum lost rebound suffix");
    std::cout<<mode<<": exact acknowledged append persisted and vacuum retained live contents\n";
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
