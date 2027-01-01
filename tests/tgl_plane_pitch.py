#!/usr/bin/env python3
"""Execute the native parent-to-child shared copy and its replacement on x86_64."""
from pathlib import Path
import re, subprocess, sys, tempfile
root = Path(__file__).resolve().parents[1]
if len(sys.argv) > 1:
    s = (root / 'WhateverXe/kern_tgl_plane_pitch.hpp').read_text()
    b = Path(sys.argv[1]).read_bytes()
    for site, name in [('Site', 'Native'), ('TableSite', 'Table'), ('SharedSite', 'Shared')]:
        offset = int(re.search(r'\b' + site + r'=(0x[0-9A-F]+)', s).group(1), 16)
        raw = re.search(r'uint8_t ' + name + r'\[\] \{([^}]+)\}', s).group(1)
        want = bytes(int(v.strip(), 0) for v in raw.split(','))
        assert b[offset:offset + len(want)] == want, name
code = r'''
#include "kern_tgl_plane_pitch.hpp"
#include <sys/mman.h>
#include <stdio.h>
#include <stdlib.h>
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d: %s\n",__LINE__,#x);exit(1);}}while(0)
using namespace TGLPlanePitch;
using Run=void(*)(void *,void *,void *,void *);
static Run build(bool patched) {
 auto m=(uint8_t *)mmap(nullptr,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANON,-1,0);CHECK(m!=MAP_FAILED);
 // Save the native callee-saved registers and load them as initialize does.
 const uint8_t entry[] {0x41,0x54,0x41,0x56,0x53,0x49,0x89,0xFC,0x49,0x89,0xF6,0x48,0x89,0xD3,0x48,0x89,0xC8};
 uint8_t call[] {0x49,0xBB,0,0,0,0,0,0,0,0,0x41,0xFF,0xD3,0x5B,0x41,0x5E,0x41,0x5C,0xC3};
 auto copy=(void *(*)(void *,const void *,size_t))memcpy;memcpy(call+2,&copy,8);
 uint8_t site[sizeof(Native)];memcpy(site,Native,sizeof(site));
 if(patched)encode(site,(uintptr_t)tglPlanePitchBridge);
 auto p=m;memcpy(p,entry,sizeof(entry));p+=sizeof(entry);memcpy(p,site,sizeof(site));p+=sizeof(site);memcpy(p,call,sizeof(call));
 CHECK(!mprotect(m,4096,PROT_READ|PROT_EXEC));return (Run)m;
}
struct Case {uint32_t plane,planes,size;uint8_t type;bool table;uint32_t pitch[3];};
static uint32_t run(Run f,const Case &c,bool &rest) {
 alignas(8) uint8_t child[0x300] {},parent[0x300] {},owner[0xD00] {},table[3*0x28];
 uint8_t from[0x40],to[0x40],want[0x40];memset(table,0xEE,sizeof(table));memset(to,0xA5,sizeof(to));memcpy(want,to,sizeof(to));
 for(unsigned i=0;i<sizeof(from);++i)from[i]=i+1;
 memcpy(from+0x10,&c.pitch[0],4);memcpy(want,from,c.size);
 for(unsigned i=0;i<3;++i)memcpy(table+i*0x28+0xC,&c.pitch[i],4);
 field<void *>(child,0x18)=owner;field<uint32_t>(owner,0xCE0)=c.size;child[0x14]=0x82;field<uint32_t>(child,0xF8)=c.plane;
 parent[0x14]=c.type;field<void *>(parent,0x250)=c.table?table:nullptr;field<uint32_t>(parent,0x258)=c.planes*0x28;
 f(child,parent,to,from);
 uint32_t pitch;memcpy(&pitch,to+0x10,4);
 rest=!memcmp(to,want,0x10) && !memcmp(to+0x14,want+0x14,sizeof(to)-0x14);return pitch;
}
int main() {
 const auto native=build(false),fixed=build(true);bool rest;
 const Case wide {1,2,0x20,0xC0,true,{4096,8192,0}};
 CHECK(run(native,wide,rest)==4096 && rest); // the defect: chroma read at luma pitch
 CHECK(run(fixed,wide,rest)==8192 && rest);
 CHECK(run(fixed,{1,2,0x20,0xC0,true,{8192,4096,0}},rest)==4096 && rest);
 CHECK(run(fixed,{2,3,0x20,0xC0,true,{4096,2048,1024}},rest)==1024 && rest);
 // Every other input keeps the native result.
 const Case same[] {{0,2,0x20,0xC0,true,{4096,8192,0}},{1,2,0x20,0xC0,true,{4096,4096,0}},
  {2,2,0x20,0xC0,true,{4096,8192,512}},{1,2,0x20,0x82,true,{4096,8192,0}},{1,2,0x20,0xC0,false,{4096,8192,0}},
  {1,2,0x10,0xC0,true,{4096,8192,0}},{1,2,0,0xC0,true,{4096,8192,0}},{1,2,0x20,0xC0,true,{4096,0,0}}};
 for(auto &c:same) {const auto a=run(native,c,rest);CHECK(rest);CHECK(run(fixed,c,rest)==a && rest);}
 puts("PASS plane pitch: native defect reproduced, own pitch published, other inputs native");
}
'''
with tempfile.TemporaryDirectory() as d:
    p = Path(d); (p/'test.cpp').write_text(code)
    subprocess.run(['clang++', '-std=c++17', '-arch', 'x86_64', '-I' + str(root/'WhateverXe'), str(p/'test.cpp'), '-o', str(p/'test')], check=True)
    subprocess.run([str(p/'test')], check=True)
