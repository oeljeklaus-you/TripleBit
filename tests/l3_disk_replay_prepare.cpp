#include "triplebit.hpp"
#include <chrono>
#include <iostream>
#include <sstream>
#include <stdexcept>

using namespace triplebit;
using C=std::chrono::steady_clock;
int main(int argc,char** argv) try {
    if (argc != 2) throw std::invalid_argument("dataset path");
    for (int i=0;i<100;++i) {
        auto t=DatasetStore::begin_graph_edits(argv[1],4*1024*1024);
        auto a=C::now();
        for (auto graph : {"","<urn:other>"}) {
            std::istringstream del("<urn:measure:marker> <urn:measure:version> <urn:measure:v:300> .");
            std::istringstream add("<urn:measure:marker> <urn:measure:version> <urn:measure:v:301> .");
            if (t.apply(graph,del,Store::Edit::Delete)!=1 || t.apply(graph,add,Store::Edit::Insert)!=1)
                throw std::runtime_error("unexpected prepared edit");
        }
        auto b=C::now();
        t.rollback();
        std::cout << std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count() << '\n';
    }
} catch (const std::exception& ex) {std::cerr<<ex.what()<<'\n'; return 1;}
