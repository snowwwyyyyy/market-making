import json, time, csv, websocket

URL = "wss://stream.binance.com:9443/ws/btcusdt@aggTrade"
# if blocked, try: wss://data-stream.binance.vision/ws/btcusdt@aggTrade
DURATION = 3600
FLUSH_EVERY = 20

count = 0
f = open("trades_1h.csv", "w", newline="")
writer = csv.writer(f)
writer.writerow(["recv_time", "trade_time_ms", "trade_id", "price", "quantity", "m"])

def on_open(ws):
    print("connected")

def on_message(ws, message):
    global count
    recv_time = time.time()
    count += 1
    if count <= 3:
        print(message)
    d = json.loads(message)
    writer.writerow([recv_time, d["T"], d["a"], float(d["p"]), float(d["q"]), d["m"]])
    if count % FLUSH_EVERY == 0:
        f.flush()
    if count % 1000 == 0:
        print(f"{count} trades, {(recv_time - start) / 60:.1f} min elapsed")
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
    print(f"{count} trades in {elapsed:.1f}s = {count / elapsed:.2f} per second")