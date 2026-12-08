import sys
import numpy as np, pandas as pd

DATA_DIR = sys.argv[1] if len(sys.argv) > 1 else "."
SIZE, TICK, EPS = 0.001, 0.01, 1e-9

book = pd.read_csv(f"{DATA_DIR}/book_ticker.csv").sort_values(["timestamp", "update_id"]).reset_index(drop=True)
trades = pd.read_csv(f"{DATA_DIR}/trades_2.csv").sort_values("recv_time").reset_index(drop=True)
ev_b = pd.DataFrame({"t": book["timestamp"].values, "kind": 1, "i": np.arange(len(book))})
ev_t = pd.DataFrame({"t": trades["recv_time"].values, "kind": 0, "i": np.arange(len(trades))})
events = pd.concat([ev_t, ev_b]).sort_values(["t", "kind"], kind="stable").reset_index(drop=True)
EK, EI, ET = events["kind"].values, events["i"].values, events["t"].values

b_bid, b_ask, b_mid, b_ts = (book[c].values for c in ["best_bid", "best_ask", "mid", "timestamp"])
b_bidq, b_askq = book["bid_quantity"].values, book["ask_quantity"].values
b_imb = (b_bidq - b_askq) / (b_bidq + b_askq)
t_price, t_qty, t_m = trades["price"].values, trades["quantity"].values, trades["m"].values


def tick_down(x): return round(np.floor(x / TICK + 1e-9) * TICK, 2)
def tick_up(x):   return round(np.ceil(x / TICK - 1e-9) * TICK, 2)


def run(half=0.0, eta=0.0, thresh=None, max_inv=None, queue=True):
    cash = inv = 0.0
    mid = imb = None
    bid_px = ask_px = None          # our resting prices (None = no order resting)
    bid_ahead = ask_ahead = None    # size queued ahead of us (None = deeper than the touch)
    fills = []
    for kind, i, t in zip(EK, EI, ET):
        if kind == 1:                                   # book update: (re)post quotes
            mid, imb = b_mid[i], b_imb[i]
            r = mid - eta * inv
            want_bid = tick_down(min(r - half, b_bid[i]))
            want_ask = tick_up(max(r + half, b_ask[i]))
            if bid_px is None or want_bid != bid_px:    # price changed -> back of the queue
                bid_px = want_bid
                bid_ahead = b_bidq[i] if abs(want_bid - b_bid[i]) < EPS else None
            if ask_px is None or want_ask != ask_px:
                ask_px = want_ask
                ask_ahead = b_askq[i] if abs(want_ask - b_ask[i]) < EPS else None
            continue
        if bid_px is None:
            continue

        # gates: inventory cap and imbalance gate. A gated side is cancelled (re-posts at the back later)
        if not ((max_inv is None or inv < max_inv) and (thresh is None or imb > -thresh)):
            bid_px = None
        if not ((max_inv is None or inv > -max_inv) and (thresh is None or imb < thresh)):
            ask_px = None

        p, q = t_price[i], t_qty[i]
        if t_m[i] and bid_px is not None:               # seller hits the bids
            if not queue:
                filled = p <= bid_px + EPS
            elif p < bid_px - EPS:
                filled = True                           # traded THROUGH our price
            elif abs(p - bid_px) <= EPS and bid_ahead is not None:
                bid_ahead -= q                          # trades at our price eat the queue ahead of us
                filled = bid_ahead < 0
            else:
                filled = False
            if filled:
                cash -= SIZE * bid_px; inv += SIZE
                fills.append((t, +1, bid_px, mid))
                bid_px = None                           # order gone; re-post at the back next update
        elif (not t_m[i]) and ask_px is not None:       # buyer lifts the asks
            if not queue:
                filled = p >= ask_px - EPS
            elif p > ask_px + EPS:
                filled = True
            elif abs(p - ask_px) <= EPS and ask_ahead is not None:
                ask_ahead -= q
                filled = ask_ahead < 0
            else:
                filled = False
            if filled:
                cash += SIZE * ask_px; inv -= SIZE
                fills.append((t, -1, ask_px, mid))
                ask_px = None

    f = pd.DataFrame(fills, columns=["t", "side", "px", "mid"])
    equity = cash + inv * mid
    return f, equity, inv


def markout_per_btc(f, h):
    tg = f["t"].values + h
    ok = tg <= b_ts[-1]
    idx = np.searchsorted(b_ts, tg[ok], side="right") - 1
    d = f[ok]
    return (d["side"].values * (b_mid[idx] - d["px"].values)).mean()


print("TABLE 1: quoting AT THE TOUCH (half=0), queue model off vs on (no cap, no gate)")
print(f"{'queue':>6} {'fills':>7} {'markout 1s/BTC':>15}")
for queue in [False, True]:
    f, eq, inv = run(half=0, queue=queue)
    print(f"{str(queue):>6} {len(f):>7} {markout_per_btc(f, 1):>+15.2f}")

print("\nTABLE 2: half-spread sweep with the queue model ON (no cap, no gate)")
print(f"{'half':>6} {'fills':>7} {'markout 1s':>11} {'markout 5s':>11}")
for half in [0, 2, 4, 8, 12, 16]:
    f, eq, inv = run(half=half)
    print(f"{half:>6} {len(f):>7} {markout_per_btc(f, 1):>+11.2f} {markout_per_btc(f, 5):>+11.2f}")

print("\nTABLE 3: touch quoting + imbalance gate + inventory cap 0.01, queue model ON")
print(f"{'T':>5} {'fills':>7} {'markout 1s':>11} {'equity':>9}")
for thresh in [None, 0.3, 0.5, 0.8]:
    f, eq, inv = run(half=0, thresh=thresh, max_inv=0.01)
    mo = markout_per_btc(f, 1) if len(f) else float('nan')
    print(f"{str(thresh):>5} {len(f):>7} {mo:>+11.2f} {eq:>+9.2f}")