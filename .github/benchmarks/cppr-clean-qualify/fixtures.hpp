#pragma once
struct Spec { const char* id; const char* kind; unsigned roots,tags,n,inner; const char* mode; bool target; unsigned graph,rows,width; };
constexpr Spec cases[]={
    {"repeat_chain8","chain",1,64,8,16,"forward",true,72,512,2},
    {"repeat_chain32","chain",1,32,32,16,"forward",true,64,1024,2},
    {"repeat_cycle5","cycle",1,128,5,16,"forward",true,133,640,2},
    {"repeat_dense16","dense",1,32,16,8,"forward",true,272,512,2},
    {"repeat_backward16","chain",1,64,16,16,"backward",true,80,1024,2},
    {"repeat_multiplicity","cycle",4,32,5,16,"project",true,148,640,1},
    {"overflow33","chain",1,32,33,8,"forward",false,65,1056,2},
    {"unique_keys","chain",64,1,8,16,"forward",false,576,512,2},
    {"two_repeats","chain",16,2,8,32,"forward",false,160,256,2},
    {"distinct","chain",1,64,8,16,"distinct",false,72,8,1},
    {"filter","chain",1,64,8,32,"filter",false,72,8,2},
    {"star","chain",1,64,8,16,"star",false,72,576,2},
    {"sequence","chain",1,64,8,32,"sequence",false,72,64,2},
    {"workers2","chain",4,16,8,16,"workers",false,96,512,2},
};
