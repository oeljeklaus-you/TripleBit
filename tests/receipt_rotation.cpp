#include "triplebit.hpp"
#include "storage/recovery_test.hpp"

#include <csignal>
#include <cstdlib>
#include <filesystem>
#include <iostream>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#include <sys/wait.h>
#include <unistd.h>

using namespace triplebit;
using detail::RecoveryStage;
namespace fs = std::filesystem;

void require(bool condition, const char* reason) {
    if (!condition) throw std::runtime_error(reason);
}

struct Scratch {
    fs::path root;
    Scratch() {
        auto name = (fs::temp_directory_path() / "triplebit-rotation-XXXXXX").string();
        auto* created = ::mkdtemp(name.data());
        if (!created) throw std::runtime_error("cannot create scratch directory");
        root = created;
    }
    ~Scratch() { std::error_code ignored; fs::remove_all(root, ignored); }
};

auto write(const fs::path& live, const std::string& key, const std::string& digest,
           const std::string& text, const std::string& version) {
    std::istringstream input(text);
    return DatasetStore::update_recorded_at(live, input, key, digest, version);
}

bool exists(const fs::path& live, std::string query) {
    std::istringstream input(query);
    return DatasetStore::open(live).ask(parse_query(input));
}

struct Prepared {
    std::string version, archive_id, segment_id;
    fs::path backup, candidate;
};

Prepared prepare(const fs::path& root, const fs::path& live, const std::string& name) {
    const auto version = DatasetStore::committed_version(live);
    const auto backup = root/(name+"-archive");
    const auto candidate = root/(name+"-candidate");
    const auto receipt = DatasetStore::backup_with_archive_id(live, backup, version);
    const auto segment = DatasetStore::stage_write_receipt_segment(
        live, version, backup, receipt.archive_id, candidate);
    return {version, receipt.archive_id, segment.segment_id, backup, candidate};
}

auto rotate(const fs::path& live, const Prepared& input) {
    return DatasetStore::rotate_write_receipts(live, input.version, input.backup,
                                               input.archive_id, input.candidate, input.segment_id);
}

thread_local RecoveryStage target;
void stop_at(RecoveryStage stage){ if(stage==target) ::raise(SIGSTOP); }

void kill_on(const fs::path& live, const Prepared& input, RecoveryStage stage) {
    const auto child = ::fork();
    require(child >= 0, "fork");
    if (child == 0) {
        target = stage;
        detail::recovery_test_hook=stop_at;
        try { rotate(live,input); ::_exit(12); }
        catch (...) { ::_exit(13); }
    }
    int status = 0;
    require(::waitpid(child,&status,WUNTRACED)==child && WIFSTOPPED(status),"child missed crash boundary");
    require(::kill(child,SIGKILL)==0,"kill");
    require(::waitpid(child,&status,0)==child && WIFSIGNALED(status) &&
            WTERMSIG(status)==SIGKILL,"child was not killed");
}

void race(const fs::path& live, const Prepared& input) {
    const auto child = ::fork();
    require(child >= 0,"fork race");
    if (child==0) {
        target=RecoveryStage::DatasetReceiptSegmentStaged;
        detail::recovery_test_hook=stop_at;
        try { rotate(live,input); ::_exit(12); }
        catch(const StaleDatasetVersion&) { ::_exit(0); }
        catch(...) { ::_exit(13); }
    }
    int status=0;
    require(::waitpid(child,&status,WUNTRACED)==child && WIFSTOPPED(status),"race boundary not witnessed");
    try {
        std::istringstream insert("INSERT DATA { <urn:race> <urn:p> <urn:o> }");
        auto tx=DatasetStore::begin(live); tx.apply_sparql(insert); tx.commit();
        const auto current=DatasetStore::write_receipt_usage(live);
        require(current.version!=input.version && current.used==1,"racing write not committed");
    } catch(...) {
        ::kill(child,SIGKILL); ::waitpid(child,&status,0); throw;
    }
    require(::kill(child,SIGCONT)==0,"resume");
    require(::waitpid(child,&status,0)==child && WIFEXITED(status) && WEXITSTATUS(status)==0,"did not refuse stale rotation");
    require(DatasetStore::write_receipt_segment_status(live).segment_ids.empty(),"stale rotation bound");
    require(exists(live,"ASK { <urn:race> <urn:p> <urn:o> }"),"racing write lost");
}

void replaced_root(const fs::path& root, const fs::path& live, const Prepared& input) {
    auto held=root/"held-live";
    const auto child=::fork();
    require(child>=0,"fork replacement");
    if(child==0) {
        target=RecoveryStage::DatasetReceiptSegmentStaged;
        detail::recovery_test_hook=stop_at;
        try { rotate(live,input); ::_exit(12); }
        catch(const std::runtime_error& error) {
            ::_exit(std::string(error.what())=="receipt rotation directory was replaced" ? 0 : 13);
        }
        catch(...) { ::_exit(14); }
    }
    int answer=0;
    require(::waitpid(child,&answer,WUNTRACED)==child && WIFSTOPPED(answer),"replacement boundary not witnessed");
    try {
        fs::rename(live,held);
        fs::copy(held,live,fs::copy_options::recursive);
        require(DatasetStore::committed_version(live)==input.version,"replacement fixture token mismatch");
    } catch(...) {
        ::kill(child,SIGKILL); ::waitpid(child,&answer,0); throw;
    }
    require(::kill(child,SIGCONT)==0,"resume replacement");
    require(::waitpid(child,&answer,0)==child && WIFEXITED(answer) && WEXITSTATUS(answer)==0,
            "replacement directory not refused");
    for(const auto& path : {live,held}) {
        auto status=DatasetStore::write_receipt_segment_status(path);
        require(status.segment_ids.empty() && status.usage.used==1 &&
                status.usage.version==input.version,"replacement modified catalog");
    }
    fs::remove_all(live);
    fs::rename(held,live);
}

void verify_limit(const fs::path& root) {
    const auto live=root/"limit-live";
    DatasetStore::create(live,Dataset{Store{}});
    DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
    auto id=[](unsigned n) {
        std::ostringstream hex; hex<<std::hex<<std::setw(32)<<std::setfill('0')<<n; return hex.str();
    };
    for(unsigned n=1;n<=65;++n) {
        const auto before=DatasetStore::committed_version(live);
        write(live,id(n),std::string(64,'a'),"INSERT DATA { <urn:limit> <urn:p> <urn:o> }",before);
        const auto input=prepare(root,live,"limit-"+std::to_string(n));
        if(n<=64) {
            auto result=rotate(live,input);
            require(result.cold_segments==n && result.usage.used==0,"cold segment capacity count");
        } else {
            bool refused=false;
            try { rotate(live,input); } catch(const std::length_error&) { refused=true; }
            auto status=DatasetStore::write_receipt_segment_status(live);
            require(refused && status.segment_ids.size()==64 && status.usage.used==1 &&
                    status.usage.version==input.version,"cold limit modified catalog");
        }
        fs::remove_all(input.candidate);fs::remove_all(input.backup);
    }
    for(unsigned n=1;n<=65;++n)
        require(DatasetStore::recorded_write(live,id(n)).has_value(),"capacity lost a historical receipt");
    std::cout<<"64 cold generations retained; 65th rotation refused without losing the active receipt\n";
}

int main() try {
    Scratch scratch;
    auto live=scratch.root/"live";
    DatasetStore::create(live,Dataset{Store{}});
    const auto policy=DatasetStore::enable_fenced_receipts(live,DatasetStore::committed_version(live));
    const std::string key(32,'a'),digest(64,'b'),query="INSERT DATA { <urn:initial> <urn:p> <urn:o> }";
    const auto receipt=write(live,key,digest,query,policy.usage.version);
    require(receipt.changes.inserted==1,"initial receipt");
    auto first=prepare(scratch.root,live,"first");
    race(live,first);
    first=prepare(scratch.root,live,"race-retry");
    replaced_root(scratch.root,live,first);
    for(auto stage : {RecoveryStage::DatasetReceiptSegmentStaged,RecoveryStage::DatasetBeforePublish}) {
        kill_on(live,first,stage);
        auto status=DatasetStore::write_receipt_segment_status(live);
        require(status.segment_ids.empty() && status.usage.used==1 &&
                status.usage.version==first.version,"early kill modified catalog");
        require(DatasetStore::recorded_write(live,key)->digest==digest,"early kill lost receipt");
    }
    kill_on(live,first,RecoveryStage::DatasetPublished);
    auto published=DatasetStore::write_receipt_segment_status(live);
    require(published.segment_ids==std::vector<std::string>{first.segment_id} &&
            published.usage.used==0 && published.usage.version!=first.version,"late kill missing published catalog");
    bool stale=false;
    try { rotate(live,first); } catch(const StaleDatasetVersion&) { stale=true; }
    require(stale,"lost reply retry was not stale");
    auto replay=write(live,key,digest,query,receipt.previous_version);
    require(replay.committed_version==receipt.committed_version &&
            DatasetStore::committed_version(live)==published.usage.version,"cold replay changed HEAD");
    bool mismatch=false;
    try { write(live,key,std::string(64,'c'),query,published.usage.version); }
    catch(const std::invalid_argument&) { mismatch=true; }
    require(mismatch,"changed payload accepted");
    DatasetStore::vacuum(live);
    require(DatasetStore::write_receipt_segment_status(live).segment_ids==published.segment_ids,"vacuum lost archive");
    const auto next=write(live,std::string(32,'b'),std::string(64,'d'),
        "INSERT DATA { <urn:next> <urn:p> <urn:o> }",published.usage.version);
    const auto second=prepare(scratch.root,live,"second");
    const auto rotated=rotate(live,second);
    require(rotated.rotated_receipts==1 && rotated.cold_segments==2 && rotated.usage.used==0,"second generation failed");
    require(DatasetStore::recorded_write(live,key)->committed_version==receipt.committed_version,"first generation lost");
    require(DatasetStore::recorded_write(live,std::string(32,'b'))->committed_version==next.committed_version,"second generation lost");
    auto portable=scratch.root/"portable", restored=scratch.root/"restored";
    DatasetStore::backup(live,portable);
    DatasetStore::restore(portable,restored);
    fs::remove_all(live);
    fs::remove_all(portable);
    auto rs=DatasetStore::write_receipt_segment_status(restored);
    require(rs.segment_ids==std::vector<std::string>{first.segment_id,second.segment_id},"restore lost cold refs");
    require(exists(restored,"ASK { <urn:initial> <urn:p> <urn:o> . <urn:race> <urn:p> <urn:o> . <urn:next> <urn:p> <urn:o> }"),"restore RDF differs");
    require(DatasetStore::recorded_write(restored,key)->digest==digest,"restore lost receipt");
    auto historical=scratch.root/"historical";
    DatasetStore::restore(first.backup,historical);
    bool refused=false;
    try { write(historical,std::string(32,'b'),std::string(64,'d'),
                "INSERT DATA { <urn:next> <urn:p> <urn:o> }",next.previous_version); }
    catch(const StaleDatasetVersion&) { refused=true; }
    require(refused && !DatasetStore::recorded_write(historical,std::string(32,'b')),"historical restoration admitted later request");
    std::cout<<"3 real SIGKILL boundaries, one witnessed concurrent write, replaced root refused, cold replay, two generations, portable and historical restore passed\n";
    verify_limit(scratch.root);
    return 0;
} catch(const std::exception& failure) {
    std::cerr<<failure.what()<<'\n';return 1;
}
