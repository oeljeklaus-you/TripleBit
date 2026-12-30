// Compile-only fixed UniProt 2026_04 size/hash witness. No graph, input path,
// dynamic provider, heap allocation, filesystem open, thread, network or benchmark.
#include <array>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
namespace {
constexpr int input_fd=198;
constexpr std::size_t payload_bytes=14470954,chunk_bytes=65536,expected_lf=98643;
constexpr char ready[]="TB_CORPUS_REAL_DC_READY_V1\n";
constexpr char digest_complete[]="TB_CORPUS_REAL_DC_DIGEST_COMPLETE_V1\n";
constexpr char closed[]="TB_CORPUS_REAL_DC_CLOSED_V1\n";
constexpr char done[]="TB_CORPUS_REAL_DC_BENIGN_PASS_V1 bytes=14470954 lf=98643 sha256=8d3572ccb85c21ba5916ec224b9717c1cff08f43876ebd441c74d106be93e01b\n";
constexpr std::array<std::uint8_t,32> expected={
    0x8d,0x35,0x72,0xcc,0xb8,0x5c,0x21,0xba,0x59,0x16,0xec,0x22,0x4b,0x97,0x17,0xc1,
    0xcf,0xf0,0x8f,0x43,0x87,0x6e,0xbd,0x44,0x1c,0x74,0xd1,0x06,0xbe,0x93,0xe0,0x1b};
constexpr std::array<std::uint32_t,8> initial={0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};
// Standard SHA-256 FIPS 180-4 round constants. Fixed arithmetic, no external provider.
constexpr std::array<std::uint32_t,64> K={
    0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
    0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
    0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
    0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
    0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
    0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
    0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
    0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u};
constexpr std::uint32_t rr(std::uint32_t v,unsigned n) noexcept {return (v>>n)|(v<<(32u-n));}
class Sha256 {
    std::array<std::uint32_t,8> h_=initial;
    std::array<std::uint8_t,64> block_{};
    std::size_t used_=0;
    std::uint64_t total_=0;
    void transform() noexcept {
        std::array<std::uint32_t,64> w{};
        for(std::size_t i=0;i<16;++i) {
            const auto j=4*i;
            w[i]=(std::uint32_t(block_[j])<<24)|(std::uint32_t(block_[j+1])<<16)|
                 (std::uint32_t(block_[j+2])<<8)|std::uint32_t(block_[j+3]);
        }
        for(std::size_t i=16;i<64;++i) {
            const auto x=w[i-15],y=w[i-2];
            const auto s0=rr(x,7)^rr(x,18)^(x>>3);
            const auto s1=rr(y,17)^rr(y,19)^(y>>10);
            w[i]=w[i-16]+s0+w[i-7]+s1;
        }
        auto a=h_[0],b=h_[1],c=h_[2],d=h_[3],e=h_[4],f=h_[5],g=h_[6],h=h_[7];
        for(std::size_t i=0;i<64;++i) {
            const auto t1=h+(rr(e,6)^rr(e,11)^rr(e,25))+((e&f)^((~e)&g))+K[i]+w[i];
            const auto t2=(rr(a,2)^rr(a,13)^rr(a,22))+((a&b)^(a&c)^(b&c));
            h=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;
        }
        h_[0]+=a;h_[1]+=b;h_[2]+=c;h_[3]+=d;h_[4]+=e;h_[5]+=f;h_[6]+=g;h_[7]+=h;
    }
public:
    bool update(const std::uint8_t* input,std::size_t n) noexcept {
        if(n>payload_bytes-total_)return false;
        total_+=n;
        while(n) {
            const auto room=block_.size()-used_;
            const auto take=n<room?n:room;
            std::memcpy(block_.data()+used_,input,take);
            used_+=take;input+=take;n-=take;
            if(used_==block_.size()){transform();used_=0;}
        }
        return true;
    }
    bool exact_finish() noexcept {
        if(total_!=payload_bytes)return false;
        // total_ is bounded by payload_bytes, so bit length cannot overflow uint64.
        const auto bits=total_*8u;
        block_[used_++]=0x80u;
        if(used_>56) {
            while(used_<64)block_[used_++]=0;
            transform();used_=0;
        }
        while(used_<56)block_[used_++]=0;
        for(unsigned i=0;i<8;++i)block_[56+i]=static_cast<std::uint8_t>(bits>>(56u-8u*i));
        transform();
        std::array<std::uint8_t,32> result{};
        for(std::size_t i=0;i<8;++i)
            for(unsigned j=0;j<4;++j)result[4*i+j]=static_cast<std::uint8_t>(h_[i]>>(24u-8u*j));
        return result==expected;
    }
};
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
    const int flags=::fcntl(input_fd,F_GETFL),fdflags=::fcntl(input_fd,F_GETFD),seals=::fcntl(input_fd,F_GET_SEALS);
    constexpr int required=F_SEAL_SEAL|F_SEAL_SHRINK|F_SEAL_GROW|F_SEAL_WRITE|0x20;
    // Linux LP64 kernel O_LARGEFILE may appear as 0x8000 despite libc macro 0.
    return ::fstat(input_fd,&st)==0 && S_ISREG(st.st_mode) && st.st_size==static_cast<off_t>(payload_bytes) &&
        (st.st_mode&07777)==0400 && (flags==O_RDONLY || flags==(O_RDONLY|0x8000)) &&
        fdflags==0 && seals==required && ::lseek(input_fd,0,SEEK_CUR)==0;
}
bool exact_read() noexcept {
    std::array<std::uint8_t,chunk_bytes> chunk{};
    Sha256 sha;
    std::size_t total=0,lf=0;
    std::uint8_t last=0;
    while(total<payload_bytes) {
        const auto remaining=payload_bytes-total;
        const auto request=remaining<chunk.size()?remaining:chunk.size();
        const auto got=rd(input_fd,chunk.data(),request);
        if(got<=0 || static_cast<std::size_t>(got)>request)return false;
        const auto n=static_cast<std::size_t>(got);
        if(!sha.update(chunk.data(),n))return false;
        for(std::size_t i=0;i<n;++i)if(chunk[i]=='\n')++lf;
        if(lf>expected_lf)return false;
        last=chunk[n-1];total+=n;
    }
    std::uint8_t extra=0;
    if(rd(input_fd,&extra,1)!=0 || total!=payload_bytes || lf!=expected_lf || last!='\n' || !sha.exact_finish())return false;
    return ::lseek(input_fd,0,SEEK_CUR)==static_cast<off_t>(payload_bytes);
}
bool exact_close() noexcept {
    // Close is never retried. Both size/hash and descriptor deletion are mandatory.
    if(::close(input_fd)!=0)return false;
    errno=0;
    return ::fcntl(input_fd,F_GETFD)==-1 && errno==EBADF;
}
}
int main() {
    unsigned char grant=0,extra=0;
    if(rd(STDIN_FILENO,&grant,0)!=0 || !fixed_input() || !frame(ready))return 2;
    if(rd(STDIN_FILENO,&grant,1)!=1 || grant!='R')return 2;
    if(!exact_read() || !frame(digest_complete))return 2;
    // FD198 remains open at exact payload_bytes until the sole C grant.
    if(rd(STDIN_FILENO,&grant,1)!=1 || grant!='C')return 2;
    if(!exact_close() || !frame(closed))return 2;
    if(rd(STDIN_FILENO,&grant,1)!=1 || grant!='G' || rd(STDIN_FILENO,&extra,1)!=0)return 2;
    timespec rem{3,0};
    while(::nanosleep(&rem,&rem)!=0){if(errno!=EINTR)return 2;}
    return frame(done)?0:2;
}
