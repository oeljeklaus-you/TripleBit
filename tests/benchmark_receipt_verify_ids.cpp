// Full exact disjointness verification on the same sealed synthetic cold
// fixture created by benchmark_cold_manifest_scan.cpp setup.
#include "storage/receipt_archive.hpp"
#include <chrono>
#include <fstream>
#include <iostream>
#include <string>
namespace cold=triplebit::detail::receipt_archive;
namespace fs=std::filesystem;
int main(int argc,char** argv) try {
    if(argc!=2)throw std::runtime_error("usage: <fixture>");
    const fs::path root=argv[1];
    std::ifstream in(root/"digests");
    std::vector<std::string> digests;
    for(std::string digest;in>>digest;)digests.push_back(digest);
    if(digests.size()!=64)throw std::runtime_error("not the full 64-segment fixture");
    const auto start=std::chrono::steady_clock::now();
    const auto count=cold::verify_disjoint(root,digests);
    const auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    if(count!=262144)throw std::runtime_error("incomplete verified history");
    // Linux executable-local HWM, not aggregate or host memory.
    std::ifstream status("/proc/self/status");
    std::size_t rss=0;
    for(std::string line;std::getline(status,line);) {
        if(line.starts_with("VmHWM:"))rss=std::stoull(line.substr(6));
    }
    std::cout<<"{\"segments\":64,\"verified_ids\":"<<count<<",\"elapsed_ms\":"<<ms<<",\"vmhwm_kib\":"<<rss<<"}"<<std::endl;
} catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
