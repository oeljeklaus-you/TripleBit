#include "triplebit.hpp"
#include "storage/recovery_test.hpp"
#include "storage/receipt_archive.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <map>
#include <set>
#include <functional>
#include <csignal>
#include <sys/wait.h>
#include <unistd.h>
using namespace triplebit;
using detail::RecoveryStage;
namespace fs=std::filesystem;
using Policy=DatasetStore::VacuumPolicy;
void require(bool value,const char* reason){if(!value)throw std::runtime_error(reason);}
struct Scratch{
    fs::path root;
    Scratch(){auto n=(fs::temp_directory_path()/"triplebit-cold-gc-XXXXXX").string();
        auto* p=::mkdtemp(n.data());if(!p)throw std::runtime_error("scratch");root=p;}
    ~Scratch(){std::error_code ignored;fs::remove_all(root,ignored);}
};
std::string key(unsigned n){std::ostringstream s;s<<std::hex<<std::setw(32)<<std::setfill('0')<<n;return s.str();}
constexpr auto query="INSERT DATA { <urn:fixed> <urn:p> <urn:o> }";
auto record(const fs::path& live,unsigned n){
    std::istringstream in(query);
    return DatasetStore::update_recorded_at(live,in,key(n),std::string(64,'b'),DatasetStore::committed_version(live));
}
struct Prepared {fs::path backup,candidate;std::string version,archive,segment;};
Prepared prepare(const fs::path& root,const fs::path& live,std::string tag){
    Prepared p{root/(tag+"-backup"),root/(tag+"-candidate"),DatasetStore::committed_version(live),{},{}};
    p.archive=DatasetStore::backup_with_archive_id(live,p.backup,p.version).archive_id;
    p.segment=DatasetStore::stage_write_receipt_segment(live,p.version,p.backup,p.archive,p.candidate).segment_id;return p;
}
auto rotate(const fs::path& live,const Prepared& p) {
    return DatasetStore::rotate_write_receipts(live,p.version,p.backup,p.archive,p.candidate,p.segment);
}
std::string bytes(const fs::path& p){
    std::ifstream in(p,std::ios::binary);require(in.good(),"read expected file");
    return std::string(std::istreambuf_iterator<char>(in),{});
}
auto inventory(const fs::path& root) {
    std::map<std::string,std::uintmax_t> result;
    for(const auto& item:fs::directory_iterator(root))
        if(fs::is_regular_file(item.symlink_status())) result[item.path().filename().string()]=item.file_size();
    return result;
}
auto cold_names(const fs::path& root){
    std::set<std::string> names;
    for(const auto& item:fs::directory_iterator(root)){
        auto n=item.path().filename().string();
        if(n.starts_with("cold-receipt-leaf-") || n.starts_with("cold-receipt-segment-")) names.insert(n);
    }
    return names;
}
thread_local RecoveryStage stop_stage;
void stop_at(RecoveryStage stage){if(stage==stop_stage)::raise(SIGSTOP);}
pid_t launch(const std::function<void()>& fn,RecoveryStage stage){
    const auto pid=::fork();require(pid>=0,"fork");
    if(pid==0){stop_stage=stage;detail::recovery_test_hook=stop_at;
        try{fn();::_exit(0);}catch(...){::_exit(19);}}
    int status=0;
    require(::waitpid(pid,&status,WUNTRACED)==pid && WIFSTOPPED(status),"required child boundary not witnessed");
    return pid;
}
void finish(pid_t pid,bool kill){
    int status=0;require(::kill(pid,kill?SIGKILL:SIGCONT)==0,"signal");
    require(::waitpid(pid,&status,0)==pid,"wait");
    require(kill?(WIFSIGNALED(status)&&WTERMSIG(status)==SIGKILL):(WIFEXITED(status)&&WEXITSTATUS(status)==0),"child outcome");
}
void assert_deferred(const fs::path& live,const std::string& version){
    const auto saved=inventory(live);
    auto preview=DatasetStore::preview_vacuum_cold_at(live,version,Policy::VerifyBeforeExclusiveLocks);
    require(preview.deferred && preview.reclaimable_files==0,"pinned reader preview should defer");
    auto result=DatasetStore::vacuum_cold_at(live,version,Policy::VerifyBeforeExclusiveLocks);
    require(result.deferred && result.removed_files==0 && inventory(live)==saved,"pinned reader lost files");
    bool busy=false;
    try{DatasetStore::vacuum_cold_at(live,version,Policy::VerifyUnderExclusiveLocks);}
    catch(const std::system_error& e){busy=e.code()==std::errc::resource_unavailable_try_again;}
    require(busy && inventory(live)==saved,"exclusive vacuum must refuse pinned reader");
}
int main() try{
    Scratch s; const auto live=s.root/"live";
    DatasetStore::create(live,Dataset{Store{}});
    // A conventional managed catalog must not delete a recognized object
    // even if a valid orphan segment was copied into its root.
    const auto legacy=s.root/"legacy";
    DatasetStore::create(legacy,Dataset{Store{}});
    const auto legacy_version=DatasetStore::committed_version(legacy);
    const std::vector<detail::receipt_page::Entry> synthetic{{key(999),{std::string(64,'c'),"1-1","1-2",{0,0}}}};
    (void)detail::receipt_archive::stage(legacy,legacy_version,synthetic);
    const auto legacy_cold=cold_names(legacy);
    DatasetStore::vacuum(legacy);
    require(legacy_cold.size()==2 && cold_names(legacy)==legacy_cold,"ordinary catalog garbage namespace");
    bool denied=false;
    try{DatasetStore::vacuum_cold_at(legacy,DatasetStore::committed_version(legacy),Policy::VerifyUnderExclusiveLocks);}
    catch(const std::runtime_error&){denied=true;}
    require(denied && cold_names(legacy)==legacy_cold,"unprotected cold vacuum accepted");

    DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
    std::vector<DatasetStore::RecordedWrite> receipts;
    for(unsigned n=1;n<=32;++n) receipts.push_back(record(live,n));
    auto p1=prepare(s.root,live,"first");
    // Crash after immutable cold stage but before first publication; no live
    // cold refs yet. A protected catalog still safely classifies orphans.
    auto child=launch([&]{rotate(live,p1);},RecoveryStage::DatasetReceiptSegmentStaged);
    assert_deferred(live,p1.version);
    finish(child,true);
    const auto before_first=DatasetStore::write_receipt_segment_status(live);
    require(before_first.segment_ids.empty() && before_first.usage.used==32,"stage published unexpectedly");
    auto first_preview=DatasetStore::preview_vacuum_cold_at(live,p1.version,Policy::VerifyUnderExclusiveLocks);
    require(first_preview.reclaimable_cold_files==2 && first_preview.unverified_cold_files==0,"first orphan preview");
    auto first_gc=DatasetStore::vacuum_cold_at(live,p1.version,Policy::VerifyUnderExclusiveLocks);
    require(first_gc.removed_files==first_preview.reclaimable_files && cold_names(live).empty(),"first orphan cleanup");
    rotate(live,p1); // original candidate still usable after managed orphan collection

    for(unsigned n=33;n<=64;++n) receipts.push_back(record(live,n));
    auto p2=prepare(s.root,live,"second");
    child=launch([&]{rotate(live,p2);},RecoveryStage::DatasetReceiptSegmentStaged);
    assert_deferred(live,p2.version);
    finish(child,false);
    const auto before_merge=DatasetStore::write_receipt_segment_status(live);
    require(before_merge.segment_ids.size()==2 && before_merge.archived_receipts==64,"rotation committed");
    // Pin the PRE-compaction catalog before copying any cold files. A
    // concurrent merge can publish, but the old manifest refs remain needed
    // by this backup until it finishes copying them.
    const auto premerge_archive=s.root/"premerge-archive";
    const auto premerge_pid=::fork();require(premerge_pid>=0,"fork premerge backup");
    if(premerge_pid==0) {
        try { DatasetStore::backup_with_archive_id(live,premerge_archive,before_merge.usage.version,
            [](const auto& progress){
                if(progress.phase==DatasetStore::DatasetCopyProgress::Phase::Started)::raise(SIGSTOP);
            });::_exit(0);}
        catch(...){::_exit(19);}
    }
    int premerge_code=0;
    require(::waitpid(premerge_pid,&premerge_code,WUNTRACED)==premerge_pid && WIFSTOPPED(premerge_code),
            "premerge backup did not pin before copy");
    child=launch([&]{DatasetStore::compact_write_receipt_segments(live,before_merge.usage.version);},
                 RecoveryStage::DatasetReceiptCompactionStaged);
    assert_deferred(live,before_merge.usage.version);
    finish(child,false);
    const auto merged=DatasetStore::write_receipt_segment_status(live);
    require(merged.segment_ids.size()==1 && merged.archived_receipts==64,"merge failed");
    assert_deferred(live,merged.usage.version);
    finish(premerge_pid,false);
    require(DatasetStore::verify_backup(premerge_archive)==1,"premerge backup failed");
    bool stale=false;
    try{DatasetStore::vacuum_cold_at(live,before_merge.usage.version,Policy::VerifyUnderExclusiveLocks);}
    catch(const StaleDatasetVersion&){stale=true;}
    require(stale,"old catalog authorized cleanup");
    // Contiguous 32-record generations are reused verbatim as leaves in the
    // merged manifest, so those two leaf objects must remain after vacuum.
    const auto manifest=detail::receipt_archive::read_manifest(live,merged.segment_ids.front());
    require(manifest.pages.size()==2,"shared leaf fixture");
    std::set<std::string> live_cold{detail::receipt_archive::manifest_path(live,merged.segment_ids.front()).filename().string()};
    for(const auto& ref:manifest.pages) live_cold.insert(detail::receipt_archive::leaf_path(live,ref.checksum).filename().string());
    for(const auto& ref:manifest.pages)
        require(fs::exists(detail::receipt_archive::leaf_path(live,ref.checksum)),"shared leaf absent");

    // A failed second stage provides a verified unreferenced leaf + manifest.
    receipts.push_back(record(live,65));
    auto orphan=prepare(s.root,live,"orphan");
    child=launch([&]{rotate(live,orphan);},RecoveryStage::DatasetReceiptSegmentStaged);
    finish(child,true);
    auto status=DatasetStore::write_receipt_segment_status(live);
    require(status.archived_receipts==64 && status.usage.used==1,"orphan lost active");
    const auto malformed=live/"cold-receipt-leaf-bad.tbp";
    const auto corrupt=live/("cold-receipt-leaf-"+std::string(64,'f')+".tbp");
    const auto symlink=live/("cold-receipt-segment-"+std::string(64,'e')+".tbr");
    const auto temp=live/".triplebit-cold-receipt-leaf-incomplete";
    const auto unknown=live/"unrelated-user-file";
    for(const auto& path:{malformed,corrupt,temp,unknown}) std::ofstream(path)<<"retain";
    fs::create_symlink(live/(*live_cold.begin()),symlink);
    auto before_default=cold_names(live);
    DatasetStore::vacuum(live);
    require(cold_names(live)==before_default,"default vacuum removed cold objects");

    // A backup in progress pins the catalog until graph copying finishes.
    const auto archive=s.root/"portable";
    const auto backup_pid=::fork();require(backup_pid>=0,"fork backup");
    if(backup_pid==0){
        try{DatasetStore::backup_with_archive_id(live,archive,status.usage.version,[](const auto& p){
            if(p.phase==DatasetStore::DatasetCopyProgress::Phase::GraphCopied)::raise(SIGSTOP);});::_exit(0);}
        catch(...){::_exit(19);}
    }
    int code=0;require(::waitpid(backup_pid,&code,WUNTRACED)==backup_pid&&WIFSTOPPED(code),"backup pin not witnessed");
    assert_deferred(live,status.usage.version);finish(backup_pid,false);
    require(DatasetStore::verify_backup(archive)==1,"backup invalid");
    // A corrupted live leaf is never considered garbage; complete verification fails.
    const auto live_leaf=detail::receipt_archive::leaf_path(live,manifest.pages.front().checksum);
    const auto leaf_data=bytes(live_leaf);
    std::ofstream(live_leaf,std::ios::binary|std::ios::trunc)<<"bad";
    const auto corrupt_before=inventory(live);
    denied=false;
    try{DatasetStore::vacuum_cold_at(live,status.usage.version,Policy::VerifyUnderExclusiveLocks);}
    catch(const std::runtime_error&){denied=true;}
    require(denied && inventory(live)==corrupt_before,"live corruption did not fail closed");
    std::ofstream(live_leaf,std::ios::binary|std::ios::trunc)<<leaf_data;

    // A same-version replacement root, or same-length replacement bound
    // manifest between shared verification and exclusivity must not authorize deletion.
    const auto original_root_inventory=inventory(live);
    const auto held=s.root/"held-gc-root";
    bool swapped=false;
    auto deferred=DatasetStore::vacuum_cold_at(live,status.usage.version,Policy::VerifyBeforeExclusiveLocks,
        [&](const auto& progress){
            if(progress.phase!=DatasetStore::VacuumProgress::Phase::Prepared)return;
            fs::rename(live,held);fs::copy(held,live,fs::copy_options::recursive|fs::copy_options::copy_symlinks);swapped=true;
        });
    require(swapped && deferred.deferred && deferred.removed_files==0 &&
            inventory(held)==original_root_inventory && inventory(live)==original_root_inventory,
            "replaced vacuum root not deferred");
    fs::remove_all(live);fs::rename(held,live);
    const auto bound=detail::receipt_archive::manifest_path(live,merged.segment_ids.front());
    const auto bound_bytes=bytes(bound);
    bool changed=false;
    deferred=DatasetStore::vacuum_cold_at(live,status.usage.version,Policy::VerifyBeforeExclusiveLocks,
        [&](const auto& progress){
            if(progress.phase!=DatasetStore::VacuumProgress::Phase::Prepared)return;
            auto replacement=s.root/"bad-manifest-copy";
            auto altered=bound_bytes;altered[0]='x';
            std::ofstream(replacement,std::ios::binary)<<altered;
            fs::rename(replacement,bound);changed=true;
        });
    require(changed && deferred.deferred && deferred.removed_files==0 &&
            inventory(live)==original_root_inventory,"same-length bound manifest replacement not deferred");
    std::ofstream(bound,std::ios::binary|std::ios::trunc)<<bound_bytes;

    const auto saved_head=bytes(live/"HEAD");
    const auto all_before=inventory(live);
    auto preview=DatasetStore::preview_vacuum_cold_at(live,status.usage.version,Policy::VerifyUnderExclusiveLocks);
    require(preview.reclaimable_cold_files==4 && preview.unverified_cold_files==4 &&
            inventory(live)==all_before,"cold preview count");
    // Kill after first actual cold unlink, then retry; all live IDs remain.
    child=launch([&]{DatasetStore::vacuum_cold_at(live,status.usage.version,Policy::VerifyUnderExclusiveLocks);},
                RecoveryStage::DatasetColdVacuumUnlinked);
    finish(child,true);
    require(DatasetStore::write_receipt_segment_status(live).archived_receipts==64,"crash lost archived receipts");
    auto retry=DatasetStore::preview_vacuum_cold_at(live,status.usage.version,Policy::VerifyBeforeExclusiveLocks);
    require(!retry.deferred && retry.reclaimable_cold_files==3,"partial cleanup not previewable");
    auto cleaned=DatasetStore::vacuum_cold_at(live,status.usage.version,Policy::VerifyBeforeExclusiveLocks);
    require(!cleaned.deferred && cleaned.removed_files==retry.reclaimable_files,"retry cleanup count");
    const auto after=inventory(live);std::size_t removed=0;std::uintmax_t removed_bytes=0,cold_bytes=0;
    for(const auto& [name,size]:all_before)if(!after.contains(name)&&name!="GRAPH-OWNERS"){
        ++removed;removed_bytes+=size;if(name.starts_with("cold-receipt-"))cold_bytes+=size;
    }
    require(removed==preview.reclaimable_files && removed_bytes==preview.reclaimable_logical_bytes &&
            cold_bytes==preview.reclaimable_cold_logical_bytes,"preview bytes vs actual files");
    require(bytes(live/"HEAD")==saved_head,"cleanup changed catalog");
    for(const auto& name:live_cold)require(fs::exists(live/name),"shared live cold object reclaimed");
    for(const auto& p:{malformed,corrupt,temp,unknown})require(bytes(p)=="retain","unverified file altered");
    require(fs::is_symlink(symlink),"symlink reclaimed");
    auto final_preview=DatasetStore::preview_vacuum_cold_at(live,status.usage.version,Policy::VerifyUnderExclusiveLocks);
    require(final_preview.reclaimable_cold_files==0 && final_preview.unverified_cold_files==4,"remaining orphan audit");
    const auto no_op=DatasetStore::vacuum_cold_at(live,status.usage.version,Policy::VerifyBeforeExclusiveLocks);
    require(!no_op.deferred && no_op.removed_files==0,"second cold vacuum was not a no-op");
    for(const auto& id:before_merge.segment_ids)
        require(!fs::exists(detail::receipt_archive::manifest_path(live,id)),"old manifest was not reclaimed");
    // The completed older backup must be portable after all of its now-obsolete
    // source manifests were reclaimed from the live directory.
    require(DatasetStore::verify_backup(premerge_archive)==1,"old backup no longer valid");
    auto premerge_restored=s.root/"premerge-restored";
    DatasetStore::restore(premerge_archive,premerge_restored);
    const auto premerge_status=DatasetStore::write_receipt_segment_status(premerge_restored);
    require(premerge_status.segment_ids==before_merge.segment_ids && premerge_status.archived_receipts==64,
            "premerge archive identity changed");
    for(unsigned j=1;j<=64;++j){
        auto r=DatasetStore::recorded_write(premerge_restored,key(j));
        require(r && detail::receipt_archive::equal(*r,receipts[j-1]),"premerge independent restore changed receipt");
    }
    require(!DatasetStore::recorded_write(premerge_restored,key(65)),"premerge archive contains later receipt");
    std::istringstream premerge_ask("ASK { <urn:fixed> <urn:p> <urn:o> }");
    require(DatasetStore::open(premerge_restored).ask(parse_query(premerge_ask)),"premerge restored RDF");
    for(unsigned j=1;j<=65;++j){
        auto r=DatasetStore::recorded_write(live,key(j));
        require(r && detail::receipt_archive::equal(*r,receipts[j-1]),"receipt changed after GC");
    }
    const auto post_archive=s.root/"post",restored=s.root/"restored";
    DatasetStore::backup(live,post_archive);DatasetStore::restore(post_archive,restored);
    for(unsigned j=1;j<=65;++j){
        auto r=DatasetStore::recorded_write(restored,key(j));
        require(r && detail::receipt_archive::equal(*r,receipts[j-1]),"restore after GC lost receipt");
    }
    std::istringstream ask("ASK { <urn:fixed> <urn:p> <urn:o> }");
    require(DatasetStore::open(restored).ask(parse_query(ask)),"restored RDF");
    std::cout<<"Verified cold preview matched "<<removed<<" removed files / "<<removed_bytes<<" logical bytes ("
             <<preview.reclaimable_cold_files<<" cold files / "<<cold_bytes<<" bytes); 4 unverified kept, shared leaf retained\n"
             <<"Pinned pre-compaction backup remained independently restorable after GC; rotation, compaction and backup refused GC; first-stage and unlink SIGKILL recovery, stale token, directory/manifest replacement, corrupt live component and portable 65-receipt restore passed\n";
    return 0;
}catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
