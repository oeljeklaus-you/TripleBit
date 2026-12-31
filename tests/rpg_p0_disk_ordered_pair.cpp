// Standalone diagnostic: exact existing engine P0 fixture and its byte-identical helpers.
// Original engine.cpp and its default entrypoint remain untouched.
#include <triplebit.hpp>
#include "storage/ordered_probe_test.hpp"
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iterator>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <stop_token>
#include <string>
#include <string_view>
#include <vector>

namespace {
using Rows = std::vector<std::vector<std::string>>;

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

triplebit::Store build(const std::string& data) {
    std::istringstream stream(data);
    return triplebit::Store::build(stream);
}

triplebit::Query parse(const std::string& query) {
    std::istringstream stream(query);
    return triplebit::parse_query(stream);
}

Rows run(const triplebit::Store& store, const triplebit::Query& query) {
    Rows rows;
    store.select(query, [&](const auto& row) { rows.emplace_back(row.begin(), row.end()); });
    std::sort(rows.begin(), rows.end());
    return rows;
}

struct TempDirectory {
    TempDirectory() {
        auto pattern = (std::filesystem::temp_directory_path() / "triplebit-tests-XXXXXX").string();
        if (::mkdtemp(pattern.data()) == nullptr) throw std::runtime_error("mkdtemp failed");
        path = pattern;
    }
    ~TempDirectory() {
        std::error_code ignored;
        std::filesystem::remove_all(path, ignored);
    }
    std::filesystem::path path;
};

std::string read(const std::filesystem::path& path) {
    std::ifstream input(path, std::ios::binary);
    require(static_cast<bool>(input), "read snapshot fixture");
    return {std::istreambuf_iterator<char>(input), std::istreambuf_iterator<char>()};
}

void write(const std::filesystem::path& path, const std::string& contents) {
    std::ofstream output(path, std::ios::binary);
    output.write(contents.data(), static_cast<std::streamsize>(contents.size()));
    output.close();
    require(static_cast<bool>(output), "write snapshot fixture");
}

void ordered_final_pair_disk_join() {
    using namespace triplebit;
    using detail::OrderedProbeStage;
    const TempDirectory temp;
    constexpr std::size_t memory = 8 * 1024 * 1024;
    constexpr unsigned seed_count = 1200, target_count = 8192;
    const auto iri = [](const char* kind, unsigned i) {
        return "<urn:" + std::string(kind) + ":" + std::to_string(i) + ">";
    };
    const auto raw = [](const Store& store, const Query& query) {
        Rows result;
        store.select(query,[&](const Store::Row& row) {result.emplace_back(row.begin(),row.end());});
        return result;
    };
    for (bool incoming : {false,true}) {
        const auto path = temp.path / (incoming ? "ordered-os.tb" : "ordered-so.tb");
        std::ostringstream data;
        unsigned target_rows = 0;
        // Insert target keys in ascending ID order; the early seed range
        // contains absent targets, and key 1 spans a compressed chunk boundary.
        for (unsigned i=0; i<target_count; ++i) {
            if (i<seed_count && i%7==0) continue;
            for (unsigned j=0; j<(i==1 ? 1300U : 1U); ++j) {
                const auto value=iri("v",i==1 ? target_count+j : i);
                const auto key=iri("k",i);
                data << (incoming ? value : key) << " <urn:target> " << (incoming ? key : value) << " .\n";
                ++target_rows;
            }
        }
        for (unsigned i=0; i<seed_count; ++i) {
            const auto key=iri("k",i);
            data << (incoming ? "<urn:hub>" : key) << " <urn:seed> "
                 << (incoming ? key : "<urn:hub>") << " .\n";
        }
        const auto eager=build(data.str());
        eager.save(path);
        const auto disk=Store::open_disk(path,memory);
        const std::string left=incoming ? "<urn:hub> <urn:seed> ?k" : "?k <urn:seed> <urn:hub>";
        const std::string right=incoming ? "?v <urn:target> ?k" : "?k <urn:target> ?v";
        const auto text="SELECT ?k ?v { "+left+" . "+right+" }";
        const auto query=parse(text);
        // Independent old access path: one seed scan followed by ordinary
        // exact single-pattern target probes, preserving their raw order.
        Rows expected;
        for (const auto& key : raw(disk,parse("SELECT ?k { "+left+" }"))) {
            const auto target=incoming ? "?v <urn:target> "+key[0] : key[0]+" <urn:target> ?v";
            for (const auto& value : raw(disk,parse("SELECT ?v { "+target+" }")))
                expected.push_back({key[0],value[0]});
        }
        require(expected.size()>seed_count && expected.size()<seed_count+1300,
                "ordered pair fixture has missing and multi-valued keys");

        static thread_local unsigned pairs, keys, reuses, seeks;
        const auto old_hook=detail::ordered_probe_test_hook;
        const auto reset=[&] {
            pairs=keys=reuses=seeks=0;
            detail::ordered_probe_test_hook=[](OrderedProbeStage stage) {
                if (stage==OrderedProbeStage::Pair) ++pairs;
                if (stage==OrderedProbeStage::Key) ++keys;
                if (stage==OrderedProbeStage::BlockReuse) ++reuses;
                if (stage==OrderedProbeStage::ChunkSeek) ++seeks;
            };
        };
        reset();
        Rows actual;
        const auto profile=disk.profile(query,[&](const Store::Row& row) {
            actual.emplace_back(row.begin(),row.end());
        });
        detail::ordered_probe_test_hook=old_hook;
        require(actual==expected && run(disk,query)==run(eager,query),
                "ordered final pair preserves both raw ordered output and independent eager bag");
        require(pairs==1 && keys==seed_count && reuses>1000 && seeks<256,
                "ordered final pair consolidates broad exact-key probes");
        require(profile.patterns.size()==2 && profile.patterns[1].probe.opens==1 &&
                profile.patterns[1].probe.disk_reads<6,
                "ordered target uses one cursor and loads only candidate chunks");
        const auto slice=raw(disk,parse(text+" LIMIT 9 OFFSET 1021"));
        require(slice==Rows(expected.begin()+1021,expected.begin()+1030),
                "ordered final pair retains LIMIT/OFFSET sequence across a high-degree key");
        require(disk.ask(parse("ASK { "+left+" . "+right+" }")),
                "ordered final pair retains early ASK");
        std::stop_source stop;
        unsigned emitted=0;
        bool cancelled=false;
        try {
            disk.select_parallel(query,[&](const Store::Row&) {++emitted; stop.request_stop();},1,stop.get_token());
        } catch (const std::runtime_error& error) {
            cancelled=std::string_view(error.what())=="query cancelled";
        }
        require(cancelled && emitted==1,"ordered final pair cancels before a second emission");

        // CRC checks address the selected target bucket, not a whole graph
        // or an unrelated payload at the far end of the same predicate.
        const auto original=read(path);
        const auto field=[&](std::size_t pos) {
            std::uint64_t v=0;
            for (unsigned i=0;i<8;++i) v|=std::uint64_t{static_cast<unsigned char>(original.at(pos+i))}<<(8*i);
            return v;
        };
        const auto footer=original.size()-124;
        const auto bucket_start=field(footer+16+2*16), bucket_count=field(footer+24+2*16);
        const auto chunk_start=field(footer+16+3*16);
        std::optional<std::uint64_t> first_chunk;
        for (std::uint64_t i=0;i<bucket_count;++i) {
            const auto at=bucket_start+i*36;
            if (field(at+8)==target_rows) first_chunk=field(at+(incoming ? 24 : 16));
        }
        require(first_chunk.has_value(),"independent fixture locates unique target bucket");
        const auto chunks=(target_rows+1023)/1024;
        require(chunks>6,"target bucket includes remote unselected chunks");
        const auto damaged=temp.path/"ordered-damaged.tb";
        const auto corrupt=[&](std::uint64_t chunk) {
            auto bytes=original;
            const auto at=chunk_start+chunk*52;
            const auto payload=field(at+16);
            bytes.at(payload)^=1;
            write(damaged,bytes);
        };
        corrupt(*first_chunk+chunks-1);
        require(raw(Store::open_disk(damaged,memory),query)==expected,
                "ordered probes do not read a far-away unrelated target payload");
        corrupt(*first_chunk);
        bool checksum=false;
        try {
            raw(Store::open_disk(damaged,memory),query);
        } catch (const std::runtime_error& error) {
            checksum=std::string_view(error.what()).find("disk chunk checksum mismatch")!=std::string_view::npos;
        }
        require(checksum,"ordered probes refuse a touched corrupted target payload");
        auto bad_descriptor=original;
        bad_descriptor.at(chunk_start+*first_chunk*52+51)^=1;
        write(damaged,bad_descriptor);
        checksum=false;
        try {
            raw(Store::open_disk(damaged,memory),query);
        } catch (const std::runtime_error& error) {
            checksum=std::string_view(error.what()).find("disk index checksum mismatch")!=std::string_view::npos;
        }
        require(checksum,"ordered probes refuse a consulted corrupted chunk descriptor");

        const auto new_value="<urn:wal-value>";
        const auto missing=iri("k",0);
        const auto changed=incoming ? std::string(new_value)+" <urn:target> "+missing+" ."
                                    : missing+" <urn:target> "+new_value+" .";
        auto writer=Store::begin_disk(path,memory);
        std::istringstream insert(changed);
        writer.apply(insert,Store::Edit::Insert);
        writer.commit();
        auto current=Store::open_disk(path,memory);
        reset();
        const auto after=run(current,query);
        detail::ordered_probe_test_hook=old_hook;
        require(pairs==0 && after==run(Store::open(path),query) && after.size()==expected.size()+1,
                "ordered final pair falls back on live WAL and sees inserted absent key");
        require(raw(disk,query)==expected,"old ordered view keeps its original witness rows");
        Store::checkpoint(path,memory);
        reset();
        const auto folded=run(Store::open_disk(path,memory),query);
        detail::ordered_probe_test_hook=old_hook;
        require(pairs==1 && folded==after,"ordered final pair reactivates after checkpoint");
    }
    std::cout << "Ordered final disk pair preserves exact raw rows, bounds, CRC scope and WAL fallback\n";
}

}
int main() {
    try {
        ordered_final_pair_disk_join();
        std::cout << "RPG_P0_ISOLATED_EXACT_PASS existing fixture only; prior engine HOLD unchanged\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
