#pragma once
struct Spec { const char* id; unsigned roots,fan,steps,mask,long_chars; const char* mode; unsigned inner,graph,expected; bool target; };
constexpr Spec specs[]={
    {"thin4",128,1,4,1,0,"normal",64,512,128,true},
    {"dense4",8,4,4,1,0,"normal",2,128,2048,true},
    {"long6",16,2,6,1,96,"normal",4,192,1024,true},
    {"long8",4,2,8,1,96,"normal",4,64,1024,true},
    {"sparse8",128,1,8,1,0,"normal",64,1024,128,true},
    {"dense_partial4",8,3,4,3,0,"normal",8,96,648,true},
    {"full4",8,4,4,31,0,"normal",2,128,2048,false},
    {"full8",4,2,8,511,96,"normal",4,64,1024,false},
    {"one_dead4",8,3,4,15,0,"normal",8,96,648,false},
    {"no_filter4",128,1,4,1,0,"no_filter",64,512,128,false},
    {"distinct4",8,4,4,1,0,"distinct",2,128,8,false},
    {"unsupported4",8,3,4,1,0,"unsupported",8,96,648,false},
    {"analyzed",3,2,3,1,0,"analyzed",256,111,4,false},
    {"disk",3,2,3,1,0,"disk",16,111,4,false},
};
