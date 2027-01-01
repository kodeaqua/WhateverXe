// The donor numbers hardware contexts with counter++ & 0x7FF and never checks
// that the number is free. After a wrap a new context shares the ID of a live
// one, and the CSB then reports a switch between two contexts as 6 -> 6.
#ifndef kern_tgl_context_id_hpp
#define kern_tgl_context_id_hpp
#include <stdint.h>
namespace TGLContextID {
// 0x7FF means idle in a CSB event. 0 is what an unnumbered context holds.
constexpr uint32_t Mask=0x7FF;
struct State {
 uint64_t used[(Mask+1)/64] {};
 // schema, assigned, skipped because in use, none free
 uint64_t counts[4] {1};
};
// Keep the donor's round-robin order: a released ID is the last to be reused.
// shortcut: with all 2046 IDs live the donor's collision remains, refuse the context if counts[3] is ever seen.
template<class Next>
uint32_t acquire(State &s,Next next) {
 uint32_t id=0;
 for(unsigned tries=0;tries<2*(Mask+1);++tries) {
  const uint32_t candidate=next()&Mask;
  if(!candidate || candidate==Mask)continue;
  id=candidate;const uint64_t bit=1ULL<<(id&63);
  if(!(__atomic_fetch_or(&s.used[id/64],bit,__ATOMIC_ACQ_REL)&bit)) {
   __atomic_fetch_add(&s.counts[1],1,__ATOMIC_RELAXED);return id;
  }
  __atomic_fetch_add(&s.counts[2],1,__ATOMIC_RELAXED);
 }
 __atomic_fetch_add(&s.counts[3],1,__ATOMIC_RELAXED);return id;
}
inline void release(State &s,uint32_t id) {
 if(id && id<Mask)__atomic_fetch_and(&s.used[id/64],~(1ULL<<(id&63)),__ATOMIC_ACQ_REL);
}
}
#endif
