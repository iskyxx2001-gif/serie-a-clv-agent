import os
import pandas as pd

CSV_STORICO_CLV = "storico_giocate_clv.csv"


def valuta_candidato(df_chiuso: pd.DataFrame, min_edge_mkt: float = 0.08, max_quota: float = 4.50):
    sub = df_chiuso.copy()
    sub["quota_med"] = pd.to_numeric(sub["quota_med"], errors="coerce")
    sub["quota_chiusura_clv"] = pd.to_numeric(sub["quota_chiusura_clv"], errors="coerce")
    sub["edge_mkt"] = pd.to_numeric(sub["edge_mkt"], errors="coerce")

    mask = (sub["quota_med"] <= max_quota) & (
        sub["edge_mkt"].isna() | (sub["edge_mkt"] >= min_edge_mkt)
    )
    s = sub[mask].dropna(subset=["quota_med", "quota_chiusura_clv"])
    if len(s) < 30:
        return None  # campione troppo piccolo per promuovere modifiche

    clv = (s["quota_med"] / s["quota_chiusura_clv"] - 1.0).mean()
    pnl = pd.to_numeric(s["pnl_eur"], errors="coerce").fillna(0.0).sum()
    stake = pd.to_numeric(s["stake_eur"], errors="coerce").fillna(0.0).sum()
    roi = (pnl / stake) if stake > 0 else 0.0
    return {"n": len(s), "clv": clv, "roi": roi}


def main() -> None:
    if not os.path.exists(CSV_STORICO_CLV):
        print(f"[!] {CSV_STORICO_CLV} non trovato: salto tuning.")
        return

    df_clv = pd.read_csv(CSV_STORICO_CLV)
    print(f"Righe totali in storico: {len(df_clv)}")

    if "quota_piazzata" in df_clv.columns:
        q_presa = pd.to_numeric(df_clv["quota_piazzata"], errors="coerce").fillna(
            pd.to_numeric(df_clv.get("quota_med"), errors="coerce")
        )
    else:
        q_presa = pd.to_numeric(df_clv.get("quota_med"), errors="coerce")

    q_chiusura = pd.to_numeric(df_clv.get("quota_chiusura_clv"), errors="coerce")
    stake = pd.to_numeric(df_clv.get("stake_eur"), errors="coerce")
    pnl = pd.to_numeric(df_clv.get("pnl_eur"), errors="coerce")

    mask_clv = q_presa.notna() & (q_presa > 1.0) & q_chiusura.notna() & (q_chiusura > 1.0)
    if mask_clv.any():
        clv_pct = (q_presa[mask_clv] / q_chiusura[mask_clv] - 1.0) * 100.0
        beat_rate = (clv_pct > 0).mean() * 100.0
        print(f"CLV medio ({mask_clv.sum()} giocate): {clv_pct.mean():+.2f}% | Battuta chiusura: {beat_rate:.1f}%")
    else:
        print("CLV medio: n/d (compila 'quota_chiusura_clv').")

    mask_pnl = stake.notna() & (stake > 0) & pnl.notna()
    if mask_pnl.any():
        tot_stake = stake[mask_pnl].sum()
        tot_pnl = pnl[mask_pnl].sum()
        roi_pct = (tot_pnl / tot_stake) * 100.0
        esiti = df_clv.loc[mask_pnl, "esito_W_L_V"].astype(str).str.strip().str.upper()
        wl = esiti[esiti.isin(["W", "L"])]
        win_rate_txt = f"{(wl == 'W').mean() * 100.0:.1f}% ({(wl == 'W').sum()}/{len(wl)})" if len(wl) else "n/d"
        print(f"P&L totale: EUR {tot_pnl:+.2f} su EUR {tot_stake:.2f} | ROI: {roi_pct:+.2f}% | Win Rate (W/L): {win_rate_txt}")
    else:
        print("ROI / P&L: n/d (compila 'esito_W_L_V' e 'pnl_eur').")

    cand = valuta_candidato(df_clv)
    if cand is None:
        print("Shadow tuning: campione < 30 giocate chiuse con CLV, nessuna modifica candidata.")
    else:
        print(f"Shadow tuning (n={cand['n']}): CLV={cand['clv']*100:+.2f}%, ROI={cand['roi']*100:+.2f}%")

    print(df_clv.tail(15).to_string(index=False))


if __name__ == "__main__":
    main()
