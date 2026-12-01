#include "rdf_value.hpp"

#include <algorithm>
#include <array>
#include <limits>

#ifdef __APPLE__
#include <CommonCrypto/CommonDigest.h>
#else
#include <openssl/evp.h>
#endif

namespace triplebit::detail {
namespace {

#ifdef __APPLE__
template<class Context>
bool apple_digest(std::string_view input, unsigned char* output, int (*init)(Context*),
                  int (*update)(Context*, const void*, CC_LONG), int (*finish)(unsigned char*, Context*)) {
    Context context;
    if (!init(&context)) return false;
    while (!input.empty()) {
        const auto size = std::min<std::size_t>(input.size(), std::numeric_limits<CC_LONG>::max());
        if (!update(&context, input.data(), static_cast<CC_LONG>(size))) return false;
        input.remove_prefix(size);
    }
    return finish(output, &context);
}
#endif

}  // namespace

Value digest(std::string_view algorithm, std::string_view input, std::pmr::memory_resource* memory) {
    std::array<unsigned char, 64> bytes{};
    unsigned length = 0;
#ifdef __APPLE__
    bool ok = false;
    if (algorithm == "MD5") {
        ok = apple_digest(input, bytes.data(), CC_MD5_Init, CC_MD5_Update, CC_MD5_Final);
        length = CC_MD5_DIGEST_LENGTH;
    } else if (algorithm == "SHA1") {
        ok = apple_digest(input, bytes.data(), CC_SHA1_Init, CC_SHA1_Update, CC_SHA1_Final);
        length = CC_SHA1_DIGEST_LENGTH;
    } else if (algorithm == "SHA256") {
        ok = apple_digest(input, bytes.data(), CC_SHA256_Init, CC_SHA256_Update, CC_SHA256_Final);
        length = CC_SHA256_DIGEST_LENGTH;
    } else if (algorithm == "SHA384") {
        ok = apple_digest(input, bytes.data(), CC_SHA384_Init, CC_SHA384_Update, CC_SHA384_Final);
        length = CC_SHA384_DIGEST_LENGTH;
    } else if (algorithm == "SHA512") {
        ok = apple_digest(input, bytes.data(), CC_SHA512_Init, CC_SHA512_Update, CC_SHA512_Final);
        length = CC_SHA512_DIGEST_LENGTH;
    }
    if (!ok) return {};
#else
    const EVP_MD* md = nullptr;
    if (algorithm == "MD5") md = EVP_md5();
    else if (algorithm == "SHA1") md = EVP_sha1();
    else if (algorithm == "SHA256") md = EVP_sha256();
    else if (algorithm == "SHA384") md = EVP_sha384();
    else if (algorithm == "SHA512") md = EVP_sha512();
    if (!md || EVP_Digest(input.data(), input.size(), bytes.data(), &length, md, nullptr) != 1) return {};
#endif
    constexpr char hex[] = "0123456789abcdef";
    Text result(memory);
    result.reserve(2 + length * 2);
    result += '"';
    for (unsigned i = 0; i < length; ++i) {
        result += hex[bytes[i] >> 4];
        result += hex[bytes[i] & 15];
    }
    result += '"';
    return result;
}

}  // namespace triplebit::detail
