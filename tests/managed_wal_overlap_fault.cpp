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
int main(int argc,char** argv) try {
    check(argc==3,"isolated scratch volume and mode required");
    const fs::path volume(argv[1]);
    std::string_view mode(argv[2]);
    check(mode=="zero" || mode=="one" || mode=="before" || mode=="after","unknown test mode");
    struct statfs st{};
    check(::statfs(volume.c_str(),&st)==0 && st.f_type==0x01021994 &&
          static_cast<std::uint64_t>(st.f_blocks)*st.f_bsize==8*budget && fs::is_empty(volume),
          "scratch volume must be a dedicated fresh 8 MiB tmpfs");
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
