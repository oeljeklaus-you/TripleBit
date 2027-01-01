// Fixed harmless source-pinned prework qualification, no database or file output.
#include <cerrno>
#include <unistd.h>
#include <ctime>
#include <cstddef>
// Original exact READY/G+EOF barrier.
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
static bool emit(const char* p,std::size_t n) noexcept {
  while(n){
    ssize_t k;
    do{k=::write(STDOUT_FILENO,p,n);}while(k<0&&errno==EINTR);
    if(k<=0||static_cast<std::size_t>(k)>n)return false;
    p+=k;n-=static_cast<std::size_t>(k);
  }
  return true;
}
int main(){
  if(!prework_barrier())return 2;
  timespec rem{3,0};
  while(::nanosleep(&rem,&rem)!=0){if(errno!=EINTR)return 2;}
  constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
  constexpr char done[]="B1_FSIZE_PIPE_BENIGN_PASS_V1\n";
  constexpr std::size_t count=774481-(sizeof ready-1)-(sizeof done-1);
  static_assert(count>65536 && count+sizeof ready-1+sizeof done-1==774481);
  char buffer[4096];
  for(std::size_t i=0;i<count;){
    const std::size_t n=(count-i<sizeof buffer)?count-i:sizeof buffer;
    for(std::size_t j=0;j<n;++j)buffer[j]=static_cast<char>('A'+(i+j)%26);
    if(!emit(buffer,n))return 2;
    i+=n;
  }
  return emit(done,sizeof done-1)?0:2;
}
