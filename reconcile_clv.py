import os
import re
import unicodedata
import pandas as pd
import requests


def _get_secret(name: str) -> str:
    try:
        from google.colab import userdata
        v = userdata.get(name)
        if v and not os.getenv(name):
            os.environ[name] = v.strip()
    except Exception:
        pass
    return (os.getenv(name) or "").strip()


FOOTBALL_DATA_KEY = _get_secret("FOOTBALL_DATA_KEY")
if not FOOTBALL_DATA_KEY:
    raise RuntimeError("Manca FOOTBALL_DATA_KEY nei Secrets di GitHub Actions o in os.environ.")

CSV_STORICO_CLV = "storico_giocate_clv.csv"
CAMPIONATO = "SA"

ALIAS = {
    "internazionale": "FC Internazionale Milano",
    "inter": "FC Internazionale Milano",
    "inter milan": "FC Internazionale Milano",
    "fc internazionale": "FC Internazionale Milano",
    "fc internazionale milano": "FC Internazionale Milano",
    "ac milan": "AC Milan",
    "milan": "AC Milan",
    "juventus": "Juventus FC",
    "as roma": "AS Roma",
    "roma": "AS Roma",
    "ss lazio": "SS Lazio",
    "lazio": "SS Lazio",
    "ssc napoli": "SSC Napoli",
    "napoli": "SSC Napoli",
    "atalanta": "Atalanta BC",
    "atalanta bc": "Atalanta BC",
    "acf fiorentina": "ACF Fiorentina",
    "fiorentina": "ACF Fiorentina",
    "bologna": "Bologna FC 1909",
    "bologna fc 1909": "Bologna FC 1909",
    "torino": "Torino FC",
    "cagliari": "Cagliari Calcio",
    "genoa": "Genoa CFC",
    "udinese": "Udinese Calcio",
    "parma": "Parma Calcio 1913",
    "sassuolo": "US Sassuolo Calcio",
    "lecce": "US Lecce",
    "frosinone": "Frosinone Calcio",
    "venezia": "Venezia FC",
    "monza": "AC Monza",
    "como": "Como 1907",
}


def strip_accents(s: str) -> str:
    normed = unicodedata.normalize("NFKD", s or "")
    return "".join(ch for ch in normed if not unicodedata.combining(ch))


def norm(s: str) -> str:
    cleaned = re.sub(r"\s+", " ", strip_accents((s or "").strip().lower()))
    return ALIAS.get(cleaned, s.strip() if s else "")


def valuta_esito(mercato: str, gc: int, gf: int) -> str:
    m = (mercato or "").strip().lower()
    if m.startswith("1"):
        return "W" if gc > gf else "L"
    if m.startswith("2"):
        return "W" if gf > gc else "L"
    if m.startswith("x"):
        return "W" if gc == gf else "L"
    if "over 2.5" in m:
        return "W" if (gc + gf) >= 3 else "L"
    if "under 2.5" in m:
        return "W" if (gc + gf) <= 2 else "L"
    if "goal" in m or "btts" in m:
        return "W" if (gc >= 1 and gf >= 1) else "L"
    if "no goal" in m:
        return "W" if (gc == 0 or gf == 0) else "L"
    return ""


def main() -> None:
    if not os.path.exists(CSV_STORICO_CLV):
        print(f"[!] {CSV_STORICO_CLV} non trovato: salto riconciliazione.")
        return

    resp = requests.get(
        f"https://api.football-data.org/v4/competitions/{CAMPIONATO}/matches",
        headers={"X-Auth-Token": FOOTBALL_DATA_KEY},
        params={"status": "FINISHED"},
        timeout=25,
    )
    resp.raise_for_status()
    matches = resp.json().get("matches", [])

    risultati = {}
    for m in matches:
        ft = (m.get("score") or {}).get("fullTime") or {}
        gc, gf = ft.get("home"), ft.get("away")
        if gc is None or gf is None:
            continue
        c = norm((m.get("homeTeam") or {}).get("name", ""))
        t = norm((m.get("awayTeam") or {}).get("name", ""))
        utc_day = (m.get("utcDate") or "")[:10]
        risultati[(c, t, utc_day)] = (int(gc), int(gf))
        risultati.setdefault((c, t, ""), (int(gc), int(gf)))

    df = pd.read_csv(CSV_STORICO_CLV, dtype={"esito_W_L_V": "object"})
    if df.empty:
        print("[!] Storico vuoto: nessuna riga da riconciliare.")
        return

    aggiornate = 0
    for idx, row in df.iterrows():
        raw_esito = row.get("esito_W_L_V")
        esito_attuale = "" if pd.isna(raw_esito) else str(raw_esito).strip().upper()
        pnl_attuale = pd.to_numeric(row.get("pnl_eur"), errors="coerce")
        if esito_attuale in ("W", "L", "V") and pd.notna(pnl_attuale):
            continue

        match_str = "" if pd.isna(row.get("match")) else str(row.get("match"))
        if " vs " not in match_str:
            continue
        c_raw, t_raw = match_str.split(" vs ", 1)
        c, t = norm(c_raw), norm(t_raw)
        data_day = "" if pd.isna(row.get("data_match")) else str(row.get("data_match"))[:10]

        res = risultati.get((c, t, data_day)) or risultati.get((c, t, ""))
        if not res:
            continue

        gc, gf = res
        mercato_str = "" if pd.isna(row.get("mercato")) else str(row.get("mercato"))
        esito = valuta_esito(mercato_str, gc, gf)
        if not esito:
            continue

        quota = pd.to_numeric(row.get("quota_med"), errors="coerce")
        stake = pd.to_numeric(row.get("stake_eur"), errors="coerce")
        if pd.isna(quota) or pd.isna(stake):
            continue

        if esito == "W":
            pnl = round(float(stake) * (float(quota) - 1.0), 2)
        elif esito == "L":
            pnl = round(-float(stake), 2)
        else:
            pnl = 0.0

        df.at[idx, "esito_W_L_V"] = esito
        df.at[idx, "pnl_eur"] = pnl
        aggiornate += 1

    df.to_csv(CSV_STORICO_CLV, index=False)
    print(f"Riconciliazione completata | Righe aggiornate: {aggiornate}")
    print(df.tail(15).to_string(index=False))


if __name__ == "__main__":
    main()
