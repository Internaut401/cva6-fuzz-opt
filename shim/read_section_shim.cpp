#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <dlfcn.h>
#include <cstdint>

#include <elf.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>

typedef void (*read_fn)(long long, void*, uint64_t);

// ELF path, taken from the simulator's own command line (+elf_file=...).
static std::string elf_path() {
    std::ifstream f("/proc/self/cmdline", std::ios::binary);
    std::string arg;
    while (std::getline(f, arg, '\0'))
        if (arg.rfind("+elf_file=", 0) == 0) return arg.substr(10);
    return "";
}

// Highest address used by the ELF: max(p_paddr + p_memsz) over PT_LOAD segments. 0 on error.
static uint64_t elf_end() {
    FILE* f = fopen(elf_path().c_str(), "rb");
    if (!f) return 0;
    Elf64_Ehdr eh;
    uint64_t end = 0;
    if (fread(&eh, sizeof eh, 1, f) == 1 && memcmp(eh.e_ident, ELFMAG, SELFMAG) == 0
        && eh.e_ident[EI_CLASS] == ELFCLASS64) {
        for (int i = 0; i < eh.e_phnum; i++) {
            Elf64_Phdr ph;
            fseek(f, eh.e_phoff + (uint64_t)i * eh.e_phentsize, SEEK_SET);
            if (fread(&ph, sizeof ph, 1, f) != 1) { end = 0; break; }
            if (ph.p_type == PT_LOAD && ph.p_memsz && ph.p_paddr + ph.p_memsz > end)
                end = ph.p_paddr + ph.p_memsz;
        }
    }
    fclose(f);
    return end;
}

extern "C" void read_section_void(long long address, void* buffer, uint64_t size) {
    static read_fn original = (read_fn)dlsym(RTLD_NEXT, "read_section_void");
    uint64_t end = elf_end();
    if (end > (uint64_t)address) {
        uint64_t needed = ((end - address) + 0xFFF) & ~0xFFFULL;  // round up to 4 KiB
        if (size > needed) {
            fprintf(stderr, "[shim] 0x%llx: reading 0x%llx of 0x%llx bytes, memset the rest\n",
                    address, (unsigned long long)needed, (unsigned long long)size);
            memset((char*)buffer + needed, 0, size - needed);
            size = needed;
        }
    }
    original(address, buffer, size);
}
