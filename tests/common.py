import hashlib
import os
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
CVA6 = Path(os.environ.get("CVA6_DIR", ROOT / "cva6"))
SIM = CVA6 / "work-ver" / "Variane_testharness"
# CVA6's own linker script. It puts tohost at the first 4 KiB boundary after .text.init,
# i.e. 0x80001000 (= +tohost_addr below) as long as .text.init stays under 4 KiB.
LINKER = CVA6 / "config" / "gen_from_riscv_config" / "linker" / "link.ld"
GCC = os.environ.get("RISCV_GCC", "riscv64-unknown-elf-gcc")


def build_program():
    """Compile programs/minimal.S into build/minimal.elf."""
    BUILD.mkdir(exist_ok=True)
    elf = BUILD / "minimal.elf"
    subprocess.run([GCC, "-nostdlib", "-nostartfiles", "-march=rv64gc", "-mabi=lp64d",
                    "-T", LINKER, ROOT / "programs/minimal.S", "-o", elf],
                   check=True)
    return elf


def build_shim():
    """Compile shim/read_section_shim.cpp into build/read_section_shim.so."""
    BUILD.mkdir(exist_ok=True)
    so = BUILD / "read_section_shim.so"
    subprocess.run(["g++", "-O2", "-shared", "-fPIC", ROOT / "shim/read_section_shim.cpp",
                    "-o", so, "-ldl"], check=True)
    return so


def simulate(elf, workdir, shim=None):
    """Run one simulation inside `workdir` (the simulator writes its logs in the cwd).
    With `shim`, preload it via LD_PRELOAD. Returns (seconds, md5 of the VCD)."""
    workdir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, LD_PRELOAD=str(shim)) if shim else None
    cmd = [SIM, "-v", "sim.vcd", elf, f"+elf_file={elf}", "+tohost_addr=80001000"]
    start = time.perf_counter()
    result = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True)
    seconds = time.perf_counter() - start
    print(result.stdout + result.stderr, end="", flush=True)
    assert "*** SUCCESS ***" in result.stderr, result.stderr[-2000:]
    return seconds, hashlib.md5((workdir / "sim.vcd").read_bytes()).hexdigest()
