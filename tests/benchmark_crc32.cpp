// Independent kernel comparison: original bytewise reflected CRC versus
// the production slicing-by-eight implementation, same bytes and chunks.
#include "storage/checksum.hpp"
#include <array>
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <ctime>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace {
constexpr auto table = [] {
    std::array<std::uint32_t, 256> result{};
    for (std::uint32_t i = 0; i < result.size(); ++i) {
        auto value = i;
        for (int bit = 0; bit < 8; ++bit)
            value = (value >> 1) ^ ((value & 1) ? 0xedb88320U : 0U);
        result[i] = value;
    }
    return result;
}();
class Scalar {
public:
    void update(const void* data, std::size_t size) {
        const auto* bytes = static_cast<const std::uint8_t*>(data);
        for (std::size_t i = 0; i < size; ++i) state_ = (state_ >> 8) ^ table[(state_ ^ bytes[i]) & 0xffU];
    }
    std::uint32_t value() const { return ~state_; }
private:
    std::uint32_t state_ = 0xffffffffU;
};
template<class Crc>
std::uint32_t measure(const std::vector<std::uint8_t>& input,std::size_t chunk,std::string_view arm) {
    const auto start = std::chrono::steady_clock::now();
    const auto cpu = std::clock();
    Crc crc;
    for (unsigned round=0;round<16;++round) {
        for (std::size_t pos=1;pos<input.size();) {
            const auto n=std::min(chunk,input.size()-pos);
            crc.update(input.data()+pos,n);
            pos+=n;
        }
    }
    const auto clocks=std::clock()-cpu;
    const auto ns=std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now()-start).count();
    const auto value=crc.value();
    std::cout<<"{\"arm\":\""<<arm<<"\",\"chunk\":"<<chunk<<",\"bytes\":"<<(input.size()-1)*16
             <<",\"wall_ns\":"<<ns<<",\"cpu_seconds\":"<<double(clocks)/CLOCKS_PER_SEC
             <<",\"checksum\":"<<value<<"}\n";
    return value;
}
}
int main() {
    std::mt19937 random(12345);
    std::vector<std::uint8_t> input((4<<20)+1);
    for (auto& v:input)v=static_cast<std::uint8_t>(random());
    for (std::size_t chunk : {8,32,512,4096,65536,1048576}) {
        const auto a=measure<Scalar>(input,chunk,"baseline-a");
        const auto b=measure<triplebit::detail::Checksum>(input,chunk,"candidate-a");
        const auto c=measure<triplebit::detail::Checksum>(input,chunk,"candidate-b");
        const auto d=measure<Scalar>(input,chunk,"baseline-b");
        if (a!=b||a!=c||a!=d) throw std::runtime_error("CRC mismatch");
    }
}
