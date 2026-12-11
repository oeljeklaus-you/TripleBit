#include "rdf_value.hpp"

#define PCRE2_CODE_UNIT_WIDTH 8
#include <pcre2.h>

#include <cstddef>
#include <exception>
#include <limits>
#include <memory>
#include <stdexcept>

namespace triplebit::detail {
namespace {

struct RegexMemory {
    std::pmr::memory_resource* resource;
    std::exception_ptr failure;
    struct alignas(std::max_align_t) Allocation { std::size_t size; };

    static void* allocate(PCRE2_SIZE bytes, void* state) noexcept {
        auto& self = *static_cast<RegexMemory*>(state);
        try {
            if (bytes > std::numeric_limits<std::size_t>::max() - sizeof(Allocation)) throw std::bad_alloc();
            const auto size = sizeof(Allocation) + bytes;
            auto* header = static_cast<Allocation*>(self.resource->allocate(size, alignof(Allocation)));
            header->size = size;
            return header + 1;
        } catch (...) {
            self.failure = std::current_exception();
            return nullptr;
        }
    }
    static void release(void* pointer, void* state) noexcept {
        if (!pointer) return;
        auto* header = static_cast<Allocation*>(pointer) - 1;
        static_cast<RegexMemory*>(state)->resource->deallocate(header, header->size, alignof(Allocation));
    }
    void check() const { if (failure) std::rethrow_exception(failure); }
};

std::optional<std::uint32_t> regex_options(std::string_view flags) {
    std::uint32_t options = PCRE2_UTF | PCRE2_UCP | PCRE2_DOLLAR_ENDONLY;
    for (char flag : flags) {
        switch (flag) {
        case 's': options |= PCRE2_DOTALL; break;
        case 'm': options |= PCRE2_MULTILINE; break;
        case 'i': options |= PCRE2_CASELESS; break;
        case 'x': options |= PCRE2_EXTENDED; break;
        default: return {};
        }
    }
    return options;
}

PCRE2_SPTR bytes(std::string_view value) {
    return reinterpret_cast<PCRE2_SPTR>(value.empty() ? "" : value.data());
}

bool expand(Text& result, std::string_view replacement, std::string_view subject,
            const PCRE2_SIZE* groups, std::uint32_t count) {
    while (!replacement.empty()) {
        const char c = replacement.front();
        replacement.remove_prefix(1);
        if (c == '\\') {
            if (replacement.empty() || (replacement.front() != '\\' && replacement.front() != '$')) return false;
            result += replacement.front();
            replacement.remove_prefix(1);
        } else if (c == '$') {
            if (replacement.empty() || replacement.front() < '0' || replacement.front() > '9') return false;
            unsigned group = replacement.front() - '0';
            replacement.remove_prefix(1);
            while (!replacement.empty() && replacement.front() >= '0' && replacement.front() <= '9') {
                const auto candidate = std::uint64_t{group} * 10 + replacement.front() - '0';
                if (candidate >= count) break;
                group = static_cast<unsigned>(candidate);
                replacement.remove_prefix(1);
            }
            if (group < count && groups[2 * group] != PCRE2_UNSET)
                result += subject.substr(groups[2 * group], groups[2 * group + 1] - groups[2 * group]);
        } else result += c;
    }
    return true;
}

}  // namespace

struct BoundedRegex::Implementation {
    std::unique_ptr<pcre2_code, decltype(&pcre2_code_free)> code{nullptr, pcre2_code_free};
    std::unique_ptr<pcre2_match_data, decltype(&pcre2_match_data_free)> data{nullptr, pcre2_match_data_free};
    std::unique_ptr<pcre2_match_context, decltype(&pcre2_match_context_free)> context{nullptr, pcre2_match_context_free};

    static int charge(pcre2_callout_block*, void* opaque) noexcept {
        auto& remaining = *static_cast<std::size_t*>(opaque);
        if (!remaining) return PCRE2_ERROR_CALLOUT;
        --remaining;
        return 0;
    }
};

BoundedRegex::BoundedRegex(std::string_view pattern, std::string_view flags)
    : implementation_(std::make_unique<Implementation>()) {
    auto& state = *implementation_;
    const auto options = regex_options(flags);
    if (!options) throw std::invalid_argument("sh:flags supports s, m, i and x");
    int error = 0;
    PCRE2_SIZE offset = 0;
    state.code.reset(pcre2_compile(bytes(pattern), pattern.size(), *options | PCRE2_AUTO_CALLOUT,
                                  &error, &offset, nullptr));
    if (!state.code) throw std::invalid_argument("sh:pattern is invalid or exceeds the regex engine limits");
    state.data.reset(pcre2_match_data_create_from_pattern(state.code.get(), nullptr));
    state.context.reset(pcre2_match_context_create(nullptr));
    if (!state.data || !state.context) throw std::bad_alloc();
    pcre2_set_match_limit(state.context.get(), 25'000);
    pcre2_set_depth_limit(state.context.get(), 256);
    pcre2_set_heap_limit(state.context.get(), 1'024);  // KiB per match.
}

BoundedRegex::~BoundedRegex() = default;

bool BoundedRegex::matches(std::string_view subject, std::size_t& remaining) {
    if (!remaining) throw std::length_error("SHACL pattern checks exceed the supported regex budget");
    --remaining;  // Charge even matches eliminated by PCRE2's preconditions.
    auto& state = *implementation_;
    pcre2_set_callout(state.context.get(), Implementation::charge, &remaining);
    const auto status = pcre2_match(state.code.get(), bytes(subject), subject.size(), 0, 0,
                                   state.data.get(), state.context.get());
    pcre2_set_callout(state.context.get(), nullptr, nullptr);
    if (status >= 0) return true;
    if (status == PCRE2_ERROR_NOMATCH) return false;
    if (status == PCRE2_ERROR_CALLOUT || status == PCRE2_ERROR_MATCHLIMIT ||
        status == PCRE2_ERROR_DEPTHLIMIT || status == PCRE2_ERROR_HEAPLIMIT)
        throw std::length_error("SHACL pattern checks exceed the supported regex budget");
    throw std::invalid_argument("SHACL pattern could not match the RDF string representation");
}

Value regex_function(std::string_view subject, std::string_view pattern, std::string_view flags,
                     std::optional<std::string_view> replacement, std::pmr::memory_resource* memory) {
    const auto options = regex_options(flags);
    if (!options) return {};
    RegexMemory allocator{memory, {}};
    std::unique_ptr<pcre2_general_context, decltype(&pcre2_general_context_free)> general(pcre2_general_context_create(RegexMemory::allocate, RegexMemory::release, &allocator),
                            &pcre2_general_context_free);
    allocator.check();
    if (!general) throw std::bad_alloc();
    std::unique_ptr<pcre2_compile_context, decltype(&pcre2_compile_context_free)> compile(pcre2_compile_context_create(general.get()), &pcre2_compile_context_free);
    allocator.check();
    if (!compile) throw std::bad_alloc();
    int error;
    PCRE2_SIZE offset;
    std::unique_ptr<pcre2_code, decltype(&pcre2_code_free)> code(pcre2_compile(bytes(pattern), pattern.size(), *options, &error, &offset, compile.get()),
                         &pcre2_code_free);
    allocator.check();
    if (!code) return {};
    std::unique_ptr<pcre2_match_data, decltype(&pcre2_match_data_free)> data(pcre2_match_data_create_from_pattern(code.get(), general.get()), &pcre2_match_data_free);
    allocator.check();
    if (!data) throw std::bad_alloc();
    const auto match = [&](std::string_view text, std::size_t start) {
        const auto status = pcre2_match(code.get(), bytes(text), text.size(), start, 0, data.get(), nullptr);
        allocator.check();
        return status;
    };
    if (!replacement) {
        const auto status = match(subject, 0);
        if (status < 0 && status != PCRE2_ERROR_NOMATCH) return {};
        return literal(status >= 0 ? "true" : "false", "boolean", memory);
    }
    if (match({}, 0) != PCRE2_ERROR_NOMATCH) return {};
    for (std::size_t i = 0; i < replacement->size(); ++i) {
        const auto c = (*replacement)[i];
        if (c != '$' && c != '\\') continue;
        if (++i == replacement->size()) return {};
        const auto next = (*replacement)[i];
        if (c == '$' ? (next < '0' || next > '9') : (next != '\\' && next != '$')) return {};
    }
    Text output(memory);
    std::size_t start = 0;
    for (;;) {
        const auto status = match(subject, start);
        if (status == PCRE2_ERROR_NOMATCH) { output += subject.substr(start); return output; }
        if (status < 0) return {};
        const auto* groups = pcre2_get_ovector_pointer(data.get());
        if (groups[0] == groups[1]) return {};
        output += subject.substr(start, groups[0] - start);
        if (!expand(output, *replacement, subject, groups, pcre2_get_ovector_count(data.get()))) return {};
        start = groups[1];
    }
}

}  // namespace triplebit::detail
