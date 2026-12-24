// Isolated manifest parser benchmark, with sealed synthetic receipts (not
// committed graph transactions). Use the same fixture for both binaries.
#include "storage/receipt_archive.hpp"
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>

namespace cold = triplebit::detail::receipt_archive;
namespace page = triplebit::detail::receipt_page;
namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;
std::string key(unsigned n) {
    std::ostringstream out;
    out << std::hex << std::setw(32) << std::setfill('0') << n;
    return out.str();
}
page::Entry entry(unsigned n) {
    return {key(n), {std::string(64, 'a'), "9-1", "9-2", {n, n+1}}};
}
void check(bool ok) { if (!ok) throw std::runtime_error("fixture mismatch"); }
void setup(const fs::path& root) {
    check(fs::create_directory(root));
    std::ofstream output(root/"digests");
    for (unsigned i=0; i<64; ++i) {
        std::vector<page::Entry> rows;
        for (unsigned j=0; j<4096; ++j) rows.push_back(entry(2*(i*4096+j+1)));
        output << cold::stage(root, "9-1", rows) << '\n';
    }
    check(bool(output));
}
template<class F> void measure(unsigned segments, const char* op, unsigned n, F f) {
    std::vector<double> ms;
    for (unsigned i=0; i<n; ++i) {
        const auto start=Clock::now();f(i);
        ms.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
    }
    std::sort(ms.begin(),ms.end());
    std::cout << "{\"segments\":" << segments << ",\"op\":\"" << op << "\",\"samples\":" << n
              << ",\"p50_ms\":" << ms[n/2] << ",\"p95_ms\":" << ms[(n*95+99)/100-1] << "}" << std::endl;
}
void run(const fs::path& root, unsigned samples) {
    std::ifstream in(root/"digests");
    std::vector<std::string> digests;
    for (std::string digest; in>>digest;) digests.push_back(digest);
    check(digests.size()==64);
    check(cold::verify_disjoint(root,digests)==262144);
    for (unsigned n : {1U,8U,64U}) {
        const std::span<const std::string> prefix(digests.data(),n);
        for (unsigned i=0;i<4;++i)
            check(!cold::lookup_segments(root,prefix,key(0)));
        measure(n,"outside_absent",samples,[&](unsigned) {
            check(!cold::lookup_segments(root,prefix,key(0)));
        });
        measure(n,"interior_gap",samples,[&](unsigned i) {
            const auto k=2*(1+(i*61)%(n*4096-1))+1;
            check(!cold::lookup_segments(root,prefix,key(k)));
        });
        measure(n,"spread_hit",samples,[&](unsigned i) {
            const auto k=2*(1+(i*997)%(n*4096));
            const auto r=cold::lookup_segments(root,prefix,key(k));
            check(r && cold::equal(*r,entry(k).receipt));
        });
    }
}
int main(int argc,char** argv) try {
    check(argc==3||argc==4);
    if(std::string_view(argv[2])=="setup")setup(argv[1]);
    else {check(argc==4);run(argv[1],std::stoul(argv[3]));}
} catch(const std::exception& e) {
    std::cerr<<e.what()<<'\n';return 1;
}
