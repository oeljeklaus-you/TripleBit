#include "storage/overlay_estimates.hpp"
#include <iostream>
#include <stdexcept>
#include <vector>

using triplebit::detail::OverlayEstimates;
int main() {
    const auto require = [](bool value, const char* message) {
        if (!value) throw std::runtime_error(message);
    };
    OverlayEstimates exact;
    exact.change(1, 2, 3, true);
    require(exact.predicate(2) == 1 && exact.degree(false, 2, 1) == 1 &&
            exact.degree(true, 2, 3) == 1, "positive exact deltas");
    require(exact.predicate(9) == 0 && exact.degree(false, 2, 7) == 0,
            "untouched lookup has zero delta before collision");
    exact.change(1, 2, 3, false);
    require(exact.predicate(2) == 0 && exact.degree(true, 2, 3) == 0,
            "insert/delete cancels");
    exact.change(1, 2, 3, false);
    require(exact.predicate(2) == -1 && exact.degree(true, 2, 3) == -1,
            "deletion from base");
    exact.change(1, 2, 3, true);
    require(exact.predicate(2) == 0 && exact.degree(false, 2, 1) == 0,
            "delete/reinsert cancels");
    // More distinct keys than available slots; any collision must remain
    // unknown for every subsequent mutation, never appear as a partial zero.
    OverlayEstimates many;
    for (unsigned p = 1; p <= 130; ++p) many.change(p, p, p, true);
    std::vector<unsigned> poisoned;
    for (unsigned p = 1; p <= 130; ++p) {
        auto v = many.predicate(p);
        require(!v || *v == 1, "exact or unknown predicate");
        if (!v) poisoned.push_back(p);
        auto s = many.degree(false, p, p), o = many.degree(true, p, p);
        require(!s || *s == 1, "exact or unknown subject");
        require(!o || *o == 1, "exact or unknown object");
    }
    require(!poisoned.empty(), "collision fixture crosses capacity");
    for (auto p : poisoned) {
        many.change(p, p, p, false);
        many.change(p, p, p, true);
        require(!many.predicate(p), "collision stays poisoned");
    }
    std::cout << "Overlay delta estimates: exact signed changes, cancellation, absent keys and permanent collision fallback passed\n";
}
