#ifndef kern_tgl_plane_pitch_hpp
#define kern_tgl_plane_pitch_hpp

#include <stddef.h>
#include <stdint.h>
#include <string.h>

// An IOSurface plane texture inherits its parent's client-shared block, whose
// row pitch describes plane 0 only. Metal samples with that pitch, while page-on
// tiles each plane with its own. Publish the pitch that page-on uses.
namespace TGLPlanePitch {
constexpr size_t Method=0x6E8CC,Site=0x6EE65;
// IGAccelResource::initialize, arguments of the parent-to-child memcpy.
constexpr uint8_t Native[] {0x49,0x8B,0x4C,0x24,0x18,0x8B,0x91,0xE0,0x0C,0,0,
    0x48,0x89,0xDF,0x48,0x89,0xC6};
// IGAccelResource::calculateIOSurfaceDeviceCacheVRAMBytes: table stores.
constexpr size_t TableSite=0x7316E;
constexpr uint8_t Table[] {0x42,0x89,0x5C,0x30,0xE4,0x46,0x89,0x54,0x30,0xEC,
    0x42,0x89,0x4C,0x30,0xE0,0x46,0x89,0x6C,0x30,0xE8};
// Same method: the shared pitch is stored for plane 0 only.
constexpr size_t SharedSite=0x731E8;
constexpr uint8_t Shared[] {0x44,0x89,0x50,0x10};

template<class T> inline T &field(void *p,size_t offset) {
    return *reinterpret_cast<T *>(static_cast<uint8_t *>(p)+offset);
}

inline void copyShared(void *child,void *parent,void *childShared,const void *parentShared) {
    const auto size=field<uint32_t>(field<void *>(child,0x18),0xCE0);
    memcpy(childShared,parentShared,size);
    constexpr uint32_t entry=0x28;
    const auto plane=field<uint32_t>(child,0xF8);
    auto table=field<void *>(parent,0x250);
    if(!plane || size<0x14 || field<uint8_t>(parent,0x14)!=0xC0 || !table ||
       plane>=field<uint32_t>(parent,0x258)/entry)return;
    const auto pitch=field<uint32_t>(table,plane*entry+0xC);
    if(pitch)field<uint32_t>(childShared,0x10)=pitch;
}

inline void encode(uint8_t (&code)[sizeof(Native)],uintptr_t target) {
    const uint8_t call[] {0x49,0xBB,0,0,0,0,0,0,0,0,0x41,0xFF,0xD3,0x0F,0x1F,0x40,0}; // movabs r11; call r11; nop
    static_assert(sizeof(call)==sizeof(Native),"patch length");
    memcpy(code,call,sizeof(call));memcpy(code+2,&target,sizeof(target));
}
}

extern "C" __attribute__((used)) void tglPlanePitchCopy(void *child,void *parent,void *childShared,const void *parentShared) {
    TGLPlanePitch::copyShared(child,parent,childShared,parentShared);
}
// r12/r14 hold child/parent, rbx/rax their shared blocks. The copy is complete
// on return, so the native memcpy that follows receives zero length.
extern "C" __attribute__((naked,used)) void tglPlanePitchBridge() {
    asm volatile(
        "pushq %rbp\n"
        "movq %rsp, %rbp\n"
        "movq %r12, %rdi\n"
        "movq %r14, %rsi\n"
        "movq %rbx, %rdx\n"
        "movq %rax, %rcx\n"
        "callq _tglPlanePitchCopy\n"
        "movq %rbx, %rdi\n"
        "movq %rbx, %rsi\n"
        "xorl %edx, %edx\n"
        "popq %rbp\n"
        "retq\n");
}

#endif
