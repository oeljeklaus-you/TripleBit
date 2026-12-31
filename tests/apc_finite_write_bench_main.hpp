#pragma once
// Only the two dedicated finite timing executables use stable FD custody.
#define TRIPLEBIT_PRIVATE_APC_FINITE_STABLE_MAPS_FD 1
#include "storage/memory_session.hpp"
#include "apc_resident_block_view_trial.hpp"
#include <cerrno>
#include <cstdlib>
#include <iostream>
#include <string_view>
#include <unistd.h>
#ifndef TRIPLEBIT_PRIVATE_APC_FINITE_WRITE_TRIAL
#error "exact finite source required"
#endif
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
#error "exact bounded typed Owner required"
#endif
// Exact previously qualified blocking-pipe grant protocol. No fixture/worker before grant EOF.
static bool apc_finite_prework() noexcept {
    constexpr char ready[]="B1_WORKLOAD_READY_V1\n";
    unsigned char grant=0,extra=0;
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
template<bool Diagnostic>
int apc_finite_main(int argc,char** argv){
    if(!triplebit::experimental::apc_pool_reference::stable_maps_open_before_ready())return 2;
    if(!apc_finite_prework())return 2;
    if(argc!=3||std::string_view(argv[1]).size()!=1||std::string_view(argv[2]).size()!=1)return 2;
    const auto mode=argv[1][0],shape=argv[2][0];
    if((mode!='P'&&mode!='M'&&mode!='S')||(shape!='U'&&shape!='D'&&shape!='H'))return 2;
    try{
        triplebit::detail::ApcResidentBlockViewTestAccess::finite_write_timing<Diagnostic>(mode,shape);
        // Every burst, pin, owner, pool and final anchor already retired. Exact receipt flushed.
        // Do not run unrelated process-global C++ shutdown work after the completed receipt.
        std::cout.flush();if(!std::cout)return 3;
        std::_Exit(0);
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
    catch(...){std::cerr<<"APC finite unknown error\n";return 1;}
}
