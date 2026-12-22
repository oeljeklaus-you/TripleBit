#include "triplebit.hpp"
#include <stdexcept>
#include <filesystem>
#include <sstream>
#include <iostream>
using namespace triplebit;
void require(bool ok) { if (!ok) throw std::runtime_error("receipt policy condition failed"); }
int main(int argc,char** argv) {
    require(argc == 2);
    const std::filesystem::path p(argv[1]);
    DatasetStore::create(p, Dataset{Store{}});
    auto tx=DatasetStore::begin(p);
    std::istringstream update("INSERT DATA { <urn:pending> <urn:p> <urn:o> }");
    tx.apply_sparql(update);
    auto old=DatasetStore::write_receipt_policy(p);
    auto promoted=DatasetStore::enable_fenced_receipts(p,old.usage.version);
    require(promoted.require_fenced_receipts);
    bool rejected=false;
    try { tx.commit_recorded(std::string(32,'a'),std::string(64,'b')); }
    catch(const std::invalid_argument& e) {
        rejected=std::string(e.what())=="recorded writes require the original catalog version";
    }
    require(rejected && DatasetStore::write_receipt_usage(p).version==promoted.usage.version);
    require(!DatasetStore::recorded_write(p,std::string(32,'a')));
    std::istringstream allowed("INSERT DATA { <urn:fenced> <urn:p> <urn:o> }");
    auto receipt=DatasetStore::update_recorded_at(p,allowed,std::string(32,'a'),std::string(64,'b'),promoted.usage.version);
    require(receipt.changes.inserted==1);
    std::cout<<"Native pre-activation transaction rejected after policy commit; fenced write succeeds\n";
}
