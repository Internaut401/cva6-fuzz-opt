"""CVA6 with the shim: 1 stock simulation as reference, then N with the shim.
Checks that every VCD is byte-identical to the stock one.
Usage: python tests/run_shim.py [N=3]"""
import sys
from common import BUILD, build_program, build_shim, simulate

n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
elf, shim = build_program(), build_shim()

stock_time, stock_md5 = simulate(elf, BUILD / "ref_stock")
runs = [simulate(elf, BUILD / "shim" / str(i), shim) for i in range(n)]
assert all(md5 == stock_md5 for _, md5 in runs), "VCD with shim differs from stock"

total = sum(t for t, _ in runs)
print(f"stock: 1 sim in {stock_time:.1f} s")
print(f"shim:  {n} sims in {total:.1f} s ({total / n:.2f} s/sim), VCD identical to stock")
