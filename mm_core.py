"""Shared engine: load a recording and replay it with a simple market-making simulator."""
import numpy as np
import pandas as pd

SIZE, TICK, EPS = 0.001, 0.01, 1e-9


def tick_down(x):
    return round(np.floor(x / TICK + 1e-9) * TICK, 2)


def tick_up(x):
    return round(np.ceil(x / TICK - 1e-9) * TICK, 2)


class Market:
    """One recording: book_ticker.csv + trades_2.csv in data_dir."""

    def __init__(self, data_dir="."):
        book = pd.read_csv(f"{data_dir}/book_ticker.csv").sort_values(["timestamp", "update_id"]).reset_index(drop=True)
        trades = pd.read_csv(f"{data_dir}/trades_2.csv").sort_values("recv_time").reset_index(drop=True)
        ev_b = pd.DataFrame({"t": book["timestamp"].values, "kind": 1, "i": np.arange(len(book))})
        ev_t = pd.DataFrame({"t": trades["recv_time"].values, "kind": 0, "i": np.arange(len(trades))})
        ev = pd.concat([ev_t, ev_b]).sort_values(["t", "kind"], kind="stable").reset_index(drop=True)
        self.EK, self.EI, self.ET = ev["kind"].values, ev["i"].values, ev["t"].values
        self.dur = self.ET[-1] - self.ET[0]
        self.b_bid, self.b_ask, self.b_mid, self.b_ts = (book[c].values for c in ["best_bid", "best_ask", "mid", "timestamp"])
        self.b_bidq, self.b_askq = book["bid_quantity"].values, book["ask_quantity"].values
        self.b_imb = (self.b_bidq - self.b_askq) / (self.b_bidq + self.b_askq)
        self.t_price, self.t_qty, self.t_m = trades["price"].values, trades["quantity"].values, trades["m"].values

    def run(self, half=0.0, eta=0.0, thresh=None, max_inv=None, queue=True, tight_only=False, t0=None, t1=None):
        """Replay the recording. Returns (fills DataFrame, final equity, final inventory).

        half   : quote distance from the (skewed) mid, USDT; quotes are never more aggressive than the touch
        eta    : inventory skew, USDT of mid shift per BTC of inventory
        thresh : imbalance gate (None = off)
        max_inv: inventory cap in BTC (None = off)
        queue  : True = queue-position fill model, False = fill whenever a trade crosses the quote
        tight_only : True = only consider tight spread trades, False = consider all trades
        t0, t1 : only count fills inside this time window
        """
        EK, EI, ET = self.EK, self.EI, self.ET
        b_bid, b_ask, b_mid = self.b_bid, self.b_ask, self.b_mid
        b_bidq, b_askq, b_imb = self.b_bidq, self.b_askq, self.b_imb
        t_price, t_qty, t_m = self.t_price, self.t_qty, self.t_m

        cash = inv = 0.0
        mid = imb = None
        bid_px = ask_px = None          # our resting prices (None = no order resting)
        bid_ahead = ask_ahead = None    # size queued ahead of us (None = deeper than the touch)
        fills = []
        for kind, i, t in zip(EK, EI, ET):
            if t1 is not None and t > t1:
                break
            if kind == 1:                                   # book update: (re)post quotes
                mid, imb = b_mid[i], b_imb[i]
                if tight_only and (b_ask[i] - b_bid[i]) > TICK + EPS:
                    bid_px = ask_px = None                  # stand aside while the book is wide
                    continue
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
            if bid_px is None or (t0 is not None and t < t0):
                continue

            # gates: inventory cap and imbalance gate; a gated side is cancelled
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
                    bid_ahead -= q
                    filled = bid_ahead < 0
                else:
                    filled = False
                if filled:
                    cash -= SIZE * bid_px
                    inv += SIZE
                    fills.append((t, +1, bid_px, mid))
                    bid_px = None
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
                    cash += SIZE * ask_px
                    inv -= SIZE
                    fills.append((t, -1, ask_px, mid))
                    ask_px = None

        f = pd.DataFrame(fills, columns=["t", "side", "px", "mid"])
        return f, cash + inv * mid, inv

    def markouts(self, f, h):
        """Per-fill PnL per BTC if each fill were closed at the mid h seconds later (includes the edge).
        Returns (fill times, markouts) for fills that have h seconds of data after them."""
        tg = f["t"].values + h
        ok = tg <= self.b_ts[-1]
        idx = np.searchsorted(self.b_ts, tg[ok], side="right") - 1
        d = f[ok]
        return d["t"].values, d["side"].values * (self.b_mid[idx] - d["px"].values)