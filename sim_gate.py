import numpy as np, pandas as pd

BOOK_FILE = "book_ticker.csv"
TRADES_FILE = "trades_2.csv"
SIZE = 0.001

book = pd.read_csv(BOOK_FILE).sort_values(["timestamp", "update_id"]).reset_index(drop=True)
trades = pd.read_csv(TRADES_FILE).sort_values("recv_time").reset_index(drop=True)

ev_b = pd.DataFrame({"t": book["timestamp"].values, "kind": 1, "i": np.arange(len(book))})
ev_t = pd.DataFrame({"t": trades["recv_time"].values, "kind": 0, "i": np.arange(len(trades))})
events = pd.concat([ev_t, ev_b]).sort_values(["t", "kind"], kind="stable").reset_index(drop=True)
ev_kind, ev_i = events["kind"].values, events["i"].values

b_bid, b_ask, b_mid = book["best_bid"].values, book["best_ask"].values, book["mid"].values
b_imb = (book["bid_quantity"] - book["ask_quantity"]).values / (book["bid_quantity"] + book["ask_quantity"]).values
t_price, t_m = trades["price"].values, trades["m"].values


def run(max_inv=None, thresh=None, fee_rate=0.0):
    cash, inv = 0.0, 0.0
    my_bid = my_ask = mid = imb = None
    n_buys = n_sells = 0
    edge_sum = fees_total = 0.0

    for kind, i in zip(ev_kind, ev_i):
        if kind == 1:
            my_bid, my_ask, mid, imb = b_bid[i], b_ask[i], b_mid[i], b_imb[i]
            continue
        if my_bid is None:
            continue

        # inventory cap
        can_buy = max_inv is None or inv < max_inv
        can_sell = max_inv is None or inv > -max_inv
        # imbalance gate: ask-heavy -> price tends to fall -> don't leave the bid out;
        #                 bid-heavy -> price tends to rise -> don't leave the ask out
        if thresh is not None:
            can_buy = can_buy and imb > -thresh
            can_sell = can_sell and imb < thresh

        if t_m[i] and t_price[i] <= my_bid and can_buy:
            px = my_bid
            cash -= SIZE * px
            inv += SIZE
            n_buys += 1
            fee = fee_rate * SIZE * px
            cash -= fee
            fees_total += fee
            edge_sum += SIZE * (mid - px)
        elif (not t_m[i]) and t_price[i] >= my_ask and can_sell:
            px = my_ask
            cash += SIZE * px
            inv -= SIZE
            n_sells += 1
            fee = fee_rate * SIZE * px
            cash -= fee
            fees_total += fee
            edge_sum += SIZE * (px - mid)

    equity = cash + inv * mid
    inv_pnl = equity - edge_sum + fees_total
    fills = n_buys + n_sells
    btc = fills * SIZE
    return dict(fills=fills, edge=edge_sum, inventory=inv_pnl, fees=fees_total,
                equity=equity, per_btc=inv_pnl / btc if btc else float("nan"))


print(f"{'MAX_INV':>8} {'T':>5} {'fills':>7} {'edge':>8} {'inventory':>10} {'equity':>9} {'inv/BTC':>8}")
for max_inv, thresh in [(0.01, None), (0.01, 0.3), (0.01, 0.5), (0.01, 0.8), (0.01, 0.95)]:
    r = run(max_inv=max_inv, thresh=thresh, fee_rate=0.0)
    print(f"{max_inv:>8} {str(thresh):>5} {r['fills']:>7} {r['edge']:>+8.2f} {r['inventory']:>+10.2f} "
          f"{r['equity']:>+9.2f} {r['per_btc']:>+8.2f}")