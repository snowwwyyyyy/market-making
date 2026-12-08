import sys
import numpy as np
from mm_core import Market

DATA_DIRS = sys.argv[1:] or ["."]      # e.g.  python bootstrap_ci.py . day2
BLOCK = 30          # seconds per bootstrap block (keeps nearby fills together)
N_BOOT = 2000


def block_bootstrap(times, values, block=BLOCK, n=N_BOOT):
    """Mean and 95% CI of values, resampling whole time blocks (fills close in time are not independent)."""
    rng = np.random.default_rng(0)      # fixed seed per call: results don't depend on the scenario order
    ids = ((times - times.min()) // block).astype(int)
    blocks = [values[ids == b] for b in np.unique(ids)]
    means = np.empty(n)
    for k in range(n):
        pick = rng.integers(0, len(blocks), len(blocks))
        means[k] = np.concatenate([blocks[j] for j in pick]).mean()
    lo, hi = np.percentile(means, [2.5, 97.5])
    return values.mean(), lo, hi


scenarios = [
    ("touch, no queue",            dict(half=0, queue=False)),
    ("touch, queue",               dict(half=0)),
    ("touch, queue, gate 0.3",     dict(half=0, thresh=0.3)),
    ("touch, queue, gate 0.5",     dict(half=0, thresh=0.5)),
    ("touch, queue, tight-only",   dict(half=0, tight_only=True)),
    ("tight-only + gate 0.3",      dict(half=0, tight_only=True, thresh=0.3)),
    ("half-spread 8, queue",       dict(half=8)),
    ("half-spread 12, queue",      dict(half=12)),
]
for data_dir in DATA_DIRS:
    m = Market(data_dir)
    print(f"\n=== {data_dir} ===")
    print(f"{'scenario':>26} {'fills':>6} {'markout 1s/BTC':>15} {'95% CI':>20}   significant?")
    for name, kw in scenarios:
        f, eq, inv = m.run(**kw)
        t, mo = m.markouts(f, 1.0)
        mean, lo, hi = block_bootstrap(t, mo)
        sig = "yes" if (lo > 0 or hi < 0) else "NO (CI includes 0)"
        print(f"{name:>26} {len(f):>6} {mean:>+15.2f} {f'[{lo:+.2f}, {hi:+.2f}]':>20}   {sig}")