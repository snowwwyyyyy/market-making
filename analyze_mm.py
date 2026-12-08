import numpy as np
import pandas as pd

BOOK_FILE = "book_ticker.csv"
TRADES_FILE = "trades_2.csv"

book = pd.read_csv(BOOK_FILE).sort_values(["timestamp", "update_id"]).reset_index(drop=True)
trades = pd.read_csv(TRADES_FILE).sort_values("recv_time").reset_index(drop=True)

# Sanity checks
span_s = book["timestamp"].max() - book["timestamp"].min()
print("book rows:", len(book), "| trades:", len(trades))
print(f"book span: {span_s / 60:.1f} min")
print(f"book updates/s: {len(book) / span_s:.2f} | trades/s: {len(trades) / span_s:.2f}")
print(f"share of trades with m == True: {trades['m'].mean():.3f}")
print(f"median spread: {book['spread'].median():.3f} | share of one-tick updates: {(book['spread'] == 0.01).mean():.4f}")

lat = trades["recv_time"] - trades["trade_time_ms"] / 1000
print("receive latency + clock offset (s):")
print(lat.describe())

# Attach the latest book state to every trade
merged = pd.merge_asof(trades, book, left_on="recv_time", right_on="timestamp",
                       direction="backward", allow_exact_matches=False).dropna(subset=["best_bid"])

# Verify m
sells = merged[merged["m"] == True]
buys = merged[merged["m"] == False]
print(f"m=True : price == best_bid {(sells['price'] == sells['best_bid']).mean():.3f}"
      f" | price == best_ask {(sells['price'] == sells['best_ask']).mean():.3f}")
print(f"m=False: price == best_ask {(buys['price'] == buys['best_ask']).mean():.3f}"
      f" | price == best_bid {(buys['price'] == buys['best_bid']).mean():.3f}")

# Adverse selection (markouts)
merged["sign"] = np.where(merged["m"], -1, 1)    # +1 buyer aggressor, -1 seller aggressor

clean = merged[((merged["m"]) & (merged["price"] == merged["best_bid"])) |
               ((~merged["m"]) & (merged["price"] == merged["best_ask"]))]
print("clean-matched trades:", len(clean), "of", len(merged))

b_ts = book["timestamp"].values
b_mid = book["mid"].values

def markout(df, h):
    target = df["recv_time"].values + h
    ok = target <= b_ts[-1]
    idx = np.searchsorted(b_ts, target[ok], side="right") - 1
    return df["sign"].values[ok] * (b_mid[idx] - df["mid"].values[ok])

for name, df in [("all trades", merged), ("clean-matched", clean)]:
    for h in [0.1, 1, 5]:
        mv = markout(df, h)
        print(f"{name:>14} {h:>4}s: mean {mv.mean():+.3f} | median {np.median(mv):+.3f} | positive {(mv > 0).mean():.3f}")

# Costs
avg_mid = merged["mid"].mean()
med_spread = merged["spread"].median()
print(f"avg mid {avg_mid:.2f} | median spread {med_spread:.4f} | half-spread {med_spread / 2:.4f}")
print(f"0.1% fee: {0.001 * avg_mid:.2f} USDT per BTC per side")
for h in [0.1, 1, 5]:
    mv = markout(clean, h).mean()
    print(f"edge per fill at {h}s (half-spread - clean adverse move, before fees): {med_spread / 2 - mv:+.3f}")

# 6. Spread regime: tight (one tick) vs wide book at the matched update
tight = clean["spread"].round(2) == 0.01
print("\nclean-matched trades by spread at the matched book update:")
for h in [0.1, 1, 5]:
    mt = markout(clean[tight], h)
    mw = markout(clean[~tight], h)
    print(f"{h:>4}s  tight: n={len(mt)} mean {mt.mean():+.2f} median {np.median(mt):+.2f} | "
          f"wide: n={len(mw)} mean {mw.mean():+.2f} median {np.median(mw):+.2f}")