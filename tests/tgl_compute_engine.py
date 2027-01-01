#!/usr/bin/env python3
"""Run the production Development override and its host-scheduler gate."""
from pathlib import Path
import re, subprocess, tempfile
source = (Path(__file__).resolve().parents[1] / 'WhateverXe/kern_xe.cpp').read_text()
helper = re.search(r'static bool tglSetDevelopmentOption\(.*?\n\}', source, re.S)[0]
start = re.search(r'bool XE::wrapTGLAcceleratorStart\(.*?\n\}', source, re.S)[0]
gate = re.search(r'\tif \(checkKernelArgument\("-disablegfxfirmware"\)\) \{.*?(?=  tglHost\.startingOwner=that;)', start, re.S)[0] + '}'
assert start.index(gate[:-1]) < start.index('callbackXE->orgTGLAcceleratorStart)(that, provider)')
code = r'''
#include <map>
#include <string>
#include <stdio.h>
#include <stdlib.h>
#define CHECK(x) do{if(!(x)){fprintf(stderr,"line %d: %s\n",__LINE__,#x);exit(1);}}while(0)
static int live=0;
struct OSObject {int refs=1;OSObject(){++live;} virtual ~OSObject(){--live;} void retain(){++refs;} void release(){if(!--refs)delete this;}};
struct OSNumber:OSObject {unsigned v;static OSNumber *withNumber(unsigned v,unsigned){auto n=new OSNumber;n->v=v;return n;}};
struct OSDictionary:OSObject {
 std::map<std::string,OSObject *> m;
 ~OSDictionary(){for(auto &e:m)e.second->release();}
 bool setObject(const char *k,OSObject *o){o->retain();if(m.count(k))m[k]->release();m[k]=o;return true;}
 static OSDictionary *withDictionary(OSDictionary *d){auto c=new OSDictionary;for(auto &e:d->m)c->setObject(e.first.c_str(),e.second);return c;}
 int get(const char *k){return m.count(k)?int(static_cast<OSNumber *>(m[k])->v):-1;}
};
struct IORegistryEntry {
 OSDictionary props;int ready=-1;
 OSObject *getProperty(const char *k){return props.m.count(k)?props.m[k]:nullptr;}
 bool setProperty(const char *k,OSObject *o){return props.setObject(k,o);}
 void setProperty(const char *,bool v){ready=v;}
 static IORegistryEntry *getRegistryRoot(){static IORegistryEntry r;return &r;}
};
using IOService=IORegistryEntry;
#define OSDynamicCast(T,p) dynamic_cast<T *>(p)
#define OSSafeReleaseNULL(p) do{if(p)(p)->release();(p)=nullptr;}while(0)
static bool host;
static bool checkKernelArgument(const char *){return host;}
HELPER
static void start(IOService *that) {
GATE
}
int main() {
 auto root=IORegistryEntry::getRegistryRoot();const int before=live;
 for(bool scheduler:{false,true}) {
  host=scheduler;root->ready=-1;
  IOService service;auto personality=new OSDictionary;
  for(auto e:std::map<std::string,unsigned>{{"EnableMultiContext",1},{"EnablePreemption",1},{"GraphicsSchedulerSelect",5}}) {
   auto n=OSNumber::withNumber(e.second,32);personality->setObject(e.first.c_str(),n);n->release();
  }
  service.setProperty("Development",personality);start(&service);
  auto now=static_cast<OSDictionary *>(service.getProperty("Development"));
  CHECK(now->get("EnableMultiContext")==(scheduler?0:1));
  CHECK(now->get("EnablePreemption")==1 && now->get("GraphicsSchedulerSelect")==5 && now->m.size()==3);
  CHECK(personality->get("EnableMultiContext")==1); // the shared personality is never edited
  CHECK(root->ready==(scheduler?1:-1));personality->release();
 }
 {IOService bare;start(&bare);CHECK(!root->ready && !bare.getProperty("Development"));}
 CHECK(live==before);
 puts("PASS compute engine: host scheduler selects native single-engine mode, other options kept");
}
'''.replace('HELPER', helper).replace('GATE', gate)
with tempfile.TemporaryDirectory() as d:
    p = Path(d); (p/'test.cpp').write_text(code)
    subprocess.run(['clang++', '-std=c++17', '-fsanitize=address,undefined', str(p/'test.cpp'), '-o', str(p/'test')], check=True)
    subprocess.run([str(p/'test')], check=True)
