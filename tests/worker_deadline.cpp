#include "cli/worker_deadline.hpp"

#include <atomic>
#include <chrono>
#include <iostream>
#include <stdexcept>
#include <string_view>
#include <thread>

using namespace std::chrono_literals;

namespace {
void require(bool value, const char* message) {
    if (!value) throw std::logic_error(message);
}
}

int main() {
    triplebit::detail::WorkerDeadline timer;
    for (unsigned i = 0; i < 1000; ++i)
        timer.run(5s, [](std::stop_token token) {
            require(!token.stop_requested(), "fast request is unexpectedly cancelled");
        });
    for (unsigned i = 0; i < 64; ++i) {
        std::atomic<unsigned> callbacks{0};
        bool timed_out = false;
        try {
            timer.run(1ms, [&](std::stop_token token) {
                std::stop_callback callback(token, [&] { ++callbacks; });
                const auto limit = std::chrono::steady_clock::now() + 5s;
                while (!token.stop_requested() && std::chrono::steady_clock::now() < limit)
                    std::this_thread::yield();
                require(token.stop_requested(), "timer did not cancel request within test bound");
                throw std::runtime_error("query cancelled");
            });
        } catch (const std::runtime_error& error) {
            require(std::string_view(error.what()) == "query timed out", "wrong timeout classification");
            timed_out = true;
        }
        require(timed_out && callbacks == 1, "expected a single timeout callback");
        timer.run(5s, [](std::stop_token token) {
            std::this_thread::sleep_for(2ms);
            require(!token.stop_requested(), "cancelled request contaminated the next request");
        });
    }

    bool other = false;
    try {
        timer.run(5s, [](std::stop_token) { throw std::runtime_error("other"); });
    } catch (const std::runtime_error& error) {
        require(std::string_view(error.what()) == "other", "unrelated error changed");
        other = true;
    }
    require(other, "expected application error");
    timer.run(0ms, [](std::stop_token token) {
        require(!token.stop_possible(), "zero deadline enables cancellation");
    });
    std::cout << "Resident worker deadlines: exact cancellation, callback completion, exception preservation and fresh request isolation\n";
}
