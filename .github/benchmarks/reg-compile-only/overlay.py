"""Source-only exact anchor overlay builder; not executed or authorized for build."""
from pathlib import Path
import sys
if len(sys.argv)!=2: raise SystemExit('usage: overlay.py exact-CANDIDATE-worktree')
root=Path(sys.argv[1]).resolve()
def edit(path, edits):
    p=root/path
    text=p.read_text()
    for a,b in edits:
        if text.count(a)!=1: raise ValueError((path,a,text.count(a)))
        text=text.replace(a,b,1)
    p.write_text(text)
def before(a,b): return a,b+a
def after(a,b): return a,a+b
edit("src/common/external_sort.hpp",[
    after("#pragma once\n",'#include "reg_test.hpp"\n'),
    before("private:\n    void* do_allocate", "    std::size_t reg_test_capacity() const noexcept { return capacity_; }\n    std::size_t reg_test_current() const noexcept { return capacity_ - remaining_; }\n"),
    ("        if (bytes > remaining_) throw BudgetExceeded();\n",
     "        if (bytes > remaining_) { auto* reg=reg_test::active; if(reg && reg->child_budget==this) { ++reg->rejected_allocations;reg->rejected_bytes=bytes;reg->rejected_remaining=remaining_; } throw BudgetExceeded(); }\n")
])
edit("src/storage/storage.cpp",[
    after('#include "sparql/syntax.hpp"\n','#include "reg_test.hpp"\n'),
    after("                                   EndpointRunSink sink, std::stop_token stop) const {\n", "    auto* reg = reg_test::active;\n    if(reg) reg->object_first=object_first;\n"),
    ("    if (count < 4096 || blocks.empty() || blocks.size() > 4096) return false;\n",
     "    if(reg) { reg->n=count; reg->blocks=blocks.size(); }\n    if (count < 4096 || blocks.empty() || blocks.size() > 4096) { if(reg) reg->terminal=reg_test::Terminal::DeclineN; return false; }\n"),
    before("    for (const auto& block : blocks) {\n        check();\n        if (total > count", "    reg_test::fault(reg,reg_test::Fault::Header);\n"),
    after("        previous = block.max_key;\n    }\n    if (total != count)", ""), # unique assertion anchor only
    before("        previous = block.max_key;\n    }\n    if (total != count)", "        if(reg) { ++reg->headers; reg->header_rows=total; reg->upper=upper; }\n"),
    ("    if (upper > std::min<std::uint64_t>(512, count / 16)) return false;\n",
     "    if (upper > std::min<std::uint64_t>(512, count / 16)) { if(reg) reg->terminal=reg_test::Terminal::DeclineUpper; return false; }\n"),
    before("        check();\n        if (!multiplicity || multiplicity > count - emitted)", "        reg_test::fault(reg,reg_test::Fault::Flush);\n"),
    before("        if (!sink(context, key, multiplicity)) return false;\n", "        if(reg) ++reg->flushes;\n"),
    after("        emitted += multiplicity;\n", "        if(reg) { const auto i=reg->accepted++; if(i>=reg->run_count.size()) std::terminate(); reg->run_key[i]=key; reg->run_count[i]=multiplicity; reg->accepted_rows=emitted; reg->emitted=emitted; }\n"),
    after("        scanned += n;\n", "        if(reg) reg->scanned=scanned;\n"),
    before("            if (!add(block.min_key, block.size)) return false;\n", "            if(reg_test::fault(reg,reg_test::Fault::Homogeneous)) check();\n            if(reg) reg->homogeneous+=block.size;\n"),
    before("            const auto pair = block.decode(offset);\n            if (!valid_id(pair.first)", "            if(reg && reg->accepted && reg_test::fault(reg,reg_test::Fault::MixedAfterAccepted)) check();\n"),
    before("            if (!add(pair.first, 1)) return false;\n", "            if(reg) ++reg->mixed;\n"),
    before("    check();\n    if (scanned != count || emitted != count)", "    reg_test::fault(reg,reg_test::Fault::Complete);\n"),
    after('        throw std::logic_error("resident endpoint run complete invariant");\n', "    if(reg) reg->terminal=reg_test::Terminal::Complete;\n"),
])
edit("src/query/algebra.cpp",[
    after('#include "constant_lookup.hpp"\n','#include "reg_test.hpp"\n'),
    after("                  std::size_t workspace, Budget* parent_memory, std::size_t workers, bool operator_details) {\n",
         "    reg_test::Claim reg_claim;\n    auto* reg=reg_claim.trace;\n"),
    after("        ? plan_resident_endpoint_group(graph, root, query) : std::nullopt;\n",
         "    if(reg) reg->planned=resident_group.has_value();\n"),
    ("                               std::min<std::size_t>(limit / 8, 64 * 1024) : 0, nullptr, &memory);\n",
     "                               std::min<std::size_t>(limit / 8, 64 * 1024) : 0, reg ? &reg->peak : nullptr, &memory);\n"
     "        struct RegBudgetScope { reg_test::Trace* reg; Budget& budget; ~RegBudgetScope() { if(reg) { reg->final_current=budget.reg_test_current(); reg->child_budget=nullptr; reg->destroyed=true; } } } reg_budget_scope{reg,id_group_memory};\n"
     "        if(reg) {reg->group_scope=true; reg->child_budget=&id_group_memory; reg->capacity=id_group_memory.reg_test_capacity();}\n"),
    ("                if (term.starts_with(\"_:\")) return false;\n",
     "                auto* reg=reg_test::active;\n                if (term.starts_with(\"_:\")) { if(reg) reg->terminal=reg_test::Terminal::Blank; return false; }\n"
     "                if(reg && reg->accepted) reg_test::fault(reg,reg_test::Fault::Allocation);\n"),
    after("            } catch (const BudgetExceeded&) {\n                id_group_complete = false;\n", "                if(reg) reg->terminal=reg_test::Terminal::Budget;\n"),
    ("            if (!id_group_complete) id_groups.clear();\n",
     "            if (!id_group_complete) {\n                if(reg) reg->before_clear=id_groups.size();\n                id_groups.clear();\n                if(reg) {reg->cleared=true;reg->clear_current=id_group_memory.reg_test_current();}\n            }\n"),
    before("            group_input([&](const Binding& row) {\n                auto work = clock.measure(Phase::Group);\n                const auto [group, inserted] = groups.try_emplace",
           "            if(reg && reg->planned) ++reg->fallback_arms;\n"),
    after("            group_input([&](const Binding& row) {\n                auto work = clock.measure(Phase::Group);\n                const auto [group, inserted] = groups.try_emplace(make_key(row), &memory, query.aggregates);\n",
          "                if(reg && reg->planned) ++reg->fallback_rows;\n"),
])
