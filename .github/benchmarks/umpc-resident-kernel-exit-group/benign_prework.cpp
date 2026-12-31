// Fixed harmless positive pre-work I/O qualification; never database work.
#include <cerrno>
#include <unistd.h>
#include <ctime>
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
int main(){
  if(!prework_barrier())return 2;
  timespec rem{3,0};
  while(::nanosleep(&rem,&rem)!=0){if(errno!=EINTR)return 2;}
  constexpr char done[]="B1_PREWORK_BENIGN_PASS_V1\n";
  ssize_t k;
  do{k=::write(STDOUT_FILENO,done,sizeof done-1);}while(k<0&&errno==EINTR);
  return k==static_cast<ssize_t>(sizeof done-1)?0:2;
}
