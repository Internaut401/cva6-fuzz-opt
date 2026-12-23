"""N simulations with the shim, run in parallel by W threads (each thread just
waits on its own simulator process), for each W given.
Usage: python tests/run_workers.py [N=20] [W ...=1 2 4]"""
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from common import BUILD, build_program, build_shim, simulate

n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
worker_counts = [int(w) for w in sys.argv[2:]] or [1, 2, 4]
elf, shim = build_program(), build_shim()

for w in worker_counts:
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=w) as pool:
        md5s = list(pool.map(lambda i: simulate(elf, BUILD / f"workers_{w}" / str(i), shim)[1],
                             range(n)))
    seconds = time.perf_counter() - start
    assert len(set(md5s)) == 1, "parallel runs produced different VCDs"
    print(f"workers={w}: {n} sims in {seconds:.1f} s ({seconds / n:.2f} s/sim)")
