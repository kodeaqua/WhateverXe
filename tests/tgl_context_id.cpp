#include "kern_tgl_context_id.hpp"
#include <cassert>
#include <cstdio>
#include <set>
#include <thread>
#include <vector>
int main() {
 TGLContextID::State s;uint32_t counter=1;
 auto next=[&]{return __atomic_fetch_add(&counter,1,__ATOMIC_RELAXED);};
 auto take=[&]{return TGLContextID::acquire(s,next);};
 // Same numbers as the donor before the first wrap.
 for(uint32_t i=1;i<=6;++i)assert(take()==i);
 // ID 6 stays live while thousands of short contexts come and go.
 for(unsigned i=0;i<10000;++i) {
  const auto id=take();assert(id>6 && id<0x7FF);TGLContextID::release(s,id);
 }
 assert(s.counts[2] && !s.counts[3]);
 // An unnumbered or reserved ID never frees a live one.
 TGLContextID::release(s,0);TGLContextID::release(s,0x7FF);
 // Every ID can be live at once, then the shortage is counted and it still returns.
 std::set<uint32_t> ids;while(ids.size()<2040)assert(ids.insert(take()).second);
 assert(!s.counts[3]);assert(take() && s.counts[3]==1);
 TGLContextID::release(s,77);assert(take()==77);
 // Parallel creation never hands out one ID twice.
 TGLContextID::State p;counter=0x7F0;uint8_t held[2048] {};std::vector<std::thread> threads;
 for(unsigned t=0;t<4;++t)threads.emplace_back([&]{for(unsigned i=0;i<50000;++i) {
  const auto id=TGLContextID::acquire(p,next);assert(!__atomic_exchange_n(held+id,1,__ATOMIC_ACQ_REL));
  __atomic_store_n(held+id,0,__ATOMIC_RELEASE);TGLContextID::release(p,id);
 }});
 for(auto &t:threads)t.join();assert(!p.counts[3]);
 puts("tgl_context_id: ok");
}
