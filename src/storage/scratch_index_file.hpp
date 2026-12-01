#pragma once

#include <algorithm>
#include <array>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <system_error>
#include <unistd.h>

namespace triplebit::detail {

// These anonymous files are private to the process. Only WAL batches use the persistent wire format.
class ScratchIndexFile {
public:
    ScratchIndexFile() {
        if (!file_) throw std::system_error(errno, std::generic_category(), "create WAL index scratch file");
    }

    void resize(std::uint64_t size) {
        if (::ftruncate(::fileno(file_.get()), static_cast<off_t>(size)) != 0)
            throw std::system_error(errno, std::generic_category(), "size WAL index index");
    }

    void write(std::uint64_t offset, const void* source, std::size_t size) {
        const auto* data = static_cast<const char*>(source);
        while (size) {
            const auto n = ::pwrite(::fileno(file_.get()), data, size, static_cast<off_t>(offset));
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::system_error(n < 0 ? errno : EIO, std::generic_category(), "write WAL index");
            offset += n;
            data += n;
            size -= static_cast<std::size_t>(n);
        }
    }

    void read(std::uint64_t offset, void* destination, std::size_t size) const {
        auto* data = static_cast<char*>(destination);
        while (size) {
            const auto n = ::pread(::fileno(file_.get()), data, size, static_cast<off_t>(offset));
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::system_error(n < 0 ? errno : EIO, std::generic_category(), "read WAL index");
            offset += n;
            data += n;
            size -= static_cast<std::size_t>(n);
        }
    }

    void copy_from(const ScratchIndexFile& source, std::uint64_t size) {
        std::array<char, 4096> buffer;
        for (std::uint64_t offset = 0; offset < size;) {
            const auto n = std::min<std::uint64_t>(buffer.size(), size - offset);
            source.read(offset, buffer.data(), n);
            write(offset, buffer.data(), n);
            offset += n;
        }
    }

private:
    std::unique_ptr<std::FILE, decltype(&std::fclose)> file_{std::tmpfile(), &std::fclose};
};

}  // namespace triplebit::detail
