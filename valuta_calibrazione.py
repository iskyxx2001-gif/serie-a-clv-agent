import csv
import math

PATH = "storico_giocate_clv.csv"
brier = []
logloss = []

with open(PATH, "r", newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        esito = (r.get("esito_W_L_V") or "").strip().upper()
        if esito not in ("W", "L"):
            continue
        try:
            p = float(r["prob_modello"])
        except (KeyError, TypeError, ValueError):
            continue
        y = 1.0 if esito == "W" else 0.0
        p = min(max(p, 1e-6), 1.0 - 1e-6)
        brier.append((p - y) ** 2)
        logloss.append(-(y * math.log(p) + (1.0 - y) * math.log(1.0 - p)))

if not brier:
    print("Nessuna giocata chiusa W/L in storico_giocate_clv.csv.")
else:
    print(f"Campione W/L: {len(brier)} | Brier score: {sum(brier)/len(brier):.4f} | Log-loss: {sum(logloss)/len(logloss):.4f}")
