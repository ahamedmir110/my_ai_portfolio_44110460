import pandas as pd
import random
from datetime import datetime, timedelta
import os

os.makedirs("data", exist_ok=True)
random.seed(42)

services = ["auth", "payments", "search", "orders", "notifications"]
start_time = datetime(2026, 12, 7, 10, 0, 0)
rows = []

for i in range(350):
    ts = start_time + timedelta(minutes=random.randint(0, 120))
    service = random.choice(services)

    # Create an artificial spike between 10:30 and 10:45 for 'payments'
    if 30 <= (ts - start_time).seconds // 60 <= 45 and random.random() < 0.7:
        service = "payments"
        level = "ERROR"
        status = random.choice([500, 502, 504])
        resp_ms = random.randint(2500, 5000)
        msg = random.choice([
            f"Database connection timeout for user user{i}@example.com from IP 192.168.1.{random.randint(1,254)}",
            f"Payment gateway 502 Bad Gateway with token tok_live_98a76b54c321 for IP 10.0.0.{random.randint(1,254)}",
            "Deadlock detected in transactions table during checkout"
        ])
    else:
        level = random.choices(["INFO", "WARN", "ERROR"], weights=[75, 15, 10])[0]
        if level == "INFO":
            status = 200
            resp_ms = random.randint(20, 250)
            msg = f"Request processed successfully for client 172.16.0.{random.randint(1,254)}"
        elif level == "WARN":
            status = random.choice([400, 401, 429])
            resp_ms = random.randint(250, 900)
            msg = f"Rate limit warning for account test{i}@domain.org"
        else:
            status = random.choice([500, 503])
            resp_ms = random.randint(1000, 3000)
            msg = f"Unhandled exception in {service} worker using key sk_test_12345abcde"

    rows.append({
        "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
        "service": service,
        "level": level,
        "status_code": status,
        "response_ms": resp_ms,
        "message": msg
    })

df = pd.DataFrame(rows).sort_values("timestamp")
df.to_csv("data/server_logs.csv", index=False)
print("Created data/server_logs.csv with", len(df), "rows.")