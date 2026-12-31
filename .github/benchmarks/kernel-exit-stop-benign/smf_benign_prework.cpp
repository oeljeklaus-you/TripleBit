// Fixed harmless stable maps descriptor qualification; no database work.
#include <cerrno>
#include <unistd.h>
#include <ctime>
#include <array>
#include <cstdlib>
#include <fcntl.h>
#include <mutex>
// Source-pinned CI-only pre-work protocol. No graph, fixture or worker exists yet.
// A zero-length read resolves the POSIX read path without consuming input.
// The exact READY frame is atomic on a blocking pipe; any partial write fails.
// The only accepted grant is one ASCII G followed by EOF, before run() begins.
static bool prework_barrier() noexcept {
  constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
  unsigned char grant=0, extra=0;
  ssize_t k;
  do{k=::read(STDIN_FILENO,&grant,0);}while(k<0&&errno==EINTR);
  if(k!=0)return false;
  do{k=::write(STDOUT_FILENO,ready,sizeof ready-1);}while(k<0&&errno==EINTR);
  if(k!=static_cast<ssize_t>(sizeof ready-1))return false;
  do{k=::read(STDIN_FILENO,&grant,1);}while(k<0&&errno==EINTR);
  if(k!=1||grant!='G')return false;
  do{k=::read(STDIN_FILENO,&extra,1);}while(k<0&&errno==EINTR);
  return k==0;
}
// Only exact owned fd 3. No close/reopen/dup; kernel retires it after exit-stop.
static constexpr int maps_fd=3;
static bool open_maps_once() noexcept {
  const int fd=::open("/proc/self/maps",O_RDONLY|O_CLOEXEC);
  if(fd!=maps_fd)return false;
  const int ff=::fcntl(fd,F_GETFD),fl=::fcntl(fd,F_GETFL);
  return ff>=0&&(ff&FD_CLOEXEC)!=0&&fl>=0&&(fl&O_ACCMODE)==O_RDONLY;
}
// Private buffer, lock only seek/read. No proc content printed.
static bool reread_maps(){
  static std::mutex maps_mutex;
  std::array<char,1024*1024> data;
  std::size_t used=0;bool eof=false;
  {
    std::lock_guard<std::mutex> lock(maps_mutex);
    off_t off;
    do{off=::lseek(maps_fd,0,SEEK_SET);}while(off<0&&errno==EINTR);
    if(off!=0)return false;
    while(used<data.size()){
      const auto n=::read(maps_fd,data.data()+used,data.size()-used);
      if(n<0){if(errno==EINTR)continue;return false;}
      if(n==0){eof=true;break;}
      used+=static_cast<std::size_t>(n);
    }
  }
  return eof&&used&&data[used-1]=='\n';
}
int main(){
  if(!open_maps_once()||!prework_barrier())return 2;
  try{if(!reread_maps()||!reread_maps())return 2;}catch(...){return 2;}
  timespec rem{3,0};
  while(::nanosleep(&rem,&rem)!=0){if(errno!=EINTR)return 2;}
  constexpr char done[]="SMF_PREWORK_BENIGN_PASS_V1 2\n";
  ssize_t k;
  do{k=::write(STDOUT_FILENO,done,sizeof done-1);}while(k<0&&errno==EINTR);
  if(k!=static_cast<ssize_t>(sizeof done-1))return 2;
  std::_Exit(0);
}
