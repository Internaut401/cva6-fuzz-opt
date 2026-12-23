# cva6-fuzz-opt

Speeding up CVA6 Verilator simulations for fuzzing and testing.

The CVA6 Verilator testbench (`corev_apu/tb/ariane_tb.cpp`) always preloads 16 MB of
memory at `0x80000000` through fesvr's `read_section_void`, whatever the size of the ELF.
fesvr keeps that memory as one `std::map` node per byte, so the preload alone takes
seconds and ~1.8 GB of extra RAM per simulation, before the first clock cycle.

This repo contains an `LD_PRELOAD` shim that reads only the bytes the ELF actually uses
and zeroes the rest, plus scripts that compare it against stock CVA6.
Full write-up: https://marco-negro.com/posts/cva6-fuzz-opt/

Example on a laptop (Ryzen 7 PRO, 8 cores), `programs/minimal.S`:

| | stock | shim |
|---|---|---|
| preload | 7040 ms | 1 ms |
| one simulation | 7.9 s | 0.72 s |
| 20 simulations, 4 in parallel | | 0.24 s/sim |
| peak memory per simulation (max RSS) | ~2.3 GB | ~0.5 GB |

The VCD produced with the shim is byte-identical to the stock one. Peak memory was measured
with `/usr/bin/time -v` ("Maximum resident set size").

## Contents

| path | what |
|---|---|
| `cva6/` | CVA6 as a git submodule, pinned to the commit under test (`aa4f5a548`) |
| `patches/ariane_tb.cpp` | CVA6 testbench at that commit, plus a timer around the preload (`Preload time: N ms`) |
| `shim/read_section_shim.cpp` | the shim: replaces `read_section_void` and shrinks the read to the end of the ELF |
| `programs/minimal.S` | minimal bare-metal test program: sums an array, then writes `tohost` to end the simulation |
| `tests/` | Python scripts that build the program and the shim, run the simulations and time them |

## Setup

Tested on Ubuntu 26.04 (GCC 15, CMake 4, Python 3.14). The CVA6 part needs ~5 GB of disk
and ~20 minutes on an 8-core laptop.

### 1. RISC-V toolchain

Skip this if you already have a bare-metal RISC-V GCC (`riscv64-unknown-elf-gcc`) in `PATH`
and `RISCV` pointing to its install directory. Building the toolchain needs ~20 GB of
temporary disk space; `riscv-gnu-toolchain/` can be deleted afterwards.

```bash
sudo apt-get install autoconf automake autotools-dev curl python3 python3-pip python3-tomli \
  libmpc-dev libmpfr-dev libgmp-dev gawk build-essential bison flex texinfo gperf libtool \
  patchutils bc zlib1g-dev libexpat-dev ninja-build git cmake libglib2.0-dev libslirp-dev libncurses-dev

git clone https://github.com/riscv-collab/riscv-gnu-toolchain
cd riscv-gnu-toolchain
sudo mkdir -p /opt/riscv && sudo chown "$USER" /opt/riscv
./configure --prefix=/opt/riscv --enable-multilib
make -j$(nproc)                  # bare-metal (Newlib): riscv64-unknown-elf-gcc
cd ..
echo 'export RISCV=/opt/riscv' >> ~/.bashrc
echo 'export PATH=$RISCV/bin:$PATH' >> ~/.bashrc
source ~/.bashrc
```

### 2. Clone

```bash
git clone --recursive https://github.com/Internaut401/cva6-fuzz-opt.git
cd cva6-fuzz-opt
```

Already cloned without `--recursive`? Run `git submodule update --init --recursive`.

### 3. Verilator, Spike (fesvr) and the CVA6 model

From the repo root:

```bash
sudo apt-get install help2man perl make g++ flex bison libfl-dev zlib1g-dev

cd cva6
export NUM_JOBS=$(nproc)
export VERILATOR_INSTALL_DIR=$PWD/tools/verilator

# Verilator v5.008, installed in cva6/tools/verilator
CXXFLAGS="-O2 -include cstdint" bash verif/regress/install-verilator.sh

# Spike, installed in cva6/tools/spike (provides libfesvr.so)
CMAKE_POLICY_VERSION_MINIMUM=3.5 CXXFLAGS="-O2 -include cstdint" \
  bash verif/regress/install-spike.sh

# CVA6 model with VCD support, using the patched testbench
source verif/sim/setup-env.sh
cp ../patches/ariane_tb.cpp corev_apu/tb/ariane_tb.cpp
CXXFLAGS="-include cstdint" make verilate target=cv64a6_imafdc_sv39 \
  TRACE_FAST=1 verilator="verilator --no-timing"
cd ..
```

The result is `cva6/work-ver/Variane_testharness`, dynamically linked against
`cva6/tools/spike/lib/libfesvr.so`.

Notes:
- `RISCV` must be set before `source verif/sim/setup-env.sh`: without it the script stops
  early, Verilator is not added to `PATH` and `make verilate` fails.
- `CMAKE_POLICY_VERSION_MINIMUM=3.5` and `-include cstdint` work around CMake 4 and GCC 15,
  which reject the yaml-cpp vendored in Spike. Older versions do not need them.
- `install-spike.sh` does not stop on errors: check that `cva6/tools/spike/lib/libfesvr.so`
  exists. Before retrying a failed build, delete `cva6/tools/spike` and the `build`
  directories under `cva6/verif/core-v-verif/vendor/riscv/riscv-isa-sim/` (also the one in `yaml-cpp/`).
- The patched testbench only adds the `Preload time` print. After the `cp` the submodule is
  modified, but this repo's `git status` does not show it (`ignore = dirty` in `.gitmodules`).
  Back to the stock testbench: `git -C cva6 checkout corev_apu/tb/ariane_tb.cpp`, then
  `make verilate` again.

## Running the experiments

The scripts only need Python 3 (standard library) and can be run from any directory.
Each one compiles `programs/minimal.S` and the shim into `build/`, then runs every
simulation in its own directory under `build/` (the simulator writes its logs in the cwd).

```bash
python3 tests/run_stock.py [N]            # N stock simulations (default 3)
python3 tests/run_shim.py [N]             # 1 stock simulation as reference, then N with the shim
                                          # (default 3); checks that every VCD is identical to the stock one
python3 tests/run_workers.py [N] [W ...]  # N simulations with the shim for each number W of parallel
                                          # workers (default: N=20, W = 1 2 4)
```

Each script prints the simulator output, then a summary:

```
stock: 1 sim in 7.9 s
shim:  3 sims in 2.2 s (0.72 s/sim), VCD identical to stock
```

Environment variables:
- `CVA6_DIR`: use a CVA6 build somewhere else (it must contain `work-ver/Variane_testharness`).
- `RISCV_GCC`: RISC-V compiler (default `riscv64-unknown-elf-gcc`).

### Manual run

From the repo root:

```bash
mkdir -p build/manual
riscv64-unknown-elf-gcc -march=rv64gc -mabi=lp64d -nostdlib -nostartfiles \
  -T cva6/config/gen_from_riscv_config/linker/link.ld programs/minimal.S -o build/minimal.elf
g++ -O2 -shared -fPIC shim/read_section_shim.cpp -o build/read_section_shim.so -ldl

cd build/manual
# stock
../../cva6/work-ver/Variane_testharness -v sim.vcd ../minimal.elf +elf_file=../minimal.elf +tohost_addr=80001000
# with the shim
LD_PRELOAD=$PWD/../read_section_shim.so \
  ../../cva6/work-ver/Variane_testharness -v sim.vcd ../minimal.elf +elf_file=../minimal.elf +tohost_addr=80001000
```

Simulator arguments:
- `-v sim.vcd`: dump a VCD (optional).
- `+elf_file=<elf>`: the shim reads the ELF path from here; without it, it falls back to
  the full 16 MB read.
- `+tohost_addr=80001000`: the address whose write ends the simulation. `minimal.S` places
  `tohost` there as long as its `.text.init` stays under 4 KiB.

## How the shim works

`read_section_void` lives in `libfesvr.so` and the simulator imports it
(`nm -D Variane_testharness` shows `U read_section_void`), so a library loaded with
`LD_PRELOAD` can replace it. The shim:

1. gets the original function with `dlsym(RTLD_NEXT, "read_section_void")`;
2. reads the ELF path from `/proc/self/cmdline` (`+elf_file=`) and computes the end of its
   `PT_LOAD` segments;
3. zeroes the part of the buffer beyond the ELF (rounded up to 4 KiB) with `memset`;
   the final memory content is the same as with the full read;
4. calls the original with the reduced size. On any error (no `+elf_file`, not an ELF64)
   it does the full read.

## Limitations

The shim is a prototype for measurements, not a fix:
- it only works while fesvr is a shared library; with a static build it silently does nothing;
- it relies on testbench internals (the buffer is the contiguous SRAM, zeros outside the ELF);
- it is invisible: reading `ariane_tb.cpp` does not tell you the behavior changed.

The proper fix is a change to `ariane_tb.cpp` itself: zero the memory, then copy only the
sections of the ELF.

## License

MIT, see [LICENSE](LICENSE). `patches/ariane_tb.cpp` is a modified copy of a CVA6 file and
keeps its original Apache-2.0 license; the `cva6/` submodule has its own licenses.
