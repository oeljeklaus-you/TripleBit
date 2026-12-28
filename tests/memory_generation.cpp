// Internal volatile-generation concurrency qualification. No durable paths.
#include "storage/memory_generation.hpp"

#include <exception>
#include <fstream>
#include <iostream>
#include <latch>
#include <optional>
#include <set>
#include <thread>
#include <tuple>
#include <vector>
#include <sys/resource.h>
#include <unistd.h>

namespace triplebit::experimental {
struct MemoryGenerationTestAccess {
    template<class Hook>
    static auto update(MemoryGenerationOwner& owner, std::string_view body,
                       MemoryGenerationOwner::Version expected, std::stop_token stop, Hook hook) {
        return owner.update_impl(body, expected, stop, std::move(hook));
    }
};
}

namespace {
using Owner = triplebit::experimental::MemoryGenerationOwner;
using Access = triplebit::experimental::MemoryGenerationTestAccess;
using Triple = std::tuple<std::string, std::string, std::string>;
using Rows = std::set<Triple>;
constexpr auto query = "SELECT ?s ?p ?o WHERE { ?s ?p ?o }";
constexpr auto old_request = "INSERT DATA { <urn:a> <urn:p> <urn:old> . <urn:b> <urn:p> <urn:old> . }";
constexpr auto change_request =
    "DELETE DATA { <urn:a> <urn:p> <urn:old> . <urn:b> <urn:p> <urn:old> . };"
    "INSERT DATA { <urn:a> <urn:p> <urn:new> . <urn:b> <urn:p> <urn:new> . }";
constexpr auto revert_request =
    "DELETE DATA { <urn:a> <urn:p> <urn:new> . <urn:b> <urn:p> <urn:new> . };"
    "INSERT DATA { <urn:a> <urn:p> <urn:old> . <urn:b> <urn:p> <urn:old> . }";
const Rows old_rows{{"<urn:a>","<urn:p>","<urn:old>"},{"<urn:b>","<urn:p>","<urn:old>"}};
const Rows new_rows{{"<urn:a>","<urn:p>","<urn:new>"},{"<urn:b>","<urn:p>","<urn:new>"}};

void require(bool value, const char* reason) {
    if (!value) throw std::runtime_error(reason);
}
template<class Error, class Action>
void refused(Action action, const char* reason) {
    try { action(); }
    catch (const Error&) { return; }
    throw std::runtime_error(reason);
}
template<class Action>
void cancelled(Action action, const char* reason) {
    try { action(); }
    catch (const std::runtime_error& error) {
        require(std::string_view(error.what()) == "query cancelled", "unexpected cancellation diagnostic");
        return;
    }
    throw std::runtime_error(reason);
}
Rows all(const Owner::ReadPin& pin) {
    Rows rows;
    std::size_t count = 0;
    pin.select(query, [&](const triplebit::Store::Row& row) {
        require(row.size() == 3, "row shape");
        rows.emplace(std::string(row[0]), std::string(row[1]), std::string(row[2]));
        ++count;
    });
    require(count == rows.size() && count == pin.size(), "duplicate/missing triples");
    return rows;
}
Owner::Version seed(Owner& owner) {
    const auto zero = owner.version();
    const auto committed = owner.update(old_request, zero);
    require(committed.previous == zero && committed.current.epoch == zero.epoch &&
            committed.current.revision == zero.revision + 1 &&
            committed.changes.inserted == 2 && !committed.changes.deleted, "seed receipt");
    return committed.current;
}
struct OpenGate {
    std::latch& gate;
    bool opened = false;
    void open() { if (!opened) { gate.count_down(); opened = true; } }
    ~OpenGate() { open(); }
};

void reader_grid(std::size_t n) {
    Owner owner({n, 2, 32, 4096});
    const auto v1 = seed(owner);
    std::latch pinned(static_cast<std::ptrdiff_t>(n)), published(1);
    std::vector<std::exception_ptr> errors(n);
    std::vector<std::jthread> threads;
    threads.reserve(n);
    OpenGate release{published}; // Before thread vector destruction on exceptions.
    for (std::size_t i = 0; i < n; ++i) {
        threads.emplace_back([&, i] {
            std::optional<Owner::ReadPin> old;
            try {
                old.emplace(owner.pin());
                require(old->version() == v1 && all(*old) == old_rows, "old pin");
            } catch (...) { errors[i] = std::current_exception(); }
            pinned.count_down();
            published.wait();
            if (errors[i]) return;
            try {
                require(old->version() == v1 && all(*old) == old_rows, "old changed after commit");
                old.reset();
                auto fresh = owner.pin();
                require(fresh.version().epoch == v1.epoch &&
                        fresh.version().revision == v1.revision + 1 &&
                        all(fresh) == new_rows, "new snapshot mixed or incorrect");
            } catch (...) { errors[i] = std::current_exception(); }
        });
    }
    pinned.wait();
    refused<Owner::Busy>([&] { (void)owner.pin(); }, "reader admission did not refuse");
    const auto receipt = owner.update(change_request, v1);
    require(receipt.changes.inserted == 2 && receipt.changes.deleted == 2, "change receipt");
    release.open();
    for (auto& thread : threads) thread.join();
    for (const auto& error : errors) if (error) std::rethrow_exception(error);
    require(all(owner.pin()) == new_rows, "reader release/admission");
}

void retained_and_noop() {
    Owner owner({2, 2, 32, 4096});
    const auto v1 = seed(owner);
    std::optional<Owner::ReadPin> a(owner.pin());
    const auto v2 = owner.update(change_request, v1).current;
    auto b = owner.pin();
    require(all(*a) == old_rows && all(b) == new_rows &&
            a->version() == v1 && b.version() == v2, "coherent simultaneous generations");
    refused<Owner::Busy>([&] { owner.update(revert_request, v2); }, "retention did not refuse");
    require(owner.version() == v2, "retention refusal published");
    a.reset();
    const auto v3 = owner.update(revert_request, v2).current;
    require(all(b) == new_rows && all(owner.pin()) == old_rows, "released generation or old pin");
    // Release b in a separate scope by moving it; no retained version must remain.
    { [[maybe_unused]] auto release_b = std::move(b); }
    const auto noop = owner.update(old_request, v3);
    require(noop.previous == v3 && noop.current == v3 &&
            !noop.changes.inserted && !noop.changes.deleted, "no-op version changed");
    refused<Owner::Stale>([&] { owner.update(change_request, v2); }, "stale version accepted");
    Owner other({1,2,8,1024});
    refused<Owner::Stale>([&] { other.update(old_request, v3); }, "foreign epoch accepted");
}

void cancellation_and_busy() {
    Owner owner({2, 2, 32, 4096});
    const auto v1 = seed(owner);
    std::stop_source stop;
    stop.request_stop();
    cancelled([&] { owner.update(change_request, v1, stop.get_token()); },
              "pre-cancelled write accepted");
    cancelled([&] { (void)owner.pin(stop.get_token()); },
              "pre-cancelled pin accepted");
    std::stop_source late;
    bool reached = false;
    cancelled([&] {
        Access::update(owner, change_request, v1, late.get_token(), [&] {
            reached = true;
            late.request_stop();
        });
    }, "prepared cancelled write accepted");
    require(reached, "late cancellation hook not reached");
    refused<std::logic_error>([&] {
        Access::update(owner, change_request, v1, {}, [] { throw std::logic_error("test abort"); });
    }, "prepared exception did not abort");
    refused<std::invalid_argument>([&] {
        owner.update("INSERT DATA { <urn:c> <urn:p> <urn:d> . }; CLEAR DEFAULT", v1);
    }, "unsupported partial update accepted");
    require(owner.version() == v1 && all(owner.pin()) == old_rows, "aborted write published");

    std::latch staged(1), proceed(1);
    std::exception_ptr failure;
    std::optional<Owner::Commit> receipt;
    std::vector<std::jthread> writers;
    OpenGate release{proceed};
    writers.emplace_back([&] {
        bool signalled = false;
        try {
            receipt = Access::update(owner, change_request, v1, {}, [&] {
                signalled = true;
                staged.count_down();
                proceed.wait();
            });
        } catch (...) {
            failure = std::current_exception();
            if (!signalled) staged.count_down();
        }
    });
    staged.wait();
    {
        auto old = owner.pin();
        require(old.version() == v1 && all(old) == old_rows, "unpublished stage visible");
        refused<Owner::Busy>([&] { owner.update(change_request, v1); }, "writer admission did not refuse");
        release.open();
        writers[0].join();
        if (failure) std::rethrow_exception(failure);
        require(receipt && receipt->previous == v1 && receipt->current.revision == v1.revision + 1,
                "writer receipt missing");
        require(all(old) == old_rows && all(owner.pin()) == new_rows, "old/new after writer release");
    }
    refused<Owner::Stale>([&] { owner.update(change_request, v1); }, "stale race accepted");
}

void active_cursor_across_publication() {
    Owner owner({2, 2, 32, 4096});
    const auto v1 = seed(owner);
    std::latch entered(1), proceed(1);
    std::exception_ptr failure;
    Rows streamed;
    std::size_t count = 0;
    std::vector<std::jthread> readers;
    OpenGate release{proceed};
    readers.emplace_back([&] {
        bool signalled = false;
        try {
            auto pin = owner.pin();
            require(pin.version() == v1, "stream pin version");
            pin.select(query, [&](const triplebit::Store::Row& row) {
                require(row.size() == 3, "stream row shape");
                if (count == 0) {
                    signalled = true;
                    entered.count_down();
                    proceed.wait();
                }
                streamed.emplace(std::string(row[0]), std::string(row[1]), std::string(row[2]));
                ++count;
            });
            require(pin.version() == v1, "stream pin version changed");
        } catch (...) {
            failure = std::current_exception();
        }
        if (!signalled) entered.count_down();
    });
    entered.wait();
    const auto receipt = owner.update(change_request, v1);
    require(receipt.changes.inserted == 2 && receipt.changes.deleted == 2,
            "stream concurrent commit receipt");
    require(all(owner.pin()) == new_rows, "new reader sees old stream");
    release.open();
    readers[0].join();
    if (failure) std::rethrow_exception(failure);
    require(count == old_rows.size() && streamed == old_rows,
            "stream changed generation or duplicated rows");
    require(all(owner.pin()) == new_rows, "stream permit leaked");
}
void lifetime_and_bounds() {
    std::optional<Owner::ReadPin> orphan;
    {
        Owner owner({1,2,2,std::string_view(old_request).size()});
        const auto v1 = seed(owner);
        auto pin = owner.pin();
        refused<Owner::Busy>([&] { (void)owner.pin(); }, "second pin accepted");
        refused<std::logic_error>([&] {
            pin.select(query, [&](const auto&) { throw std::logic_error("callback abort"); });
        }, "callback exception lost");
        pin.select(query, [&](const auto&) {
            refused<Owner::Busy>([&] { (void)pin.ask("ASK { ?s ?p ?o }"); }, "pin concurrent use accepted");
        });
        require(pin.ask("ASK { <urn:a> <urn:p> <urn:old> }"), "ASK");
        refused<std::invalid_argument>([&] {
            pin.select("SELECT ?s WHERE { GRAPH <urn:g> { ?s ?p ?o } }", [](const auto&) {});
        }, "named query accepted");
        refused<Owner::Busy>([&] { owner.update(change_request, v1); }, "input budget accepted");
        orphan.emplace(std::move(pin));
    }
    require(all(*orphan) == old_rows, "pin did not outlive owner");
    orphan.reset();
    Owner capped({1,2,1,4096});
    const auto zero = capped.version();
    refused<Owner::Busy>([&] { capped.update(old_request, zero); }, "triple budget accepted");
    require(capped.version() == zero && all(capped.pin()).empty(), "budget refusal published");
    const std::string oversized(1024 * 1024 + 1, 'x');
    refused<std::length_error>([&] { capped.update(oversized, zero); }, "oversized update accepted");
}

void hard_process_cap() {
    // Optional external qualification, not a per-owner byte-accounting claim.
    // Sanitizer builds run the functional test without this virtual-memory cap.
    constexpr rlim_t requested = 256 * 1024 * 1024;
    struct rlimit limit{};
    require(getrlimit(RLIMIT_AS, &limit) == 0, "getrlimit");
    if (limit.rlim_cur == RLIM_INFINITY || limit.rlim_cur > requested) {
        limit.rlim_cur = requested;
        require(setrlimit(RLIMIT_AS, &limit) == 0, "setrlimit");
    }
    require(getrlimit(RLIMIT_AS, &limit) == 0 && limit.rlim_cur <= requested, "unbounded process");
    std::ifstream statm("/proc/self/statm");
    std::uint64_t pages = 0;
    const auto page_size = sysconf(_SC_PAGESIZE);
    require(page_size > 0 && static_cast<bool>(statm >> pages) &&
            pages <= limit.rlim_cur / static_cast<rlim_t>(page_size), "existing mappings exceed cap");
}
}

int main(int argc, char** argv) {
    try {
        if (argc == 2 && std::string_view(argv[1]) == "--address-space-cap") hard_process_cap();
        else require(argc == 1, "unexpected option");
        for (auto n : {2U, 4U, 8U}) reader_grid(n);
        retained_and_noop();
        cancellation_and_busy();
        active_cursor_across_publication();
        lifetime_and_bounds();
        std::cout << "PASS volatile 2/4/8 readers, atomic old/new, serialized writer, bounds and lifetime\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
