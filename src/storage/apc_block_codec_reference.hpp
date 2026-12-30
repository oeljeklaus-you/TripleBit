#pragma once
// Private correctness-only codec sink/span experiment. No persistent format or public API.
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_BLOCK_CODEC_REFERENCE
#error explicit private APC block codec reference required
#endif
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_PAYLOAD_POOL_REFERENCE
#error prior private PBP primitive required
#endif
#include <triplebit.hpp>
#include <array>
#include <bit>
#include <cstring>
#include <limits>
#include <span>
#include <stdexcept>
#include <stop_token>
#include <type_traits>
namespace triplebit::detail::apc_block_codec {
template<class Sink> inline void append_id(Sink& bytes, std::uint64_t value, unsigned role) {
    do {
        bytes.push_back(static_cast<std::uint8_t>((value & 0x7fU) | role));
        value >>= 7;
    } while (value != 0);
}

inline std::uint64_t read_id(std::span<const std::uint8_t> bytes, std::size_t& offset, unsigned role) {
    if(offset>bytes.size()) throw std::runtime_error("invalid Triple Matrix ID encoding");
#ifndef TRIPLEBIT_FORCE_SCALAR_ID_DECODE
    // The high bit changes role between adjacent key/delta IDs. With eight
    // readable bytes, find the first other-role byte in one integer word,
    // then compact the low seven bits of each of at most five ID bytes.
    // No vector ISA or alignment assumption; unsupported endian order,
    // short tails, malformed and noncanonical encodings use the exact
    // original decoder (including its exception and offset behavior).
    if constexpr (std::endian::native == std::endian::little) {
        if ((role == 0 || role == 0x80U) && offset <= bytes.size() && bytes.size() - offset >= 8) {
            static_assert(sizeof(std::uint64_t) == 8);
            constexpr std::uint64_t roles = 0x8080808080808080ULL;
            std::uint64_t word;
            std::memcpy(&word, bytes.data() + offset, sizeof(word));
            const auto changed = (word ^ (role == 0x80U ? roles : 0ULL)) & roles;
            const auto length = static_cast<unsigned>(std::countr_zero(changed)) / 8U;
            if (length >= 1 && length <= 5 &&
                (length == 1 || ((word >> ((length - 1) * 8)) & 0x7fU) != 0)) {
                const auto packed = (word & 0x000000000000007fULL) |
                    ((word & 0x0000000000007f00ULL) >> 1) |
                    ((word & 0x00000000007f0000ULL) >> 2) |
                    ((word & 0x000000007f000000ULL) >> 3) |
                    ((word & 0x0000007f00000000ULL) >> 4);
                offset += length;
                return packed & ((std::uint64_t{1} << (length * 7)) - 1);
            }
        }
    }
#endif
    std::uint64_t value = 0;
    unsigned shift = 0;
    unsigned digit;
    do {
        if (offset == bytes.size() || (bytes[offset] & 0x80U) != role || shift == 35) {
            throw std::runtime_error("invalid Triple Matrix ID encoding");
        }
        digit = bytes[offset++] & 0x7fU;
        value |= std::uint64_t{digit} << shift;
        shift += 7;
    } while (offset < bytes.size() && (bytes[offset] & 0x80U) == role);
    if (shift > 7 && digit == 0) {
        throw std::runtime_error("invalid Triple Matrix ID value");
    }
    return value;
}

inline Pair decode(std::span<const std::uint8_t> bytes, std::size_t& offset, bool object_first) {
    const auto key_role = object_first ? 0x80U : 0U;
    const auto key = read_id(bytes, offset, key_role);
    const auto encoded_delta = read_id(bytes, offset, key_role ^ 0x80U);
    constexpr auto max_id = std::numeric_limits<Id>::max();
    if (key == 0 || key > max_id || encoded_delta > 2 * std::uint64_t{max_id}) {
        throw std::runtime_error("invalid Triple Matrix ID value");
    }
    const auto magnitude = static_cast<std::int64_t>(encoded_delta >> 1);
    const auto delta = (encoded_delta & 1U) != 0 ? -magnitude - 1 : magnitude;
    const auto value = static_cast<std::int64_t>(key) + delta;
    if (value <= 0 || value > max_id) throw std::runtime_error("invalid Triple Matrix ID delta");
    return {static_cast<Id>(key), static_cast<Id>(value)};
}

template<class Bytes, class Restarts>
inline void append_row(Bytes& bytes, Restarts& restarts, std::size_t row, Pair pair, bool object_first) {
    if (row % 8 == 0) restarts.push_back(static_cast<std::uint16_t>(bytes.size()));
    const auto key_role = object_first ? 0x80U : 0U;
    const auto [key, value] = pair;
    append_id(bytes, key, key_role);
    const auto delta = std::int64_t{value} - key;
    const auto encoded_delta = delta < 0 ? -2 * delta - 1 : 2 * delta;
    append_id(bytes, static_cast<std::uint64_t>(encoded_delta), key_role ^ 0x80U);
}

template<class T, std::size_t N> struct FixedSink {
    std::array<T,N> data{};
    std::size_t used{};
    std::size_t size() const noexcept { return used; }
    void push_back(T v) {
        if (used >= N) throw std::length_error("APC codec sink capacity");
        data[used++] = v;
    }
    std::span<const T> view() const noexcept { return {data.data(),used}; }
};
inline constexpr std::size_t max_rows=1024, max_bytes=max_rows*10, max_restarts=max_rows/8;
struct Payload {
    FixedSink<std::uint8_t,max_bytes> bytes;
    FixedSink<std::uint16_t,max_restarts> restarts;
    Id min_key{},max_key{};
    std::size_t rows{};
    bool object_first{};
};
static_assert(sizeof(Id)==4 && sizeof(std::uint16_t)==2);
static_assert(std::is_trivially_destructible_v<Payload> && std::is_standard_layout_v<Payload>);
static_assert(sizeof(Payload)<=10624 && alignof(Payload)<=4096);
inline void check_input(std::span<const Pair> rows) {
    if (rows.empty() || rows.size()>max_rows) throw std::length_error("APC codec one nonempty block");
    for (std::size_t i=0;i<rows.size();++i)
        if (!rows[i].first || !rows[i].second || (i && !(rows[i-1]<rows[i])))
            throw std::invalid_argument("APC codec sorted nonzero pairs");
}
inline void encode(Payload& out,std::span<const Pair> rows,bool object_first,std::stop_token stop) {
    check_input(rows);
    if (out.bytes.used || out.restarts.used || out.rows) throw std::logic_error("APC codec fresh payload only");
    if (stop.stop_requested()) throw std::runtime_error("query cancelled");
    out.min_key=rows.front().first;out.max_key=rows.back().first;out.object_first=object_first;
    for(std::size_t i=0;i<rows.size();++i) {
        if(stop.stop_requested()) throw std::runtime_error("query cancelled");
        append_row(out.bytes,out.restarts,i,rows[i],object_first);
    }
    if(stop.stop_requested()) throw std::runtime_error("query cancelled");
    out.rows=rows.size();
}
inline Pair at(const Payload& b,std::size_t row) {
    if(row>=b.rows || row/8>=b.restarts.used) throw std::out_of_range("APC codec row bound");
    std::size_t offset=b.restarts.data[row/8];
    if(offset>=b.bytes.used) throw std::out_of_range("APC codec restart bound");
    for(std::size_t i=0;i<row%8;++i)(void)decode(b.bytes.view(),offset,b.object_first);
    return decode(b.bytes.view(),offset,b.object_first);
}
} // namespace triplebit::detail::apc_block_codec
