#include "../experiments/write_admission/graph_edit_admission.hpp"

#include <chrono>
#include <cstdlib>
#include <functional>
#include <future>
#include <iostream>
#include <set>
#include <sstream>
#include <streambuf>
#include <thread>
#include <unistd.h>

namespace {
using namespace triplebit;
using namespace std::chrono_literals;
using Gate = experimental::GraphEditAdmission;
constexpr auto a = "<urn:a>", b = "<urn:b>", other = "<urn:other>";

void check(bool value, const char* error) {
    if (!value) throw std::runtime_error(error);
}

template<class E, class Call>
void rejects(Call call, const char* error) {
    try { call(); }
    catch (const E&) { return; }
    throw std::runtime_error(error);
}

struct Fixture {
    Fixture() {
        auto name = (std::filesystem::temp_directory_path() / "triplebit-admit-XXXXXX").string();
        const auto path = ::mkdtemp(name.data());
        if (!path) throw std::runtime_error("cannot create admission test fixture");
        root = path;
    }
    ~Fixture() { std::error_code error; std::filesystem::remove_all(root, error); }
    std::filesystem::path root;
};

class OnFirstRead : public std::streambuf {
public:
    OnFirstRead(std::string data, std::function<void()> callback)
        : data_(std::move(data)), callback_(std::move(callback)) {}
private:
    int_type underflow() override {
        if (read_) return traits_type::eof();
        read_ = true;
        callback_();
        if (data_.empty()) return traits_type::eof();
        setg(data_.data(), data_.data(), data_.data() + data_.size());
        return traits_type::to_int_type(*gptr());
    }
    std::string data_;
    std::function<void()> callback_;
    bool read_ = false;
};

std::string triple(const char* term) { return std::string(term) + " <urn:p> <urn:o> .\n"; }

Store::UpdateResult put(Gate& gate, const char* graph, const char* term, std::stop_token stop = {}) {
    std::istringstream del, ins(triple(term));
    return gate.apply(graph, del, ins, stop);
}

void wait_depth(Gate& gate, std::size_t target) {
    const auto until = std::chrono::steady_clock::now() + 5s;
    while (gate.status(a).waiting != target && std::chrono::steady_clock::now() < until)
        std::this_thread::sleep_for(1ms);
    check(gate.status(a).waiting == target, "did not observe expected queue depth");
}

std::set<std::string> rdf(const Dataset& view) {
    std::istringstream q("SELECT ?s ?p ?o { ?s ?p ?o }");
    const auto query = parse_query(q);
    std::set<std::string> out;
    view.visit_graphs([&](std::string_view name, const Store& store) {
        store.select(query, [&](const auto& row) {
            out.insert(std::string(name) + " " + std::string(row[0]) + " " +
                       std::string(row[1]) + " " + std::string(row[2]));
        });
    });
    return out;
}

void run() {
    const Fixture temp;
    const auto dir = temp.root / "data";
    Dataset initial(Store{});
    for (const auto g : {a, b, other}) initial.add_graph(g, Store{});
    DatasetStore::create(dir, initial);
    Gate gate(dir, {a, b, ""}, 2, 4 * 1024 * 1024);
    rejects<std::invalid_argument>([&] { Gate bad(dir, {"<urn:absent>"}, 2); }, "unregistered lane");
    const auto pinned = DatasetStore::open_disk(dir, 4 * 1024 * 1024);
    std::promise<void> read_started, resume;
    auto started = read_started.get_future();
    auto resumed = resume.get_future();
    auto holder = std::async(std::launch::async, [&] {
        OnFirstRead buffer(triple("<urn:loser>"), [&] {
            read_started.set_value();
            check(resumed.wait_for(15s) == std::future_status::ready, "test input was not released");
        });
        std::istringstream del;
        std::istream ins(&buffer);
        rejects<Gate::Conflict>([&] { gate.apply(a, del, ins); }, "uncoordinated writer must conflict");
    });
    check(started.wait_for(5s) == std::future_status::ready && gate.status(a).active, "active graph not held");
    std::stop_source cancellation;
    auto cancelled = std::async(std::launch::async, [&] {
        OnFirstRead buffer(triple("<urn:cancelled>"), [] { throw std::logic_error("cancelled input was read"); });
        std::istringstream del;
        std::istream ins(&buffer);
        rejects<Gate::Cancelled>([&] { gate.apply(a, del, ins, cancellation.get_token()); }, "no queued cancellation");
    });
    wait_depth(gate, 1);
    std::mutex order_mutex;
    std::vector<std::string> order;
    const auto submit = [&](const char* term) {
        OnFirstRead buffer(triple(term), [&] {
            std::lock_guard lock(order_mutex);
            order.emplace_back(term);
        });
        std::istringstream del;
        std::istream ins(&buffer);
        check(gate.apply(a, del, ins).inserted == 1, "queued edit failed");
    };
    auto first = std::async(std::launch::async, submit, "<urn:first>");
    wait_depth(gate, 2);
    OnFirstRead rejected(triple("<urn:rejected>"), [] { throw std::logic_error("rejected input was read"); });
    std::istringstream del;
    std::istream refused(&rejected);
    rejects<Gate::Full>([&] { gate.apply(a, del, refused); }, "capacity was not enforced");
    cancellation.request_stop();
    check(cancelled.wait_for(5s) == std::future_status::ready, "cancellation failed to wake a waiter");
    cancelled.get();
    wait_depth(gate, 1);
    auto second = std::async(std::launch::async, submit, "<urn:second>");
    wait_depth(gate, 2);

    auto independent = std::async(std::launch::async, [&] { return put(gate, b, "<urn:independent>"); });
    check(independent.wait_for(5s) == std::future_status::ready &&
          independent.get().inserted == 1 && gate.status(a).active, "other graph was blocked");

    {
        auto external = DatasetStore::begin_graph_edits(dir);
        std::istringstream edit(triple("<urn:external>"));
        external.apply(a, edit, Store::Edit::Insert);
        check(external.commit().inserted == 1, "native writer failed");
    }
    resume.set_value();
    holder.get();
    first.get();
    second.get();
    check(order == std::vector<std::string>{"<urn:first>", "<urn:second>"}, "FIFO order changed");
    check(!gate.status(a).active && gate.status(a).waiting == 0, "lane leaked capacity");

    rejects<std::invalid_argument>([&] { gate.apply(other, del, refused); }, "allowlist was bypassed");
    rejects<Gate::Cancelled>([&] { gate.apply(a, del, refused, cancellation.get_token()); }, "pre-cancel failed");
    std::istringstream erase_first(triple("<urn:first>")), bad("malformed N-Triples\n");
    rejects<std::exception>([&] { gate.apply(a, erase_first, bad); }, "invalid edit was accepted");
    check(put(gate, a, "<urn:after-error>").inserted == 1, "exception did not release lane");
    std::istringstream erase_after(triple("<urn:after-error>")), add_after(triple("<urn:after-replace>"));
    const auto replaced = gate.apply(a, erase_after, add_after);
    check(replaced.deleted == 1 && replaced.inserted == 1, "mixed graph edit did not commit atomically");
    check(put(gate, "", "<urn:default>").inserted == 1, "default graph edit failed");
    check(rdf(pinned).empty(), "old snapshot changed");
    const std::set<std::string> expected{
        " <urn:default> <urn:p> <urn:o>", "<urn:a> <urn:after-replace> <urn:p> <urn:o>",
        "<urn:a> <urn:external> <urn:p> <urn:o>", "<urn:a> <urn:first> <urn:p> <urn:o>",
        "<urn:a> <urn:second> <urn:p> <urn:o>", "<urn:b> <urn:independent> <urn:p> <urn:o>"
    };
    check(rdf(DatasetStore::open(dir)) == expected, "reopened RDF differs");
    check(DatasetStore::checkpoint(dir, 4 * 1024 * 1024) == 3 &&
          DatasetStore::verify(dir) == 4 && rdf(DatasetStore::open(dir)) == expected,
          "checkpointed RDF or graph inventory differs");
}
} // namespace

int main() {
    try {
        run();
        std::cout << "Embedded graph admission verified FIFO, caps, cancellation, conflict and exact RDF\n";
    } catch (const std::exception& error) {
        std::cerr << "embedded graph admission: " << error.what() << '\n';
        return 1;
    }
}
