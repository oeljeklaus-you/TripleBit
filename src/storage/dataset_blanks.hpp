#pragma once

#include <stdexcept>
#include <string>
#include <string_view>

namespace triplebit::detail {

// Both prefixes exclude "_:". Local labels occupy a graph-specific namespace.
// The storage escape is chosen outside the existing dictionary on first import.
struct DatasetBlanks {
    std::string origin;
    std::string escape;

    std::string local_storage(std::string_view label) const {
        if (!escape.empty() && label.starts_with(escape)) return "_:" + escape + "l" + std::string(label);
        return "_:" + std::string(label);
    }

    std::string storage(std::string_view global) const {
        if (global.starts_with(origin)) return local_storage(global.substr(origin.size()));
        if (escape.empty()) throw std::logic_error("missing dataset blank storage namespace");
        return "_:" + escape + "g" + std::string(global);
    }

    std::string visible(std::string_view label) const {
        if (!escape.empty() && label.starts_with(escape)) {
            label.remove_prefix(escape.size());
            if (label.starts_with('g')) return "_:" + std::string(label.substr(1));
            if (!label.starts_with('l') || !label.substr(1).starts_with(escape))
                throw std::runtime_error("invalid encoded dataset blank node");
            label.remove_prefix(1);
        }
        return "_:" + origin + std::string(label);
    }
};

}  // namespace triplebit::detail
