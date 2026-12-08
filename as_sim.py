import numpy as np, pandas as pd

BOOK_FILE = "book_ticker.csv"
TRADES_FILE = "trades_2.csv"
SIZE = 0.001
TICK = 0.01

book = pd.read_csv(BOOK_FILE).sort_values(["timestamp", "update_id"]).reset_index(drop=True)
trades = pd.read_csv(TRADES_FILE).sort_values("recv_time").reset_index(drop=True)
ev_b = pd.DataFrame({"t": book["timestamp"].values, "kind": 1, "i": np.arange(len(book))})
ev_t = pd.DataFrame({"t": trades["recv_time"].values, "kind": 0, "i": np.arange(len(trades))})
events = pd.concat([ev_t, ev_b]).sort_values(["t", "kind"], kind="stable").reset_index(drop=True)
EK, EI, ET = events["kind"].values, events["i"].values, events["t"].values
b_bid, b_ask, b_mid, b_ts = (book[c].values for c in ["best_bid", "best_ask", "mid", "timestamp"])
t_price, t_m = trades["price"].values, trades["m"].values
DUR = ET[-1] - ET[0]

# ingredients measured from the data
mid_1s = book.set_index(pd.to_datetime(book["timestamp"], unit="s"))["mid"].resample("1s").last().ffill()
SIGMA = mid_1s.diff().dropna().std()        # USDT per sqrt(second)
print(f"sigma = {SIGMA:.2f} USDT/sqrt(s)   (sigma^2 = {SIGMA**2:.1f})")


def as_half_spread(gamma, k, sigma, tau):
    """Avellaneda-Stoikov half-spread: (gamma*sigma^2*tau + (2/gamma)*ln(1+gamma/k)) / 2"""
    return 0.5 * (gamma * sigma**2 * tau + (2.0 / gamma) * np.log(1.0 + gamma / k))


def run(half, eta=0.0, max_inv=None, fee_rate=0.0):
    """Quote bid = r - half, ask = r + half with r = mid - eta*inventory (never more aggressive than the touch)."""
    cash = inv = 0.0
    qb = qa = mid = None
    fills = []
    fees_total = 0.0
    for kind, i, t in zip(EK, EI, ET):
        if kind == 1:
            mid = b_mid[i]
            r = mid - eta * inv
            qb = np.floor(min(r - half, b_bid[i]) / TICK) * TICK
            qa = np.ceil(max(r + half, b_ask[i]) / TICK) * TICK
            continue
        if qb is None:
            continue
        if t_m[i] and t_price[i] <= qb and (max_inv is None or inv < max_inv):
            cash -= SIZE * qb; inv += SIZE; fees_total += fee_rate * SIZE * qb; cash -= fee_rate * SIZE * qb
            fills.append((t, +1, qb, mid))
        elif (not t_m[i]) and t_price[i] >= qa and (max_inv is None or inv > -max_inv):
            cash += SIZE * qa; inv -= SIZE; fees_total += fee_rate * SIZE * qa; cash -= fee_rate * SIZE * qa
            fills.append((t, -1, qa, mid))
    f = pd.DataFrame(fills, columns=["t", "side", "px", "mid"])
    equity = cash + inv * mid
    edge = (f["side"] * (f["mid"] - f["px"])).sum() * SIZE      # buy: mid-px, sell: px-mid
    return f, dict(fills=len(f), equity=equity, edge=edge, inventory=equity - edge + fees_total,
                   fees=fees_total, final_inv=inv)


def markout_per_btc(f, h):
    """Average PnL per BTC if each fill were closed at the mid h seconds later (includes the edge)."""
    tg = f["t"].values + h
    ok = tg <= b_ts[-1]
    idx = np.searchsorted(b_ts, tg[ok], side="right") - 1
    d = f[ok]
    return (d["side"].values * (b_mid[idx] - d["px"].values)).mean()


# ---- Experiment 1: how do fills and markouts depend on quote distance? (no skew, no cap) ----
print("\nEXPERIMENT 1: fixed half-spread sweep")
print(f"{'half':>6} {'fills':>6} {'fills/s/side':>12} {'edge/BTC':>9} {'markout 1s':>11} {'markout 5s':>11}")
for half in [0, 1, 2, 4, 8, 12, 16]:
    f, r = run(half)
    print(f"{half:>6} {r['fills']:>6} {r['fills'] / DUR / 2:>12.4f} {r['edge'] / (r['fills'] * SIZE):>9.2f} "
          f"{markout_per_btc(f, 1):>+11.2f} {markout_per_btc(f, 5):>+11.2f}")

# ---- Experiment 2: the textbook A-S quoter, taken literally ----
GAMMA, K, TAU = 0.05, 0.3, 1.0
half_as = as_half_spread(GAMMA, K, SIGMA, TAU)
eta_as = GAMMA * SIGMA**2 * TAU                     # textbook skew: q * gamma * sigma^2 * tau
f, r = run(half_as, eta=eta_as, max_inv=0.05)
print(f"\nEXPERIMENT 2: textbook A-S  gamma={GAMMA} k={K} tau={TAU}  -> half-spread {half_as:.2f}, skew {eta_as:.2f} USDT per BTC")
print({k_: round(float(v), 2) for k_, v in r.items()}, "| markout 1s/BTC", round(markout_per_btc(f, 1), 2))

# ---- Experiment 3: your own half-spread and skew ----
print("\nEXPERIMENT 3: half-spread 12 with different inventory skews (cap 0.05 BTC)")
print(f"{'eta':>6} {'fills':>6} {'edge':>8} {'inventory':>10} {'equity':>9} {'final_inv':>9}")
for eta in [0, 20, 100, 400]:
    f, r = run(12, eta=eta, max_inv=0.05)
    print(f"{eta:>6} {r['fills']:>6} {r['edge']:>+8.2f} {r['inventory']:>+10.2f} {r['equity']:>+9.2f} {r['final_inv']:>+9.3f}")