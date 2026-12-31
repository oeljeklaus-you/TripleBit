/* Static Linux x86-64 harmless file-custody witness; never a DB or corpus. */
typedef unsigned long U;
typedef long S;
static inline S sc(S n,S a,S b,S c,S d,S e,S f) {
 register S r10 __asm__("r10")=d,r8 __asm__("r8")=e,r9 __asm__("r9")=f;
 S ret; __asm__ volatile("syscall":"=a"(ret):"a"(n),"D"(a),"S"(b),"d"(c),"r"(r10),"r"(r8),"r"(r9):"rcx","r11","memory");return ret;
}
#define P(x) ((S)(U)(x))
#define C(n,a,b,c,d) sc(n,a,b,c,d,0,0)
#define AT -100
#define DIR 589824
#define RD 524288
#define WR 524289
#define CREATE 524481
#define TRUNC 524801
static const char payload[]="fixture\n";
static const char result[]="{\"ok\":true}\n";
static const char tb_done[]="TB_BENIGN_FILE_SCOPE_PASS_V1 role=tb\n";
static const char ox_done[]="TB_BENIGN_FILE_SCOPE_PASS_V1 role=ox\n";
static void die(void){C(231,2,0,0,0);__builtin_unreachable();}
static void eq(S a,S b){if(a!=b)die();}
static S op(S dir,const char* p,S fl,S m){return C(257,dir,P(p),fl,m);}
static void closefd(S f){eq(C(3,f,0,0,0),0);}
static void checkread(S f,const char* s,U n){
 char b[16];eq(C(0,f,P(b),n,0),(S)n);
 for(U i=0;i<n;i++)if(b[i]!=s[i])die();
 eq(C(0,f,P(b),1,0),0);
}
static void run(S tb) {
 S in=op(AT,"input",DIR,0);eq(in,3);
 S f=op(in,"payload",RD,0);eq(f,4);checkread(f,payload,8);closefd(f);
 /* These two denials deliberately reach the kernel Landlock floor. */
 eq(op(in,"payload",TRUNC,0),-13);
 eq(op(in,"../other/sentinel",RD,0),-13);
 S out=op(AT,"result",DIR,0);eq(out,4);
 eq(op(out,"escape",RD,0),-13);
 /* Exact role operations; no arbitrary result name. */
 if(tb){
  eq(C(258,out,P(".triplebit-export-A1b2C3"),0700,0),0);
  S stage=op(out,".triplebit-export-A1b2C3",DIR,0);eq(stage,5);
  f=op(stage,"rdf",CREATE,0600);eq(f,6);
  eq(C(1,f,P(result),12,0),12);eq(C(91,f,0600,0,0),0);closefd(f);
  eq(C(264,stage,P("rdf"),out,P("q00.json")),0);
  closefd(stage);eq(C(263,out,P(".triplebit-export-A1b2C3"),512,0),0);
 }else{
  f=op(out,"q00.json",CREATE,0600);eq(f,5);
  eq(C(1,f,P(result),12,0),12);closefd(f);
 }
 f=op(out,"q00.json",RD,0);eq(f,5);checkread(f,result,12);closefd(f);
 eq(op(out,"q00.json",CREATE,0600),-17);
 /* Monitor-level exact name/dirfd denials, checked before kernel. */
 eq(op(out,"unexpected",CREATE,0600),-1);
 eq(op(in,"q00.json",CREATE,0600),-1);
 eq(C(264,out,P("q00.json"),out,P("unexpected")),-1);
 eq(sc(265,out,P("q00.json"),out,P("unexpected"),0,0),-1);
 S tmp=op(AT,"tmp",DIR,0);eq(tmp,5);
 S cap=op(tmp,"limit",CREATE,0600);eq(cap,6);
 /* Kernel RLIMIT_FSIZE must refuse cap+1, no growth. Ignore SIGXFSZ
 * only in this benign witness, not an engine signal policy. */
 struct {U handler,flags,restorer,mask;} ign={1,0,0,0};
 eq(C(13,25,P(&ign),0,8),0);
 eq(C(77,cap,33554433,0,0),-27);
 eq(C(8,cap,0,2,0),0);closefd(cap);
 eq(C(263,tmp,P("limit"),0,0),0);closefd(tmp);
 /* Kernel seccomp floor denials, never bind/connect/network or spawn. */
 eq(C(41,2,1,0,0),-1);eq(C(41,1,1,0,0),-1);
 eq(C(57,0,0,0,0),-1);
 eq(C(59,P("./not-a-program"),0,0,0),-1);
 U lim[2]={268435457UL,1073741824UL};
 eq(C(160,9,P(lim),0,0),-1);
 closefd(out);closefd(in);
 eq(C(1,1,P(tb?tb_done:ox_done),37,0),37);
 C(231,0,0,0,0);__builtin_unreachable();
}
__attribute__((used,noreturn)) void start_c(U* sp){
 if(sp[0]!=2)die();
 const char* role=(const char*)sp[2];
 if(role[0]=='t'&&role[1]=='b'&&role[2]==0)run(1);
 if(role[0]=='o'&&role[1]=='x'&&role[2]==0)run(0);
 die();__builtin_unreachable();
}
__asm__(".global _start\n_start:\n mov %rsp,%rdi\n and $-16,%rsp\n call start_c\n ud2\n");
