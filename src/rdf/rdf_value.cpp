#include "rdf_value.hpp"
#include "unicode_case_data.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <limits>
#include <locale>
#include <sstream>
#include <stdexcept>

namespace triplebit::detail {
namespace {

constexpr std::string_view lang_type = "http://www.w3.org/1999/02/22-rdf-syntax-ns#langString";

bool digit(char c) { return c >= '0' && c <= '9'; }

bool case_equal(std::string_view left, std::string_view right) {
    const auto fold = [](char c) { return c >= 'A' && c <= 'Z' ? c - 'A' + 'a' : c; };
    return left.size() == right.size() &&
           std::equal(left.begin(), left.end(), right.begin(), [&](char a, char b) { return fold(a) == fold(b); });
}

struct Decimal {
    std::string_view whole, fraction;
    bool negative;
};

Decimal decimal(std::string_view text) {
    bool negative = text.starts_with('-');
    if (negative || text.starts_with('+')) text.remove_prefix(1);
    const auto dot = text.find('.');
    auto whole = text.substr(0, dot);
    auto fraction = dot == std::string_view::npos ? std::string_view{} : text.substr(dot + 1);
    while (whole.starts_with('0')) whole.remove_prefix(1);
    while (fraction.ends_with('0')) fraction.remove_suffix(1);
    return {whole, fraction, negative && (!whole.empty() || !fraction.empty())};
}

int compare_decimal(std::string_view left, std::string_view right) {
    const auto a = decimal(left);
    const auto b = decimal(right);
    if (a.negative != b.negative) return a.negative ? -1 : 1;
    int order = a.whole.size() < b.whole.size() ? -1 : a.whole.size() > b.whole.size() ? 1 : 0;
    if (!order) order = a.whole.compare(b.whole);
    if (!order) order = a.fraction.compare(b.fraction); // Trailing zeros have been removed.
    // string_view::compare only guarantees the sign. The value comparator
    // reserves 2 for an unordered floating-point comparison.
    order = (order > 0) - (order < 0);
    return a.negative ? -order : order;
}

Text decimal_digits(Decimal d, std::size_t scale, std::pmr::memory_resource* memory) {
    Text digits(d.whole, memory);
    digits += d.fraction;
    digits.append(scale - d.fraction.size(), '0');
    const auto first = digits.find_first_not_of('0');
    if (first == Text::npos) return Text("0", memory);
    digits.erase(0, first);
    return digits;
}

Text decimal_result(Text digits, std::size_t scale, bool negative) {
    const auto first = digits.find_first_not_of('0');
    if (first == Text::npos) return Text("0", digits.get_allocator());
    digits.erase(0, first);
    if (scale != 0) {
        if (digits.size() <= scale) digits.insert(0, scale + 1 - digits.size(), '0');
        digits.insert(digits.size() - scale, 1, '.');
        while (digits.ends_with('0')) digits.pop_back();
        if (digits.ends_with('.')) digits.pop_back();
    }
    if (negative) digits.insert(0, 1, '-');
    return digits;
}

Text exact_literal(Text value, RdfKind kind, std::pmr::memory_resource* memory) {
    if (kind == RdfKind::Decimal && value.find('.') == Text::npos) value += ".0";
    return literal(value, kind == RdfKind::Integer ? "integer" : "decimal", memory);
}

bool magnitude_less(std::string_view a, std::string_view b) {
    return a.size() != b.size() ? a.size() < b.size() : a < b;
}

void subtract_magnitude(Text& a, std::string_view b) {
    int borrow = 0;
    for (std::size_t i = 0; i < a.size(); ++i) {
        auto& c = a[a.size() - i - 1];
        const auto other = i < b.size() ? b[b.size() - i - 1] - '0' : 0;
        const auto digit = c - '0' - other - borrow;
        borrow = digit < 0;
        c = static_cast<char>('0' + digit + 10 * borrow);
    }
    const auto first = a.find_first_not_of('0');
    a.erase(0, first == Text::npos ? a.size() - 1 : first);
}

Text multiply_decimal(Decimal a, Decimal b, std::pmr::memory_resource* memory) {
    const auto x = decimal_digits(a, a.fraction.size(), memory);
    const auto y = decimal_digits(b, b.fraction.size(), memory);
    if (x == "0" || y == "0") return Text("0", memory);
    Text product(x.size() + y.size(), '0', memory);
    for (std::size_t i = x.size(); i != 0; --i) {
        int carry = 0;
        for (std::size_t j = y.size(); j != 0; --j) {
            auto& slot = product[i + j - 1];
            const auto value = (x[i - 1] - '0') * (y[j - 1] - '0') + (slot - '0') + carry;
            slot = static_cast<char>('0' + value % 10);
            carry = value / 10;
        }
        product[i - 1] = static_cast<char>('0' + carry);
    }
    return decimal_result(std::move(product), a.fraction.size() + b.fraction.size(), a.negative != b.negative);
}

Value quotient_decimal(Decimal a, Decimal b, std::pmr::memory_resource* memory) {
    const auto scale = std::max(a.fraction.size(), b.fraction.size());
    const auto numerator = decimal_digits(a, scale, memory);
    const auto divisor = decimal_digits(b, scale, memory);
    if (divisor == "0") return {};
    Text quotient(memory), remainder("0", memory);
    const auto append_digit = [&](char input) {
        if (remainder == "0") remainder.front() = input;
        else remainder += input;
        int digit = 0;
        while (!magnitude_less(remainder, divisor)) {
            subtract_magnitude(remainder, divisor);
            ++digit;
        }
        quotient += static_cast<char>('0' + digit);
    };
    for (const auto c : numerator) append_digit(c);
    // Keep the leading fractional zeros and up to 64 further places.
    std::size_t fraction = 0;
    unsigned places = 64;
    bool significant = quotient.find_first_not_of('0') != Text::npos;
    while (remainder != "0" && places != 0) {
        append_digit('0');
        ++fraction;
        significant = significant || quotient.back() != '0';
        if (significant) --places;
    }
    return exact_literal(decimal_result(std::move(quotient), fraction, a.negative != b.negative),
                         RdfKind::Decimal, memory);
}

bool numeric_lexical(std::string_view text, RdfKind kind) {
    if (text.starts_with('+') || text.starts_with('-')) text.remove_prefix(1);
    std::size_t i = 0;
    const auto digits = [&] {
        const auto start = i;
        while (i < text.size() && digit(text[i])) ++i;
        return i != start;
    };
    const bool whole = digits();
    bool fraction = false;
    if (kind != RdfKind::Integer && i < text.size() && text[i] == '.') {
        ++i;
        fraction = digits();
    }
    if (!whole && !fraction) return false;
    if (kind >= RdfKind::Float && i < text.size() && (text[i] == 'e' || text[i] == 'E')) {
        ++i;
        if (i < text.size() && (text[i] == '+' || text[i] == '-')) ++i;
        if (!digits()) return false;
    }
    return i == text.size();
}

bool integer_range(std::string_view type, std::string_view value) {
    struct Range { std::string_view name, min, max; };
    constexpr Range ranges[] {
        {"integer", "", ""}, {"nonPositiveInteger", "", "0"}, {"negativeInteger", "", "-1"},
        {"nonNegativeInteger", "0", ""}, {"positiveInteger", "1", ""},
        {"byte", "-128", "127"}, {"short", "-32768", "32767"},
        {"int", "-2147483648", "2147483647"}, {"long", "-9223372036854775808", "9223372036854775807"},
        {"unsignedByte", "0", "255"}, {"unsignedShort", "0", "65535"},
        {"unsignedInt", "0", "4294967295"}, {"unsignedLong", "0", "18446744073709551615"}
    };
    for (const auto& r : ranges) {
        if (r.name == type) return (r.min.empty() || compare_decimal(value, r.min) >= 0) &&
                                  (r.max.empty() || compare_decimal(value, r.max) <= 0);
    }
    return false;
}

bool calendar(RdfValue& value) {
    auto text = value.lexical;
    const auto fixed = [&](std::size_t width) -> std::optional<unsigned> {
        if (text.size() < width || !std::all_of(text.begin(), text.begin() + width, digit)) return std::nullopt;
        unsigned number = 0;
        std::from_chars(text.data(), text.data() + width, number);
        text.remove_prefix(width);
        return number;
    };
    const auto punctuation = [&](char c) {
        if (!text.starts_with(c)) return false;
        text.remove_prefix(1);
        return true;
    };
    const auto year = fixed(4);
    if (!year || *year == 0 || !punctuation('-')) return false;
    const auto month = fixed(2);
    if (!month || !punctuation('-')) return false;
    const auto day = fixed(2);
    if (!day) return false;
    using namespace std::chrono;
    const year_month_day date{std::chrono::year(static_cast<int>(*year)),
                              std::chrono::month(*month), std::chrono::day(*day)};
    if (!date.ok()) return false;
    auto seconds = duration_cast<std::chrono::seconds>(sys_days(date).time_since_epoch()).count();
    if (value.kind == RdfKind::DateTime) {
        if (!punctuation('T')) return false;
        const auto hours = fixed(2);
        if (!hours || *hours > 24 || !punctuation(':')) return false;
        const auto minutes = fixed(2);
        if (!minutes || *minutes > 59 || !punctuation(':')) return false;
        const auto second = fixed(2);
        if (!second || *second > 59) return false;
        if (punctuation('.')) {
            const auto end = std::find_if_not(text.begin(), text.end(), digit);
            if (end == text.begin()) return false;
            value.time_fraction = text.substr(0, end - text.begin());
            text.remove_prefix(value.time_fraction.size());
            while (value.time_fraction.ends_with('0')) value.time_fraction.remove_suffix(1);
        }
        if (*hours == 24 && (*minutes != 0 || *second != 0 || !value.time_fraction.empty())) return false;
        seconds += *hours * 3600 + *minutes * 60 + *second;
    }
    if (punctuation('Z')) value.zoned = true;
    else if (text.starts_with('+') || text.starts_with('-')) {
        const bool negative = text.front() == '-';
        text.remove_prefix(1);
        const auto hours = fixed(2);
        if (!hours || *hours > 14 || !punctuation(':')) return false;
        const auto minutes = fixed(2);
        if (!minutes || *minutes > 59 || (*hours == 14 && *minutes != 0)) return false;
        const auto offset = static_cast<int>(*hours * 3600 + *minutes * 60);
        seconds += negative ? offset : -offset;
        value.zoned = true;
    }
    value.number = seconds;
    return text.empty();
}

void unicode(Text& out, unsigned codepoint) {
    if (codepoint < 0x80) out.push_back(static_cast<char>(codepoint));
    else if (codepoint < 0x800) {
        out.push_back(static_cast<char>(0xc0 | (codepoint >> 6)));
        out.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
    } else if (codepoint < 0x10000) {
        out.push_back(static_cast<char>(0xe0 | (codepoint >> 12)));
        out.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3f)));
        out.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
    } else {
        out.push_back(static_cast<char>(0xf0 | (codepoint >> 18)));
        out.push_back(static_cast<char>(0x80 | ((codepoint >> 12) & 0x3f)));
        out.push_back(static_cast<char>(0x80 | ((codepoint >> 6) & 0x3f)));
        out.push_back(static_cast<char>(0x80 | (codepoint & 0x3f)));
    }
}

template<class Table>
auto range_at(const Table& table, unsigned cp) {
    return std::lower_bound(std::begin(table), std::end(table), cp,
                            [](const auto& range, unsigned c) { return range.last < c; });
}

template<std::size_t N>
bool has_property(const case_data::Range (&table)[N], unsigned cp) {
    const auto found = range_at(table, cp);
    return found != std::end(table) && found->first <= cp;
}

bool followed_by_cased(std::string_view rest) {
    unsigned cp;
    while (next_scalar(rest, cp)) {
        if (!has_property(case_data::case_ignorable, cp)) return has_property(case_data::cased, cp);
    }
    return false;
}

template<std::size_t N, std::size_t M>
void append_case(Text& output, unsigned cp, const case_data::Mapping (&simple)[N],
                 const case_data::Expansion (&full)[M]) {
    const auto range = range_at(simple, cp);
    if (range != std::end(simple) && cp >= range->first && (cp - range->first) % range->stride == 0) {
        unicode(output, static_cast<unsigned>(static_cast<int>(cp) + range->delta));
        return;
    }
    const auto expansion = std::lower_bound(std::begin(full), std::end(full), cp,
                                            [](const auto& entry, unsigned c) { return entry.source < c; });
    if (expansion != std::end(full) && expansion->source == cp) {
        for (unsigned part : expansion->target) if (part) unicode(output, part);
    } else {
        unicode(output, cp);
    }
}

int rank(RdfKind kind) {
    if (kind == RdfKind::Invalid) return 0;
    if (kind == RdfKind::Blank) return 1;
    if (kind == RdfKind::Iri) return 2;
    if (is_numeric(kind)) return 3;
    if (kind == RdfKind::Boolean) return 4;
    if (kind == RdfKind::String) return 5;
    return 6;
}

}  // namespace

bool next_scalar(std::string_view& input, unsigned& cp) {
    if (input.empty()) return false;
    const auto lead = static_cast<unsigned char>(input.front());
    input.remove_prefix(1);
    if (lead < 0x80) { cp = lead; return true; }
    if (lead < 0xc2 || lead > 0xf4) return false;
    const unsigned count = lead < 0xe0 ? 1 : lead < 0xf0 ? 2 : 3;
    if (input.size() < count) return false;
    cp = lead & (0x3fU >> count);
    for (unsigned i = 0; i < count; ++i) {
        const auto byte = static_cast<unsigned char>(input[i]);
        if ((byte & 0xc0) != 0x80) return false;
        cp = (cp << 6) | (byte & 0x3f);
    }
    input.remove_prefix(count);
    return (count != 2 || cp >= 0x800) && (count != 3 || cp >= 0x10000) &&
           cp <= 0x10ffff && !(cp >= 0xd800 && cp <= 0xdfff);
}

bool is_numeric(RdfKind kind) { return kind >= RdfKind::Integer && kind <= RdfKind::Double; }

RdfValue rdf_value(std::string_view term) {
    if (term.starts_with('<') && term.ends_with('>')) return {RdfKind::Iri, term.substr(1, term.size() - 2)};
    if (term.starts_with("_:")) return {RdfKind::Blank, term.substr(2)};
    if (!term.starts_with('"')) return {};
    std::size_t end = 1;
    while (end < term.size() && term[end] != '"') end += term[end] == '\\' ? 2 : 1;
    if (end >= term.size()) return {};
    const auto lexical = term.substr(1, end - 1);
    const auto suffix = term.substr(end + 1);
    if (suffix.empty()) return {RdfKind::String, lexical};
    if (suffix.starts_with('@')) return {RdfKind::Language, lexical, lang_type, suffix.substr(1)};
    if (!suffix.starts_with("^^<") || !suffix.ends_with('>')) return {};
    const auto datatype = suffix.substr(3, suffix.size() - 4);
    if (!datatype.starts_with(xsd)) return {RdfKind::Other, lexical, datatype};
    const auto type = datatype.substr(xsd.size());
    if (type == "string") return {RdfKind::String, lexical, datatype};
    if (type == "boolean") {
        if (lexical == "true" || lexical == "1") return {RdfKind::Boolean, lexical, datatype, {}, 0, true};
        if (lexical == "false" || lexical == "0") return {RdfKind::Boolean, lexical, datatype};
        return {RdfKind::Other, lexical, datatype};
    }
    if (type == "date" || type == "dateTime" || type == "dateTimeStamp") {
        RdfValue value{type == "date" ? RdfKind::Date : RdfKind::DateTime, lexical, datatype};
        if (calendar(value) && (type != "dateTimeStamp" || value.zoned)) return value;
        return {RdfKind::Other, lexical, datatype};
    }
    RdfKind kind = RdfKind::Integer;
    if (type == "decimal") kind = RdfKind::Decimal;
    else if (type == "float") kind = RdfKind::Float;
    else if (type == "double") kind = RdfKind::Double;
    else if (!numeric_lexical(lexical, kind) || !integer_range(type, lexical)) {
        return {RdfKind::Other, lexical, datatype};
    }
    if (kind >= RdfKind::Float) {
        if (lexical == "INF") return {kind, lexical, datatype, {}, std::numeric_limits<long double>::infinity()};
        if (lexical == "-INF") return {kind, lexical, datatype, {}, -std::numeric_limits<long double>::infinity()};
        if (lexical == "NaN") return {kind, lexical, datatype, {}, std::numeric_limits<long double>::quiet_NaN()};
    }
    if (!numeric_lexical(lexical, kind)) return {RdfKind::Other, lexical, datatype};
    // Parse in the C locale independent of the embedding application's locale.
    // Integer and decimal comparisons also retain the exact lexical digits.
    const auto d = decimal(lexical);
    long double number = 0;
    if (kind >= RdfKind::Float) {
        auto digits = lexical;
        if (digits.starts_with('+')) digits.remove_prefix(1);
        double floating = 0;
        const auto result = std::from_chars(digits.data(), digits.data() + digits.size(), floating);
        if (result.ec != std::errc{} || result.ptr != digits.data() + digits.size()) {
            return {RdfKind::Other, lexical, datatype};
        }
        number = kind == RdfKind::Float ? static_cast<float>(floating) : floating;
    } else {
        for (char c : d.whole) number = number * 10 + c - '0';
        long double scale = 0.1L;
        for (char c : d.fraction) { number += (c - '0') * scale; scale /= 10; }
        if (d.negative) number = -number;
    }
    return {kind, lexical, datatype, {}, number};
}

Value unicode_case(std::string_view input, bool upper, std::pmr::memory_resource* memory) {
    Text output(memory);
    bool previous_cased = false;
    while (!input.empty()) {
        unsigned cp;
        if (!next_scalar(input, cp)) return {};
        if (upper) {
            append_case(output, cp, case_data::upper, case_data::upper_full);
        } else {
            // The final-sigma condition uses the original characters on both sides.
            if (cp == 0x03a3 && previous_cased && !followed_by_cased(input)) unicode(output, 0x03c2);
            else append_case(output, cp, case_data::lower, case_data::lower_full);
            if (!has_property(case_data::case_ignorable, cp)) previous_cased = has_property(case_data::cased, cp);
        }
    }
    return output;
}

#ifdef TRIPLEBIT_EXPERIMENTAL_RSBV
static Text unescape_with_status(std::string_view value, std::pmr::memory_resource* memory,
                                 bool has_backslash) {
    Text result(memory);
    if (!has_backslash) return Text(value, memory);
#else
Text unescape(std::string_view value, std::pmr::memory_resource* memory) {
    Text result(memory);
    if (value.find('\\') == std::string_view::npos) return Text(value, memory);
#endif
    for (std::size_t i = 0; i < value.size(); ++i) {
        char c = value[i];
        if (c != '\\' || i + 1 == value.size()) { result += c; continue; }
        c = value[++i];
        switch (c) {
            case 't': result += '\t'; break;
            case 'n': result += '\n'; break;
            case 'r': result += '\r'; break;
            case 'b': result += '\b'; break;
            case 'f': result += '\f'; break;
            case 'u':
            case 'U': {
                const std::size_t length = c == 'u' ? 4 : 8;
                unsigned codepoint = 0;
                const auto hex = value.substr(i + 1, length);
                const auto parsed = std::from_chars(hex.data(), hex.data() + hex.size(), codepoint, 16);
                if (hex.size() == length && parsed.ec == std::errc{} && parsed.ptr == hex.data() + hex.size() &&
                    codepoint <= 0x10ffff && !(codepoint >= 0xd800 && codepoint <= 0xdfff)) {
                    unicode(result, codepoint);
                    i += length;
                } else {
                    result += '\\';
                    result += c;
                }
                break;
            }
            default: result += c;
        }
    }
    return result;
}

#ifdef TRIPLEBIT_EXPERIMENTAL_RSBV
Text unescape(std::string_view value, std::pmr::memory_resource* memory) {
    return unescape_with_status(value, memory, value.find('\\') != std::string_view::npos);
}

#endif
Text literal(std::string_view value, std::string_view type, std::pmr::memory_resource* memory) {
    Text result(1, '"', memory);
    for (const auto c : value) {
        switch (c) {
            case '\\': result += "\\\\"; break;
            case '"': result += "\\\""; break;
            case '\n': result += "\\n"; break;
            case '\r': result += "\\r"; break;
            case '\t': result += "\\t"; break;
            case '\b': result += "\\b"; break;
            case '\f': result += "\\f"; break;
            default: {
                const auto byte = static_cast<unsigned char>(c);
                if (byte < 32 || byte == 127) {
                    constexpr std::string_view digits = "0123456789ABCDEF";
                    result += "\\u00";
                    result += digits[byte >> 4];
                    result += digits[byte & 15];
                } else result += c;
            }
        }
    }
    result += '"';
    if (!type.empty()) { result += "^^<"; result += xsd; result += type; result += '>'; }
    return result;
}

Text format_number(long double value, RdfKind kind, std::pmr::memory_resource* memory) {
    const auto type = kind == RdfKind::Integer ? "integer" : kind == RdfKind::Decimal ? "decimal" :
                      kind == RdfKind::Float ? "float" : "double";
    if (std::isnan(value)) return literal("NaN", type, memory);
    if (std::isinf(value)) return literal(value < 0 ? "-INF" : "INF", type, memory);
    std::ostringstream stream;
    stream.imbue(std::locale::classic());
    if (kind <= RdfKind::Decimal) {
        stream << std::fixed << std::setprecision(kind == RdfKind::Integer ? 0 : 15);
    } else {
        stream << std::setprecision(std::numeric_limits<double>::max_digits10);
    }
    stream << value;
    auto digits = stream.str();
    if (kind == RdfKind::Decimal) {
        while (digits.ends_with('0') && !digits.ends_with(".0")) digits.pop_back();
    }
    return literal(digits, type, memory);
}

namespace {

Text decimal_spelling(std::string_view lexical, bool truncate, std::pmr::memory_resource* memory) {
    const auto d = decimal(lexical);
    Text text(memory);
    if (d.negative && (!truncate || !d.whole.empty())) text += '-';
    text += d.whole.empty() ? std::string_view{"0"} : d.whole;
    if (!truncate && !d.fraction.empty()) {
        text += '.';
        text += d.fraction;
    }
    return text;
}

template<class Float>
Text floating_spelling(Float number, bool for_string, std::pmr::memory_resource* memory) {
    if (std::isnan(number)) return Text("NaN", memory);
    if (std::isinf(number)) return Text(number < 0 ? "-INF" : "INF", memory);
    if (number == 0) return Text(std::signbit(number) ? "-0" : "0", memory);
    const auto magnitude = std::abs(number);
    const bool scientific = for_string && (magnitude < static_cast<Float>(1e-6) || magnitude >= static_cast<Float>(1e6));
    // Covers a double's entire fixed-point exponent range plus significant digits.
    std::array<char, 768> digits;
    const auto result = std::to_chars(digits.data(), digits.data() + digits.size(), number,
                                     scientific ? std::chars_format::scientific : std::chars_format::fixed);
    if (result.ec != std::errc{}) throw std::length_error("floating-point spelling exceeds buffer");
    const std::string_view lexical(digits.data(), result.ptr - digits.data());
    if (!scientific) return Text(lexical, memory);
    const auto marker = lexical.find('e');
    Text out(lexical.substr(0, marker), memory);
    if (out.find('.') == Text::npos) out += ".0";
    out += 'E';
    auto exponent = lexical.substr(marker + 1);
    if (exponent.starts_with('-')) out += '-';
    if (exponent.starts_with('-') || exponent.starts_with('+')) exponent.remove_prefix(1);
    while (exponent.size() > 1 && exponent.starts_with('0')) exponent.remove_prefix(1);
    out += exponent;
    return out;
}

}  // namespace

Value constructor_cast(std::string_view type, std::string_view term, std::pmr::memory_resource* memory) {
    const bool numeric = type == "integer" || type == "decimal" || type == "float" || type == "double";
    if (!numeric && type != "boolean" && type != "string" && type != "dateTime") return {};
    auto value = rdf_value(term);
    Text parsed(memory);
    if (value.kind == RdfKind::String && type != "string") {
        const auto decoded = unescape(value.lexical, memory);
        const auto first = decoded.find_first_not_of(" \t\r\n");
        if (first == Text::npos) return {};
        const auto length = decoded.find_last_not_of(" \t\r\n") - first + 1;
        parsed = literal(std::string_view(decoded).substr(first, length), type, memory);
        value = rdf_value(parsed);
    }
    if (type == "dateTime")
        return value.kind == RdfKind::DateTime ? Value{literal(value.lexical, type, memory)} : std::nullopt;
    if (type == "string") {
        switch (value.kind) {
        case RdfKind::Iri:
        case RdfKind::String:
        case RdfKind::DateTime:
            return literal(unescape(value.lexical, memory), {}, memory);
        case RdfKind::Boolean: return literal(value.boolean ? "true" : "false", {}, memory);
        case RdfKind::Decimal:
        case RdfKind::Integer: return literal(decimal_spelling(value.lexical, false, memory), {}, memory);
        case RdfKind::Float: return literal(floating_spelling(static_cast<float>(value.number), true, memory), {}, memory);
        case RdfKind::Double: return literal(floating_spelling(static_cast<double>(value.number), true, memory), {}, memory);
        default: return {};
        }
    }
    if (!is_numeric(value.kind) && value.kind != RdfKind::Boolean) return {};
    const auto number = value.kind == RdfKind::Boolean ? static_cast<long double>(value.boolean) : value.number;
    if (type == "boolean") {
        const bool exact = value.kind == RdfKind::Integer || value.kind == RdfKind::Decimal;
        const auto truth = exact ? compare_decimal(value.lexical, "0") != 0 : number != 0 && !std::isnan(number);
        return literal(truth ? "true" : "false", type, memory);
    }
    if (type == "float") return format_number(static_cast<float>(number), RdfKind::Float, memory);
    if (type == "double") return format_number(static_cast<double>(number), RdfKind::Double, memory);
    const bool truncate = type == "integer";
    Text digits(memory);
    if (value.kind == RdfKind::Integer || value.kind == RdfKind::Decimal) {
        digits = decimal_spelling(value.lexical, truncate, memory);
    } else {
        if (!std::isfinite(number)) return {};
        const auto finite = truncate ? std::trunc(number) : number;
        digits = value.kind == RdfKind::Float ? floating_spelling(static_cast<float>(finite), false, memory)
                                               : floating_spelling(static_cast<double>(finite), false, memory);
        if (digits == "-0") digits = "0";
    }
    return exact_literal(std::move(digits), truncate ? RdfKind::Integer : RdfKind::Decimal, memory);
}

Value date_part(std::string_view part, const RdfValue& value, std::pmr::memory_resource* memory) {
    if (value.kind != RdfKind::DateTime) return {};
    const auto pos = value.lexical.find_first_of("Z+-", 19);
    const auto zone = pos == std::string_view::npos ? std::string_view{} : value.lexical.substr(pos);
    if (part == "TZ") return literal(zone, {}, memory);
    int offset = 0;
    if (zone.size() == 6) {
        const auto field = [&](unsigned i) { return 10 * (zone[i] - '0') + zone[i + 1] - '0'; };
        offset = (field(1) * 60 + field(4)) * (zone.front() == '-' ? -1 : 1);
    }
    if (part == "TIMEZONE") {
        if (zone.empty()) return {};
        if (!offset) return literal("PT0S", "dayTimeDuration", memory);
        Text duration(offset < 0 ? "-PT" : "PT", memory);
        if (const auto h = std::abs(offset) / 60) { duration += std::to_string(h); duration += 'H'; }
        if (const auto m = std::abs(offset) % 60) { duration += std::to_string(m); duration += 'M'; }
        return literal(duration, "dayTimeDuration", memory);
    }
    using namespace std::chrono;
    const sys_seconds local{seconds{static_cast<std::int64_t>(value.number)} + minutes{offset}};
    const auto day = floor<days>(local);
    const year_month_day date{day};
    const hh_mm_ss time{local - day};
    if (part == "SECONDS") {
        Text text(std::to_string(time.seconds().count()), memory);
        text += '.';
        text += value.time_fraction.empty() ? std::string_view{"0"} : value.time_fraction;
        return literal(text, "decimal", memory);
    }
    int component;
    if (part == "YEAR") component = static_cast<int>(date.year());
    else if (part == "MONTH") component = static_cast<unsigned>(date.month());
    else if (part == "DAY") component = static_cast<unsigned>(date.day());
    else if (part == "HOURS") component = static_cast<int>(time.hours().count());
    else if (part == "MINUTES") component = static_cast<int>(time.minutes().count());
    else return {};
    return literal(std::to_string(component), "integer", memory);
}

Text add_decimals(std::string_view left, std::string_view right, std::pmr::memory_resource* memory) {
    auto a = decimal(left), b = decimal(right);
    const auto scale = std::max(a.fraction.size(), b.fraction.size());
    auto x = decimal_digits(a, scale, memory), y = decimal_digits(b, scale, memory);
    if (magnitude_less(x, y)) {
        std::swap(x, y);
        std::swap(a, b);
    }
    const bool add = a.negative == b.negative;
    int carry = 0;
    for (std::size_t i = 0; i < x.size(); ++i) {
        auto& digit = x[x.size() - 1 - i];
        const int other = i < y.size() ? y[y.size() - 1 - i] - '0' : 0;
        int value = digit - '0' + (add ? other : -other) + carry;
        carry = value < 0 ? -1 : value >= 10 ? 1 : 0;
        digit = static_cast<char>('0' + value - 10 * carry);
    }
    if (carry > 0) x.insert(0, 1, '1');
    return decimal_result(std::move(x), scale, a.negative);
}

Value numeric_round(const RdfValue& value, Rounding mode, std::pmr::memory_resource* memory) {
    if (!is_numeric(value.kind)) return {};
    if (value.kind == RdfKind::Integer || value.kind == RdfKind::Decimal) {
        const auto d = decimal(value.lexical);
        auto whole = decimal_spelling(value.lexical, true, memory);
        if (!d.fraction.empty()) {
            const bool away = mode == Rounding::Floor ? d.negative : mode == Rounding::Ceil ? !d.negative :
                (d.negative ? d.fraction > "5" : d.fraction >= "5");
            if (away) whole = add_decimals(whole, d.negative ? "-1" : "1", memory);
        }
        return exact_literal(std::move(whole), value.kind, memory);
    }
    auto n = value.number;
    if (mode == Rounding::Ceil) n = std::ceil(n);
    else if (mode == Rounding::Floor) n = std::floor(n);
    else if (std::isfinite(n) && n != 0) {
        const auto low = std::floor(n);
        const auto rounded = n - low < 0.5L ? low : low + 1;
        n = rounded == 0 ? std::copysign(0.0L, n) : rounded;
    }
    return format_number(n, value.kind, memory);
}

Value numeric_unary(const RdfValue& value, bool negative, std::pmr::memory_resource* memory) {
    if (!is_numeric(value.kind)) return {};
    if (value.kind >= RdfKind::Float) {
        return format_number(negative ? -value.number : value.number, value.kind, memory);
    }
    const auto d = decimal(value.lexical);
    const auto scale = d.fraction.size();
    return exact_literal(decimal_result(decimal_digits(d, scale, memory), scale, d.negative != negative),
                         value.kind, memory);
}

Value numeric_binary(NumericOp op, const RdfValue& a, const RdfValue& b, std::pmr::memory_resource* memory) {
    if (!is_numeric(a.kind) || !is_numeric(b.kind)) return {};
    const auto kind = std::max(a.kind, b.kind);
    if (kind >= RdfKind::Float) {
        const auto evaluate = [op](auto x, auto y) {
            switch (op) {
                case NumericOp::Add: return x + y;
                case NumericOp::Subtract: return x - y;
                case NumericOp::Multiply: return x * y;
                case NumericOp::Divide: return x / y;
            }
            throw std::logic_error("unknown numeric operator");
        };
        const auto result = kind == RdfKind::Float
            ? static_cast<double>(evaluate(static_cast<float>(a.number), static_cast<float>(b.number)))
            : evaluate(static_cast<double>(a.number), static_cast<double>(b.number));
        return format_number(result, kind, memory);
    }
    if (op == NumericOp::Multiply) {
        return exact_literal(multiply_decimal(decimal(a.lexical), decimal(b.lexical), memory), kind, memory);
    }
    if (op == NumericOp::Divide) return quotient_decimal(decimal(a.lexical), decimal(b.lexical), memory);
    if (op == NumericOp::Subtract) {
        auto rhs = b.lexical;
        const bool positive = !rhs.starts_with('-');
        if (rhs.starts_with('+') || !positive) rhs.remove_prefix(1);
        Text negated(positive ? "-" : "", memory);
        negated += rhs;
        return exact_literal(add_decimals(a.lexical, negated, memory), kind, memory);
    }
    return exact_literal(add_decimals(a.lexical, b.lexical, memory), kind, memory);
}

Text divide_decimal(std::string_view lexical, std::uint64_t divisor, std::pmr::memory_resource* memory) {
    const auto value = decimal(lexical);
    Text quotient(memory);
    std::uint64_t remainder = 0;
    const auto next_digit = [&](unsigned digit) {
        if (divisor <= std::numeric_limits<std::uint64_t>::max() / 10) {
            const auto current = remainder * 10 + digit;
            remainder = current % divisor;
            return static_cast<char>('0' + current / divisor);
        }
        // Add the remainder modulo divisor to avoid an overflowing product.
        const auto previous = remainder;
        remainder = digit;
        unsigned quotient_digit = 0;
        for (int i = 0; i < 10; ++i) {
            if (remainder >= divisor - previous) {
                remainder -= divisor - previous;
                ++quotient_digit;
            } else {
                remainder += previous;
            }
        }
        return static_cast<char>('0' + quotient_digit);
    };
    for (const auto c : value.whole) {
        const auto digit = next_digit(c - '0');
        if (!quotient.empty() || digit != '0') quotient += digit;
    }
    if (quotient.empty()) quotient += '0';
    quotient += '.';
    for (const auto c : value.fraction) quotient += next_digit(c - '0');
    for (int i = 0; remainder != 0 && i < 64; ++i) quotient += next_digit(0);
    if (quotient.ends_with('.')) quotient += '0';
    while (quotient.ends_with('0') && !quotient.ends_with(".0")) quotient.pop_back();
    if (value.negative) quotient.insert(0, 1, '-');
    return quotient;
}

bool same_term(std::string_view left, std::string_view right, std::pmr::memory_resource* memory) {
    if (left == right) return true;
    const auto a = rdf_value(left), b = rdf_value(right);
    if (a.kind == RdfKind::String && b.kind == RdfKind::String) return unescape(a.lexical, memory) == unescape(b.lexical, memory);
    return a.kind == b.kind && a.datatype == b.datatype && case_equal(a.language, b.language) &&
           a.kind != RdfKind::Invalid && unescape(a.lexical, memory) == unescape(b.lexical, memory);
}

std::optional<std::string> canonical_term(std::string_view term) {
    constexpr std::string_view string_suffix = "\"^^<http://www.w3.org/2001/XMLSchema#string>";
    const bool quoted = term.starts_with('"');
    const bool iri = term.starts_with('<') && term.ends_with('>');
    if (!quoted && !iri) return std::nullopt;
    if (term.find('\\') == std::string_view::npos &&
        !term.ends_with(string_suffix) && (!quoted || (term.find('@') == std::string_view::npos &&
            std::none_of(term.begin(), term.end(), [](unsigned char c) { return c < 32 || c == 127; })))) {
        return std::nullopt;
    }
    std::size_t end = term.size() - 1;
    if (quoted) {
        end = 1;
        while (end < term.size() && term[end] != '"') end += term[end] == '\\' ? 2 : 1;
        if (end >= term.size()) return std::nullopt;
    }
    const auto decode = [](std::string_view text, bool string) {
        for (std::size_t i = 0; i < text.size(); ++i) {
            if (text[i] != '\\') continue;
            if (++i == text.size()) return Text(text);
            if (text[i] == 'u' || text[i] == 'U') {
                const auto width = text[i] == 'u' ? 4U : 8U;
                const auto hex = text.substr(i + 1, width);
                unsigned cp = 0;
                const auto parsed = std::from_chars(hex.data(), hex.data() + hex.size(), cp, 16);
                if (hex.size() != width || parsed.ec != std::errc{} || parsed.ptr != hex.data() + hex.size() ||
                    cp > 0x10ffff || (cp >= 0xd800 && cp <= 0xdfff)) return Text(text);
                i += width;
            } else if (!string || std::string_view("tbnrf\"'\\").find(text[i]) == std::string_view::npos) {
                return Text(text);
            }
        }
        return unescape(text, std::pmr::get_default_resource());
    };
    const auto iri_value = [&](std::string_view raw) {
        const auto decoded = decode(raw, false);
        std::string result;
        for (const auto ch : decoded) {
            const auto byte = static_cast<unsigned char>(ch);
            if (byte <= 32 || std::string_view("<>\"{}|^\x60\\").find(ch) != std::string_view::npos) {
                constexpr std::string_view digits = "0123456789ABCDEF";
                result += "\\u00";
                result += digits[byte >> 4];
                result += digits[byte & 15];
            } else {
                result += ch;
            }
        }
        return result;
    };
    const auto lex = term.substr(1, end - 1);
    std::string result;
    if (iri) {
        result = '<' + iri_value(lex) + '>';
    } else {
        const auto decoded = decode(lex, true);
        result = literal(decoded, {}, std::pmr::get_default_resource());
        const auto suffix = term.substr(end + 1);
        if (suffix.starts_with('@')) {
            for (const auto ch : suffix) result += ch >= 'A' && ch <= 'Z' ? char(ch + ('a' - 'A')) : ch;
        } else if (suffix.starts_with("^^<") && suffix.ends_with('>')) {
            const auto datatype = iri_value(suffix.substr(3, suffix.size() - 4));
            if (datatype != "http://www.w3.org/2001/XMLSchema#string") result += "^^<" + datatype + '>';
        } else {
            result += suffix;
        }
    }
    return result == term ? std::nullopt : std::optional<std::string>(std::move(result));
}

std::optional<bool> ebv(std::string_view term) {
    const auto value = rdf_value(term);
    if (value.kind == RdfKind::String) return !value.lexical.empty();
    if (value.kind == RdfKind::Boolean) return value.boolean;
    if (is_numeric(value.kind)) {
        if (value.kind <= RdfKind::Decimal) return compare_decimal(value.lexical, "0") != 0;
        return value.number != 0 && !std::isnan(value.number);
    }
    return std::nullopt;
}

std::optional<int> compare_values(std::string_view left, std::string_view right, bool equality,
                                  std::pmr::memory_resource* memory) {
    const auto a = rdf_value(left), b = rdf_value(right);
    if (is_numeric(a.kind) && is_numeric(b.kind)) {
        const auto promoted = std::max(a.kind, b.kind);
        if (promoted <= RdfKind::Decimal) return compare_decimal(a.lexical, b.lexical);
        const auto av = promoted == RdfKind::Float ? static_cast<float>(a.number) : static_cast<double>(a.number);
        const auto bv = promoted == RdfKind::Float ? static_cast<float>(b.number) : static_cast<double>(b.number);
        if (std::isnan(av) || std::isnan(bv)) return 2; // Unordered for all relational comparisons.
        return av < bv ? -1 : av > bv ? 1 : 0;
    }
    if (a.kind == RdfKind::String && b.kind == RdfKind::String) {
        const auto order = unescape(a.lexical, memory).compare(unescape(b.lexical, memory));
        return order < 0 ? -1 : order > 0 ? 1 : 0;
    }
    if (a.kind == RdfKind::Boolean && b.kind == RdfKind::Boolean) return int(a.boolean) - int(b.boolean);
    if (a.kind == b.kind && (a.kind == RdfKind::Date || a.kind == RdfKind::DateTime)) {
        if (a.zoned != b.zoned) return std::nullopt;
        if (a.number < b.number) return -1;
        if (a.number > b.number) return 1;
        const int order = a.time_fraction.compare(b.time_fraction);
        return order < 0 ? -1 : order > 0 ? 1 : 0;
    }
    if (!equality) return std::nullopt;
    if (same_term(left, right, memory)) return 0;
    if (a.kind == RdfKind::Other || b.kind == RdfKind::Other ||
        (is_numeric(a.kind) && b.kind == RdfKind::String) ||
        (is_numeric(b.kind) && a.kind == RdfKind::String) ||
        (a.kind == RdfKind::Boolean && b.kind == RdfKind::String) ||
        (b.kind == RdfKind::Boolean && a.kind == RdfKind::String)) return std::nullopt;
    return 1;
}

int order_terms(std::string_view left, std::string_view right, std::pmr::memory_resource* memory) {
    const auto a = rdf_value(left), b = rdf_value(right);
    const auto ra = rank(a.kind), rb = rank(b.kind);
    if (ra != rb) return ra < rb ? -1 : 1;
    if (a.kind == RdfKind::Iri && b.kind == RdfKind::Iri) return a.lexical.compare(b.lexical);
    // Compare numeric sort keys as one domain so cross-type comparisons
    // remain transitive, including NaN and adjacent large integers.
    if (is_numeric(a.kind) && is_numeric(b.kind)) {
        const bool an = std::isnan(a.number), bn = std::isnan(b.number);
        if (an || bn) return an == bn ? 0 : an ? -1 : 1;
        if (a.number < b.number) return -1;
        if (a.number > b.number) return 1;
        const bool ae = a.kind <= RdfKind::Decimal, be = b.kind <= RdfKind::Decimal;
        if (ae && be) return compare_decimal(a.lexical, b.lexical);
        return int(be) - int(ae);
    }
#ifdef TRIPLEBIT_EXPERIMENTAL_RSBV
    if (a.kind == RdfKind::String) {
        const bool a_has = a.lexical.find('\\') != std::string_view::npos;
        const bool b_has = b.lexical.find('\\') != std::string_view::npos;
        if (!a_has && !b_has) return a.lexical.compare(b.lexical);
        return unescape_with_status(a.lexical, memory, a_has).compare(
            unescape_with_status(b.lexical, memory, b_has));
    }
#else
    if (a.kind == RdfKind::String) return unescape(a.lexical, memory).compare(unescape(b.lexical, memory));
#endif
    if (a.kind == RdfKind::Boolean) return int(a.boolean) - int(b.boolean);
    if (a.kind == b.kind && (a.kind == RdfKind::Date || a.kind == RdfKind::DateTime)) {
        if (a.zoned != b.zoned) return int(a.zoned) - int(b.zoned);
        return compare_values(left, right, false, memory).value_or(0);
    }
    if (a.kind != b.kind) return a.kind < b.kind ? -1 : 1;
    return left.compare(right);
}

}  // namespace triplebit::detail
