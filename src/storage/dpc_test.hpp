#pragma once
#ifdef TRIPLEBIT_PRIVATE_MEMORY_DPC_TEST
#include <cstdint>
#include <initializer_list>
#include <new>
#include <stop_token>
namespace triplebit::experimental::dpc_test {
enum class Point { None, BorrowDecode, ColdCopy, BeforePosting };
struct Work {
    std::uint64_t deferred=0, callbacks=0, borrowed=0, fallback=0, empty=0;
    std::uint64_t full_copies=0, cold_copies=0, stream_bytes=0, restart_bytes=0, blocks=0;
    std::uint64_t borrow_rows=0, posting_rebuilds=0;
};
inline thread_local Work work{};
inline thread_local Point fault=Point::None;
inline thread_local Point cancel=Point::None;
inline thread_local std::stop_source* cancel_source=nullptr;
inline void reset() noexcept { work={};fault=cancel=Point::None;cancel_source=nullptr; }
inline Work read() noexcept { return work; }
inline void point(Point p) {
    if (p==fault) throw std::bad_alloc();
    if (p==cancel && cancel_source) cancel_source->request_stop();
}
template<class Bucket> inline void copied(const Bucket& b,bool cold) {
    if (cold) ++work.cold_copies; else ++work.full_copies;
    for (const auto* d : {&b.so,&b.os}) for (const auto& block:d->blocks) {
        ++work.blocks;work.stream_bytes+=block.bytes.size();
        work.restart_bytes+=block.restarts.size()*sizeof(std::uint16_t);
    }
}
}
#endif
