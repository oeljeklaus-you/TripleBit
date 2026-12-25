#define _GNU_SOURCE
#include <dlfcn.h>
#include <unistd.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include <stdio.h>
ssize_t write(int fd, const void *buf, size_t n) {
    ssize_t (*real_write)(int,const void *,size_t) = dlsym(RTLD_NEXT,"write");
    if (!real_write) _exit(90);
    ssize_t rc=real_write(fd,buf,n);
    int saved=errno;
    const char start[]="{\"operation\":\"backup\",\"phase\":\"started\"";
    if (fd==2 && rc==(ssize_t)n && n>=sizeof(start)-1 && !memcmp(buf,start,sizeof(start)-1)) {
        const char *a=getenv("TB_TEST_READY_FD"), *b=getenv("TB_TEST_RELEASE_FD");
        if (!a || !b || real_write(atoi(a),"R",1)!=1) _exit(91);
        char x; if (read(atoi(b),&x,1)!=1 || x!='G') _exit(92);
    }
    errno=saved;
    return rc;
}
