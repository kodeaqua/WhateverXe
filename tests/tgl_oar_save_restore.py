#!/usr/bin/env python3
"""Execute the OAR patch bytes: the native write sets 2244[8], the replacement clears it."""
from pathlib import Path
import re, subprocess, tempfile

source = (Path(__file__).resolve().parents[1] / 'WhateverXe/kern_xe.cpp').read_text()
arrays = '\n'.join(re.search(r'const uint8_t ' + name + r'\[\] \{.*?\};', source, re.S)[0]
                   for name in ['oarImageHead', 'oarImageSkip', 'oarEnable', 'oarDisable'])
code = r'''
#include <initializer_list>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d: %s\n",__LINE__,#x);exit(1);}}while(0)
ARRAYS
static uint32_t regs[0x3000/4];
static uint32_t run(const uint8_t *insn,size_t n,uint32_t before) {
 static auto page=static_cast<uint8_t *>(mmap(nullptr,4096,PROT_READ|PROT_WRITE|PROT_EXEC,MAP_ANON|MAP_PRIVATE,-1,0));
 CHECK(page!=MAP_FAILED);
 const uint8_t load[] {0x48,0x89,0xF8}; // mov rax,rdi
 memcpy(page,load,3);memcpy(page+3,insn,n);page[3+n]=0xC3;
 regs[0x2244/4]=before;reinterpret_cast<void (*)(void *)>(page)(regs);
 return regs[0x2244/4];
}
int main() {
 static_assert(sizeof(oarEnable)==sizeof(oarDisable),"same length");
 CHECK(oarImageSkip[0]==0xC3 && sizeof(oarImageHead)==24);
 for(uint32_t before:{0u,0x100u}) {
  // Masked register: the high half selects which low bits the write changes.
  CHECK((run(oarEnable,sizeof(oarEnable),before)&0x1000100)==0x1000100);
  CHECK(run(oarDisable,sizeof(oarDisable),before)==0x1000000);
 }
}
'''.replace('ARRAYS', arrays)
with tempfile.TemporaryDirectory() as folder:
    test = Path(folder) / 'test'
    test.with_suffix('.cpp').write_text(code)
    subprocess.run(['clang++', '-std=c++17', '-arch', 'x86_64', str(test.with_suffix('.cpp')), '-o', str(test)], check=True)
    subprocess.run([str(test)], check=True)
