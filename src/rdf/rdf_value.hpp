#pragma once

#include <cstdint>
#include <memory>
#include <memory_resource>
#include <optional>
#include <string>
#include <string_view>

namespace triplebit::detail {

using Text = std::pmr::string;
using Value = std::optional<Text>;
inline constexpr std::string_view xsd = "http://www.w3.org/2001/XMLSchema#";

enum class RdfKind { Invalid, Blank, Iri, String, Language, Boolean, Integer, Decimal, Float, Double, Date, DateTime, Other };

struct RdfValue {
    RdfValue(RdfKind kind = RdfKind::Invalid, std::string_view lexical = {},
             std::string_view datatype = {}, std::string_view language = {},
             long double number = 0, bool boolean = false)
        : kind(kind), lexical(lexical), datatype(datatype), language(language),
          number(number), boolean(boolean) {}
    RdfKind kind = RdfKind::Invalid;
    std::string_view lexical, datatype, language;
    long double number = 0;
    bool boolean = false;
    bool zoned = false;
    std::string_view time_fraction;
};

RdfValue rdf_value(std::string_view term);
bool is_numeric(RdfKind kind);
bool next_scalar(std::string_view& input, unsigned& cp);
Value unicode_case(std::string_view input, bool upper, std::pmr::memory_resource* memory);
Text unescape(std::string_view value, std::pmr::memory_resource* memory);
Text literal(std::string_view value, std::string_view type, std::pmr::memory_resource* memory);
Value regex_function(std::string_view subject, std::string_view pattern, std::string_view flags,
                     std::optional<std::string_view> replacement, std::pmr::memory_resource* memory);
// Scoped validation reuses one compiled pattern and charges all matching
// work to one caller-owned budget. Unlike a SPARQL filter, errors are not
// expression-false and must abort an opt-in guarded commit.
class BoundedRegex {
public:
    BoundedRegex(std::string_view pattern, std::string_view flags);
    ~BoundedRegex();
    BoundedRegex(const BoundedRegex&) = delete;
    BoundedRegex& operator=(const BoundedRegex&) = delete;
    bool matches(std::string_view subject, std::size_t& remaining);
private:
    struct Implementation;
    std::unique_ptr<Implementation> implementation_;
};

Value date_part(std::string_view part, const RdfValue& value, std::pmr::memory_resource* memory);
Value digest(std::string_view algorithm, std::string_view input, std::pmr::memory_resource* memory);
Value constructor_cast(std::string_view target, std::string_view term, std::pmr::memory_resource* memory);
Text format_number(long double value, RdfKind kind, std::pmr::memory_resource* memory);
Text add_decimals(std::string_view left, std::string_view right, std::pmr::memory_resource* memory);
Text divide_decimal(std::string_view value, std::uint64_t divisor, std::pmr::memory_resource* memory);
enum class NumericOp { Add, Subtract, Multiply, Divide };
Value numeric_binary(NumericOp op, const RdfValue& left, const RdfValue& right, std::pmr::memory_resource* memory);
enum class Rounding { Ceil, Floor, Nearest };
Value numeric_round(const RdfValue& value, Rounding mode, std::pmr::memory_resource* memory);
Value numeric_unary(const RdfValue& value, bool negative, std::pmr::memory_resource* memory);
bool same_term(std::string_view left, std::string_view right, std::pmr::memory_resource* memory);
// A missing result means the existing lexical token is already canonical.
std::optional<std::string> canonical_term(std::string_view term);
std::optional<bool> ebv(std::string_view term);
std::optional<int> compare_values(std::string_view left, std::string_view right, bool equality,
                                  std::pmr::memory_resource* memory);
int order_terms(std::string_view left, std::string_view right, std::pmr::memory_resource* memory);

}  // namespace triplebit::detail
