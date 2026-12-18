import os
import pandas as pd
from google.colab import files

pd.set_option("display.max_columns", None)
pd.set_option("display.width", 1200)
pd.set_option("display.max_colwidth", 120)

# 1. Tabella completa dei match
if os.path.exists("report_match_completo.csv"):
    df_match = pd.read_csv("report_match_completo.csv")
    print("=== REPORT MATCH COMPLETO ===")
    display(df_match)
else:
    print("[!] report_match_completo.csv non trovato.")

# 2. Tabella operativa singole + doppia
if os.path.exists("report_schedine_dettagliato.csv"):
    df_op = pd.read_csv("report_schedine_dettagliato.csv")
    print("\n=== REPORT OPERATIVO (SINGOLE + DOPPIA) ===")
    display(df_op)

# 3. Analisi storico & CLV medio
if os.path.exists("storico_giocate_clv.csv"):
    df_clv = pd.read_csv("storico_giocate_clv.csv")
    print(f"\n=== STORICO CLV ({len(df_clv)} righe totali) ===")
    display(df_clv.tail(15))

    q_presa = pd.to_numeric(df_clv.get("quota_med"), errors="coerce")
    q_chiusura = pd.to_numeric(df_clv.get("quota_chiusura_clv"), errors="coerce")
    stake = pd.to_numeric(df_clv.get("stake_eur"), errors="coerce")
    pnl = pd.to_numeric(df_clv.get("pnl_eur"), errors="coerce")

    valid_clv = df_clv[q_presa.notna() & q_chiusura.notna() & (q_chiusura > 1.0)].copy()
    if not valid_clv.empty:
        # CLV % classico su quota decimale: (quota_presa / quota_chiusura - 1) * 100
        clv_pct = (q_presa.loc[valid_clv.index] / q_chiusura.loc[valid_clv.index] - 1.0) * 100.0
        beat_rate = (clv_pct > 0).mean() * 100.0
        print(f"CLV medio ({len(valid_clv)} giocate chiuse): {clv_pct.mean():+.2f}% | Battuta chiusura: {beat_rate:.1f}%")
    else:
        print("CLV medio: n/d (compila 'quota_chiusura_clv' a fine turno per calcolarlo).")

    valid_pnl = df_clv[stake.notna() & (stake > 0) & pnl.notna()]
    if not valid_pnl.empty:
        tot_stake = stake.loc[valid_pnl.index].sum()
        tot_pnl = pnl.loc[valid_pnl.index].sum()
        roi_pct = (tot_pnl / tot_stake) * 100.0
        esiti = df_clv.loc[valid_pnl.index, "esito_W_L_V"].astype(str).str.upper().str.strip()
        wl = esiti[esiti.isin(["W", "L"])]
        win_rate = (wl == "W").mean() * 100.0 if len(wl) else float("nan")
        wr_txt = f"{win_rate:.1f}%" if len(wl) else "n/d"
        print(f"P&L totale: €{tot_pnl:+.2f} su €{tot_stake:.2f} | ROI: {roi_pct:+.2f}% | Win Rate (W/L): {wr_txt}")
    else:
        print("ROI / P&L: n/d (compila 'esito_W_L_V' e 'pnl_eur' dopo i match).")
else:
    print("[!] storico_giocate_clv.csv non trovato.")

# 4. Download opzionale (decommenta se vuoi scaricare i CSV)
# for fname in ("report_match_completo.csv", "report_schedine_dettagliato.csv", "storico_giocate_clv.csv"):
#     if os.path.exists(fname):
#         files.download(fname)
