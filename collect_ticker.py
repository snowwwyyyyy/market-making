import json, time, csv, websocket

URL = "wss://stream.binance.com:9443/ws/btcusdt@bookTicker"

DURATION = 1800
FLUSH_EVERY = 1000

count = 0
f = open("book_ticker.csv", "w", newline="")
writer = csv.writer(f)
writer.writerow(["timestamp", "update_id", "best_bid", "bid_quantity",
                 "best_ask", "ask_quantity", "spread", "mid"])

def on_open(ws):
    print("connected")

def on_message(ws, message):
    global count
    recv_time = time.time()
    count += 1
    if count <= 3:
        print(message)
    d = json.loads(message)
    best_bid, bid_qty = float(d["b"]), float(d["B"])
    best_ask, ask_qty = float(d["a"]), float(d["A"])
    writer.writerow([recv_time, d["u"], best_bid, bid_qty, best_ask, ask_qty,
                     round(best_ask - best_bid, 2), (best_bid + best_ask) / 2])
    if count % FLUSH_EVERY == 0:
        f.flush()
    if count % 20000 == 0:
        print(f"{count} rows, {(recv_time - start) / 60:.1f} min elapsed")
    if recv_time - start > DURATION:
        ws.close()

def on_error(ws, error):
    print("error:", error)

def on_close(ws, code, msg):
    print("closed:", code, msg)

start = time.time()
try:
    while time.time() - start < DURATION:
        ws = websocket.WebSocketApp(URL, on_open=on_open, on_message=on_message,
                                    on_error=on_error, on_close=on_close)
        ws.run_forever()
        time.sleep(2)
finally:
    f.close()
    elapsed = time.time() - start
    print(f"{count} messages in {elapsed:.1f}s = {count / elapsed:.1f} per second")