"""CVA6 stock: N simulations, one after the other.
Usage: python tests/run_stock.py [N=3]"""
import sys
from common import BUILD, build_program, simulate

n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
elf = build_program()
times = [simulate(elf, BUILD / "stock" / str(i))[0] for i in range(n)]
print(f"stock: {n} sims in {sum(times):.1f} s ({sum(times) / n:.2f} s/sim)")
