// Qualified donor submission contract; caller retains native streamer serialization.
#ifndef kern_tgl_same_tail_hpp
#define kern_tgl_same_tail_hpp
#include <stdint.h>
#include <string.h>
namespace TGLSameTail {
struct Entry {
 uint64_t owner,streamer,generation,context,descriptor,image,tail;
};
struct State {
 // Both elements of the last submission, the first element before it, and the
 // first equal tail forced.
 Entry previous[2] {},prior{},first{};
 // schema, attempts, valid, retained active item, same tail, forced, native forced, rejected
 uint64_t counts[8] {2};
 void forget() {previous[0]=previous[1]=prior={};}
};
// Linux execlists_update_context never submits an unchanged RING_TAIL without
// forcing a restore, whichever request carries it. Match on the context, not on
// the work item: a newly queued item can carry an equal tail. The previous
// second element can already be running before its switch event is handled.
// An advanced tail, reset generation or failed read declines. This deliberately
// does not implement Linux's broader rewind/WA-tail policy.
template<class Read,class Force>
void prepare(State &s,uint64_t owner,uint64_t streamer,uint64_t generation,Read read,Force force) {
 ++s.counts[1];Entry next[2] {};
 auto field=[&](uint64_t p,unsigned off,void *out,unsigned n) {
  return p && p+off+n>=p && read(p+off,out,n)==n;
 };
 uint64_t actualOwner=0,desc=0,activeItem=0,items[2] {};
 uint32_t bank=2;uint8_t engine=255,forced=0;
 auto element=[&](uint64_t item,Entry &e) {
  uint64_t buffer=0,length=0;uint32_t tail=0;
  e={};e.owner=owner;e.streamer=streamer;e.generation=generation;
  const bool ok=field(item,0,&e.context,8) &&
   field(e.context,0x50,&actualOwner,8) && actualOwner==owner &&
   field(e.context,0x6c,&engine,1) && engine==0 &&
   field(e.context,0x89,&e.descriptor,8) && (e.descriptor&1) &&
   field(e.context,0x98,&buffer,8) && field(buffer,0x20,&length,8) && length==81920 &&
   field(buffer,0x38,&e.image,8) && field(e.image,0x101c,&tail,4) && !(tail&7);
  e.tail=tail;return ok;
 };
 const bool ok=field(streamer,0x10,&actualOwner,8) && actualOwner==owner &&
  field(streamer,0x28,&desc,8) && field(desc,0,&engine,1) && engine==0 &&
  field(streamer,0x50,&bank,4) && bank<2 &&
  field(streamer,0x30+bank*16,&activeItem,8) &&
  field(streamer,0x30+(1-bank)*16,items,16) && element(items[0],next[0]) &&
  (!items[1] || element(items[1],next[1])) && field(next[0].context,0xc9,&forced,1);
 if(!ok) {++s.counts[7];s.forget();return;}
 ++s.counts[2];
 if(activeItem==items[0])++s.counts[3];
 if(!memcmp(&next[0],&s.previous[0],sizeof(Entry)) || !memcmp(&next[0],&s.previous[1],sizeof(Entry))) {
  ++s.counts[4];
  if(forced)++s.counts[6];
  else {
   force(next[0].context+0xc9);
   if(!s.counts[5])s.first=next[0];
   ++s.counts[5];
  }
 }
 s.prior=s.previous[0];s.previous[0]=next[0];s.previous[1]=next[1];
}
}
#endif
