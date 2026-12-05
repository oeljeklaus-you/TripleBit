#include "triplebit.hpp"
#include "storage/recovery_test.hpp"
#include <chrono>
#include <future>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>
using namespace triplebit;
using detail::RecoveryStage;
using C = std::chrono::steady_clock;
constexpr auto budget = 4 * 1024 * 1024;
constexpr auto named = "<urn:other>";
std::string row(unsigned i) {
    return "<urn:measure:marker> <urn:measure:version> <urn:measure:v:" + std::to_string(i) + "> .\n";
}
auto ns(C::time_point a, C::time_point b) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count();
}
long long edit(const std::filesystem::path& root, unsigned i) {
    auto a=C::now();
    auto txn=DatasetStore::begin_graph_edits(root,budget);
    for (auto graph : {"",named}) {
        std::istringstream input(row(i-1));
        txn.apply(graph,input,Store::Edit::Delete);
    }
    for (auto graph : {"",named}) {
        std::istringstream input(row(i));
        txn.apply(graph,input,Store::Edit::Insert);
    }
    const auto ack=txn.commit();
    if (ack.inserted!=2 || ack.deleted!=2) throw std::runtime_error("wrong durable edit count");
    return ns(a,C::now());
}
thread_local const std::filesystem::path* source;
thread_local unsigned acks;
int main(int argc,char** argv) try {
    if (argc!=2) throw std::invalid_argument("dataset path");
    const std::filesystem::path root(argv[1]);
    source=&root;
    detail::recovery_test_hook=[](RecoveryStage stage) {
        if (stage!=RecoveryStage::DatasetWalCompactionStaged) return;
        acks=std::async(std::launch::async, [target=*source] {
            unsigned completed=0;
            for (unsigned i=301;i<=312;++i) { edit(target,i); ++completed; }
            return completed;
        }).get();
    };
    auto first=C::now();
    unsigned compacted=0;
    bool conflict=false;
    try {
        compacted=static_cast<unsigned>(DatasetStore::compact_wal(root,64 * 1024 * 1024));
    } catch (const std::runtime_error& error) {
        if (std::string_view(error.what()).find("compaction conflict")==std::string_view::npos) throw;
        conflict=true;
    }
    const auto wall=ns(first,C::now());
    detail::recovery_test_hook=nullptr;
    if (acks != 12 || (compacted != 2 && !conflict)) throw std::runtime_error("unexpected maintenance result");
    const auto wal=DatasetStore::health(root).wal_segments;
    const auto began=C::now();
    std::vector<long long> writes;
    for (unsigned i=313;i<=432;++i) writes.push_back(edit(root,i));
    const auto write_wall=ns(began,C::now());
    std::cout<<"{\"compacted\":"<<compacted<<",\"conflict\":"<<(conflict?"true":"false")
             <<",\"overlap_acks\":"<<acks<<",\"maintenance_ns\":"<<wall<<",\"segments_after\":"<<wal
             <<",\"write_wall_ns\":"<<write_wall<<",\"write_samples_ns\":[";
    for (std::size_t i=0;i<writes.size();++i) { if(i) std::cout<<','; std::cout<<writes[i]; }
    std::cout<<"]}\n";
} catch (const std::exception& ex) { std::cerr<<ex.what()<<'\n'; return 1; }
