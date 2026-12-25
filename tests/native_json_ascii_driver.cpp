// Test-only driver for the exact opportunistic parser, no native engine.
#include "../src/cli/protocol_json.hpp"
#include <iostream>
#include <iterator>
#include <string>

int main() {
    const std::string raw((std::istreambuf_iterator<char>(std::cin)), {});
    if (const auto json = triplebit::cli_detail::ascii_select_json(raw)) {
        std::cout << *json;
        return std::cout ? 0 : 2;
    }
    return 3; // unchanged TSV fallback
}
