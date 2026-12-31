#include "storage/memory_session.hpp"
#include "apc_resident_block_view_trial.hpp"
#include <iostream>
#include <string_view>
#ifndef TRIPLEBIT_PRIVATE_APC_FINITE_WRITE_TRIAL
#error "private finite write trial macro required"
#endif
#ifndef TRIPLEBIT_PRIVATE_MEMORY_APC_TYPED_OWNER_BOUNDED_ADMISSION
#error "exact qualified bounded private typed Owner required"
#endif
int main(int argc,char** argv){
    if(argc!=2||std::string_view(argv[1]).size()!=1)return 2;
    const auto shape=argv[1][0];
    if(shape!='U'&&shape!='D'&&shape!='H')return 2;
    try{
        triplebit::detail::ApcResidentBlockViewTestAccess::finite_write_correctness(shape);
        return 0;
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
    catch(...){std::cerr<<"APC finite unknown error\n";return 1;}
}
