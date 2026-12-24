#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace triplebit::detail {

inline constexpr auto crc_tables = [] {
    std::array<std::array<std::uint32_t, 256>, 8> table{};
    for (std::uint32_t i = 0; i < table[0].size(); ++i) {
        auto value = i;
        for (int bit = 0; bit < 8; ++bit) {
            value = (value >> 1) ^ ((value & 1) != 0 ? 0xedb88320U : 0U);
        }
        table[0][i] = value;
    }
    for (std::size_t slice = 1; slice < table.size(); ++slice) {
        for (std::size_t i = 0; i < table[slice].size(); ++i) {
            const auto v = table[slice-1][i];
            table[slice][i] = (v >> 8) ^ table[0][v & 0xffU];
        }
    }
    return table;
}();

class Checksum {
public:
    void update(const void* data, std::size_t size) {
        const auto* bytes = static_cast<const std::uint8_t*>(data);
        // Same reflected IEEE CRC-32. Read bytes explicitly: no alignment,
        // host-endian, aliasing or out-of-bounds assumptions.
        while (size >= 8) {
            const auto v = state_ ^ (std::uint32_t(bytes[0]) |
                (std::uint32_t(bytes[1]) << 8) |
                (std::uint32_t(bytes[2]) << 16) |
                (std::uint32_t(bytes[3]) << 24));
            state_ = crc_tables[7][v & 0xffU] ^
                crc_tables[6][(v >> 8) & 0xffU] ^
                crc_tables[5][(v >> 16) & 0xffU] ^
                crc_tables[4][v >> 24] ^ crc_tables[3][bytes[4]] ^
                crc_tables[2][bytes[5]] ^ crc_tables[1][bytes[6]] ^ crc_tables[0][bytes[7]];
            bytes += 8;
            size -= 8;
        }
        while (size != 0) {
            state_ = (state_ >> 8) ^ crc_tables[0][(state_ ^ *bytes++) & 0xffU];
            --size;
        }
    }

    std::uint32_t value() const { return ~state_; }

private:
    std::uint32_t state_ = 0xffffffffU;
};

} // namespace triplebit::detail
