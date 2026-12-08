import numpy as np
import pandas as pd

BOOK_FILE = "book_ticker.csv"
TRADES_FILE = "trades_2.csv"
SIZE = 0.001        # BTC per quote

book = pd.read_csv(BOOK_FILE).sort_values(["timestamp", "update_id"]).reset_index(drop=True)
trades = pd.read_csv(TRADES_FILE).sort_values("recv_time").reset_index(drop=True)

ev_b = pd.DataFrame({"t": book["timestamp"].values, "kind": 1, "i": np.arange(len(book))})
ev_t = pd.DataFrame({"t": trades["recv_time"].values, "kind": 0, "i": np.arange(len(trades))})
events = pd.concat([ev_t, ev_b]).sort_values(["t", "kind"], kind="stable").reset_index(drop=True)

b_bid, b_ask, b_mid = book["best_bid"].values, book["best_ask"].values, book["mid"].values
t_price, t_m = trades["price"].values, trades["m"].values
kinds = events["kind"].values
idxs = events["i"].values


def run_backtest(fee_rate, max_inv):
    cash, inv = 0.0, 0.0
    my_bid = my_ask = mid = None
    n_buys = n_sells = 0
    edge_sum = 0.0
    fees_total = 0.0

    for kind, i in zip(kinds, idxs):
        if kind == 1:
            my_bid = b_bid[i]
            my_ask = b_ask[i]
            mid = b_mid[i]
        else:
            if my_bid is None:
                continue

            if max_inv is None:
                can_buy = True
                can_sell = True
            else:
                can_buy = (inv + SIZE) <= max_inv + 1e-9
                can_sell = (inv - SIZE) >= -max_inv - 1e-9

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
    inventory_pnl = equity - edge_sum + fees_total
    print(f"MAX_INV={str(max_inv):<4} | FEE={fee_rate:<6} -> buys {n_buys} | sells {n_sells} | final inv {round(inv, 4):+.4f}")
    print(f"   equity {equity:+.2f} = edge {edge_sum:+.2f} + inventory {inventory_pnl:+.2f} - fees {fees_total:.2f}\n")


for max_inv in [None, 0.01]:
    for fee_rate in [0.0, 0.0002, 0.001]:
        run_backtest(fee_rate, max_inv)