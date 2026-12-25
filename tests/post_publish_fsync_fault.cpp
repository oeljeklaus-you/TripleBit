// Test-only Linux interposer. Fail exactly one fsync on the selected directory
// after the selected path becomes a different inode (or first appears).
// No writes, mounts, or faults outside the disposable test process.
#include <atomic>
#include <cerrno>
#include <cstdlib>
#include <dlfcn.h>
#include <sys/stat.h>
#include <unistd.h>

extern "C" int fsync(int fd) {
    using Fsync = int (*)(int);
    static const auto real = reinterpret_cast<Fsync>(::dlsym(RTLD_NEXT, "fsync"));
    static std::atomic<bool> fired{false};
    if (!real) { errno = EIO; return -1; }
    const auto* directory = std::getenv("TRIPLEBIT_TEST_FSYNC_DIRECTORY");
    const auto* marker = std::getenv("TRIPLEBIT_TEST_FSYNC_MARKER");
    const auto* previous = std::getenv("TRIPLEBIT_TEST_FSYNC_OLD_INODE");
    if (directory && marker && previous && !fired.load()) {
        struct stat actual{}, selected{}, current{};
        if (::fstat(fd, &actual) == 0 && S_ISDIR(actual.st_mode) &&
            ::stat(directory, &selected) == 0 && actual.st_dev == selected.st_dev &&
            actual.st_ino == selected.st_ino && ::lstat(marker, &current) == 0 &&
            static_cast<unsigned long long>(current.st_ino) != std::strtoull(previous, nullptr, 10) &&
            !fired.exchange(true)) {
            static constexpr char diagnostic[] = "injected EIO at post-publication directory fsync\n";
            (void)::write(STDERR_FILENO, diagnostic, sizeof(diagnostic) - 1);
            errno = EIO;
            return -1;
        }
    }
    return real(fd);
}
