#pragma once

#include "graph.hpp"

#include <limits>

namespace triplebit::detail {

struct Graph::Disk {
    enum Table { Terms, Lexical, Buckets, Chunks, Outgoing, Incoming, TableCount };
    struct Section {
        std::uint64_t offset = 0, count = 0;
    };
    using Record = std::array<std::uint64_t, 6>;
    static constexpr std::array<std::size_t, TableCount> widths{5, 1, 4, 6, 3, 3};
    static constexpr std::uint64_t record_size(Table table) { return widths[table] * 8 + 4; }
    static constexpr std::size_t footer_size = (2 + 2 * TableCount) * 8 + 4 + 8;

    Disk(int fd, std::uint64_t size);
    ~Disk();
    Disk(const Disk&) = delete;
    Disk& operator=(const Disk&) = delete;

    std::uint64_t count(Table table) const { return sections[table].count; }
    Record record(Table table, std::uint64_t index) const;
    std::uint64_t lower(Table table, std::uint64_t first, std::uint64_t last,
                        std::size_t field, std::uint64_t value) const;
    std::pair<std::uint64_t, std::uint64_t> postings(bool incoming, Id id) const;
    std::uint64_t degree(bool incoming, Id id, Id predicate, DegreeCache::Prefix* prefix = nullptr) const;
    Record bucket(Id predicate) const;
    Id lookup(std::string_view term) const;
    std::pair<std::uint64_t, Id> lexical_position(std::string_view term) const;
    void read_term(Id id, std::pmr::string& term,
                   std::size_t max_bytes = std::numeric_limits<std::size_t>::max(),
                   TermPages* pages = nullptr) const;
    void load_block(std::uint64_t index, bool reversed, Block& block) const;

    std::uint64_t triples = 0;
    std::uint64_t base_end = 0;  // End of the sequential snapshot including its checksum.
    std::array<Section, TableCount> sections{};

private:
    friend struct Snapshot;
    // Only used while rebuilding a single immutable WAL overlay.
    struct LexicalProbes {
        struct Entry {
            std::uint64_t index = std::numeric_limits<std::uint64_t>::max();
            Id id = 0;
            std::size_t length = 0;
            std::array<char, 96> text{};
        };
        std::array<Entry, 31> entries{};
    };
    std::pair<std::uint64_t, Id> lexical_position(std::string_view term, LexicalProbes* cache) const;
    void read(std::uint64_t offset, void* buffer, std::size_t size) const;
    Record term_location(Id id, TermPages* pages = nullptr) const;
    // Verification walks the immutable dictionary in ID order. Keep separate
    // bounded prefix and suffix payload pages; every term CRC is still checked.
    struct VerificationTermPayloadPages {
        struct Page {
            std::uint64_t first = std::numeric_limits<std::uint64_t>::max();
            std::size_t count = 0;
            std::array<char, 4096> bytes{};
        };
        Page prefix, suffix;
    };
    void read_term(Id id, std::pmr::string& term, std::size_t max_bytes, TermPages* pages,
                   VerificationTermPayloadPages* payloads) const;
    void read_verification_payload(VerificationTermPayloadPages::Page& page, std::uint64_t offset,
                                   char* out, std::size_t length) const;
    int fd_;
    std::uint64_t size_;
};

}  // namespace triplebit::detail
