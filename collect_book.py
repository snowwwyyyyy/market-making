import json, time, csv, websocket

URL = "wss://stream.binance.com:9443/ws/btcusdt@depth5@100ms"

DURATION = 3600
FLUSH_EVERY = 100

count = 0
f = open("book_1h.csv", "w", newline="")
writer = csv.writer(f)
writer.writerow(["timestamp", "update_id", "best_bid", "bid_quantity",
                 "best_ask", "ask_quantity", "spread", "mid"])

def on_open(ws):
    print("connected")

def on_message(ws, message):
    global count
    recv_time = time.time()
    count += 1
    data = json.loads(message)
    best_bid = float(data["bids"][0][0])
    bid_qty = float(data["bids"][0][1])
    best_ask = float(data["asks"][0][0])
    ask_qty = float(data["asks"][0][1])
    spread = round(best_ask - best_bid, 2)
    mid = (best_bid + best_ask) / 2
    writer.writerow([recv_time, data["lastUpdateId"], best_bid, bid_qty,
                     best_ask, ask_qty, spread, mid])
    if count % FLUSH_EVERY == 0:
        f.flush()
    if count % 3000 == 0:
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