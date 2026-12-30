// Fixed tiny D/C cooperative close protocol; compiler only, no data or execution.
// No database, network, filesystem path open, worker or benchmark.
#include <array>
#include <cerrno>
#include <cstddef>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

namespace {
constexpr int input_fd=198;
constexpr char payload[]="TripleBit bounded corpus witness v1\n";
constexpr char ready[]="TB_CORPUS_DC_READY_V1\n";
constexpr char digest_complete[]="TB_CORPUS_DC_DIGEST_COMPLETE_V1\n";
constexpr char closed[]="TB_CORPUS_DC_CLOSED_V1\n";
constexpr char done[]="TB_CORPUS_DC_BENIGN_PASS_V1\n";
ssize_t rd(int fd,void* p,std::size_t n) noexcept {
    ssize_t got; do {got=::read(fd,p,n);} while(got<0 && errno==EINTR);
    return got;
}
template <std::size_t N> bool frame(const char (&s)[N]) noexcept {
    ssize_t n; do {n=::write(STDOUT_FILENO,s,N-1);} while(n<0 && errno==EINTR);
    return n==static_cast<ssize_t>(N-1);
}
bool fixed_input() noexcept {
    struct stat st{};
    const int flags=::fcntl(input_fd,F_GETFL);
    const int fdflags=::fcntl(input_fd,F_GETFD);
    const int seals=::fcntl(input_fd,F_GET_SEALS);
    const int required=F_SEAL_SEAL|F_SEAL_SHRINK|F_SEAL_GROW|F_SEAL_WRITE|0x20; // Linux F_SEAL_EXEC
    return ::fstat(input_fd,&st)==0 && S_ISREG(st.st_mode) &&
        st.st_size==static_cast<off_t>(sizeof(payload)-1) &&
        (st.st_mode&07777)==0400 && (flags==O_RDONLY || flags==(O_RDONLY|0x8000)) &&
        fdflags==0 && seals==required &&
        ::lseek(input_fd,0,SEEK_CUR)==0;
}
bool exact_read() noexcept {
    std::array<char,sizeof(payload)-1> got{};
    for(std::size_t offset=0;offset<got.size();) {
        const auto n=rd(input_fd,got.data()+offset,got.size()-offset);
        if(n<=0 || static_cast<std::size_t>(n)>got.size()-offset)return false;
        offset+=static_cast<std::size_t>(n);
    }
    char extra=0;
    if(rd(input_fd,&extra,1)!=0 ||
       std::memcmp(got.data(),payload,got.size())!=0)return false;
    return ::lseek(input_fd,0,SEEK_CUR)==static_cast<off_t>(sizeof(payload)-1);
}
bool exact_close() noexcept {
    // Do not retry close, even on EINTR. Fail closed on anything except success.
    if(::close(input_fd)!=0)return false;
    errno=0;
    if(::fcntl(input_fd,F_GETFD)!=-1 || errno!=EBADF)return false;
    return true;
}
}
int main() {
    unsigned char grant=0,extra=0;
    if(rd(STDIN_FILENO,&grant,0)!=0 || !fixed_input() || !frame(ready))return 2;
    // Controller retains the only pipe writer. R grants only the synthetic read.
    if(rd(STDIN_FILENO,&grant,1)!=1 || grant!='R')return 2;
    if(!exact_read() || !frame(digest_complete))return 2;
    // Keep FD198 open at offset==36 while parent verifies the held D checkpoint.
    if(rd(STDIN_FILENO,&grant,1)!=1 || grant!='C')return 2;
    if(!exact_close() || !frame(closed))return 2;
    // Controller independently proves descriptor absence and all other original
    // positive live checks before sending G and closing the sole pipe writer.
    if(rd(STDIN_FILENO,&grant,1)!=1 || grant!='G' ||
       rd(STDIN_FILENO,&extra,1)!=0)return 2;
    timespec rem{3,0};
    while(::nanosleep(&rem,&rem)!=0){if(errno!=EINTR)return 2;}
    return frame(done)?0:2;
}
