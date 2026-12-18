import csv
import itertools
import math
import os
import re
import statistics
import time
import unicodedata
from datetime import datetime, timedelta, timezone
import requests

print("1. Avvio pipeline Serie A (v2 - Singole, CLV & Risk Control)...")

try:
    from google.colab import userdata
    for k in ("FOOTBALL_DATA_KEY", "ODDS_API_KEY"):
        v = userdata.get(k)
        if v and not os.getenv(k):
            os.environ[k] = v
except Exception:
    pass

FOOTBALL_DATA_KEY = os.getenv("FOOTBALL_DATA_KEY", "")
ODDS_API_KEY = os.getenv("ODDS_API_KEY", "")

if not FOOTBALL_DATA_KEY:
    raise RuntimeError("Manca FOOTBALL_DATA_KEY: impostala nei Secrets di Colab o in os.environ.")

# --- CONFIGURAZIONE ---
CAMPIONATO = "SA"
SPORT_KEY_ODDS = "soccer_italy_serie_a"
ULTIME_N = 6
FATTORE_CAMPO = 1.10
RHO_DIXON_COLES = -0.06
SHRINK_K = 6.0                    # più shrinkage = meno bias sulle sfavorite
GIORNI_AVANTI = 7

MARGINE_MINIMO = 0.08             # soglia EV minima (8%)
MIN_EDGE_MKT = 0.08               # edge minimo vs fair H2H del mercato (8%)
RICHIEDI_EDGE_MKT_SEMPRE = False  # True = scarta anche Over/Under se edge_mkt è n/d
MAX_QUOTA_GIOCA = 4.50
MAX_EDGE_MKT_ACCETTABILE = 0.15
USARE_MEDIANA_QUOTE = True

# --- GESTIONE BANKROLL (PRUDENTE) ---
BANKROLL_VIRTUALE = 100.0
USA_FLAT_STAKE = True             # True = flat prudente (consigliato), False = Kelly frazionato
FLAT_STAKE_PCT = 0.015            # 1.5% del bankroll su singola
DOPPIA_STAKE_FACTOR = 0.50        # doppia al 50% dello stake base (solo se abilitata)
KELLY_FRACTION = 0.10             # 1/10 di Kelly (se USA_FLAT_STAKE=False)
CAP_STAKE_PCT = 0.025             # max 2.5% del bankroll

INCLUDI_DOPPIA_OPERATIVA = True
MOSTRA_MULTIPLA_TRACKING = True   # stampa tripla/4x solo come tracciamento (non nel CSV operativo)

MAX_GOL_POISSON = 6
CSV_OPERATIVO = "report_schedine_dettagliato.csv"
CSV_MATCH = "report_match_completo.csv"
CSV_STORICO_CLV = "storico_giocate_clv.csv"
PENALITA_SQUADRE = {}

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


def req_api(url, headers=None, params=None, tag="API"):
    headers = headers or {}
    for _ in range(3):
        r = requests.get(url, headers=headers, params=params, timeout=25)
        rem = r.headers.get("X-Requests-Available-Minute")
        rst = r.headers.get("X-Request-Counter-Reset")
        o_rem = r.headers.get("x-requests-remaining")
        o_used = r.headers.get("x-requests-used")
        if o_rem is not None or o_used is not None:
            print(f"[{tag}] Crediti usati: {o_used or '?'} | Residui: {o_rem or '?'}")
        if r.status_code == 429:
            att = int(rst) + 1 if (rst and rst.isdigit()) else 60
            print(f"[{tag}] 429 rate limit: attendo {att}s...")
            time.sleep(att)
            continue
        if r.status_code != 200:
            print(f"[{tag}] HTTP {r.status_code}: {r.text[:250]}")
            r.raise_for_status()
        if rem and rem.isdigit() and int(rem) == 0:
            att = int(rst) + 1 if (rst and rst.isdigit()) else 60
            time.sleep(att)
        return r.json()
    raise RuntimeError(f"Limite richieste raggiunto su {tag}.")


def fetch_odds(api_key):
    if not api_key:
        return {}, set(), set()
    try:
        evs = req_api(
            f"https://api.the-odds-api.com/v4/sports/{SPORT_KEY_ODDS}/odds",
            headers={},
            params={"apiKey": api_key, "regions": "eu", "markets": "h2h,totals", "oddsFormat": "decimal"},
            tag="OddsAPI",
        )
    except Exception as e:
        print("[!] OddsAPI errore:", e)
        return {}, set(), set()

    raccolta = {}
    raw_pairs = set()
    mercati_visti = set()

    for ev in evs or []:
        rc, rt = ev.get("home_team", ""), ev.get("away_team", "")
        raw_pairs.add((rc, rt))
        c, t = norm(rc), norm(rt)
        bucket = raccolta.setdefault((c, t), {})

        for bm in ev.get("bookmakers", []):
            bm_title = bm.get("title") or bm.get("key") or "book"
            for mkt in bm.get("markets", []):
                k = mkt.get("key")
                mercati_visti.add(k)
                if k not in ("h2h", "totals"):
                    continue
                for o in mkt.get("outcomes", []):
                    p = o.get("price")
                    if not isinstance(p, (int, float)) or p <= 1.0:
                        continue
                    price = float(p)
                    n = norm(o.get("name", ""))
                    lbl = None
                    if k == "h2h":
                        lbl = "1 (Casa)" if n == c else ("2 (Trasferta)" if n == t else "X (Pareggio)")
                    elif k == "totals" and o.get("point") == 2.5 and o.get("name") in ("Over", "Under"):
                        lbl = f"{o['name']} 2.5"
                    if lbl:
                        bucket.setdefault(lbl, []).append((price, bm_title))

    mappa = {}
    for key_match, mkts in raccolta.items():
        mappa[key_match] = {}
        for lbl, pairs in mkts.items():
            best_price, best_book = max(pairs, key=lambda item: item[0])
            if USARE_MEDIANA_QUOTE:
                med_price = statistics.median(p for p, _ in pairs)
                closest_book = min(pairs, key=lambda item: abs(item[0] - med_price))[1]
                mappa[key_match][lbl] = (float(med_price), f"{closest_book} [med]", float(best_price), best_book)
            else:
                mappa[key_match][lbl] = (float(best_price), best_book, float(best_price), best_book)

    return mappa, raw_pairs, mercati_visti


def league_avg_goals(hist):
    if not hist:
        return 1.30
    tot = sum(p["gc"] + p["gf"] for p in hist)
    return max(0.8, min(2.0, tot / (2.0 * len(hist))))


def form_weighted(sq, hist, avg_goal):
    rec = [p for p in hist if p["c"] == sq or p["t"] == sq][-ULTIME_N:]
    n = len(rec)
    if n == 0:
        return avg_goal, avg_goal, 0
    w_sum = f_sum = s_sum = 0.0
    for i, p in enumerate(rec, 1):
        gf_sq, ga_sq = (p["gc"], p["gf"]) if p["c"] == sq else (p["gf"], p["gc"])
        f_sum += gf_sq * i
        s_sum += ga_sq * i
        w_sum += i
    raw_f = f_sum / w_sum
    raw_s = s_sum / w_sum
    alpha = n / (n + SHRINK_K)
    return (
        alpha * raw_f + (1 - alpha) * avg_goal,
        alpha * raw_s + (1 - alpha) * avg_goal,
        n,
    )


def pois(k, lam):
    return (math.exp(-lam) * (lam ** k)) / math.factorial(k)


def dixon_coles_tau(gc, gf, lam_c, lam_t, rho):
    if gc == 0 and gf == 0:
        return max(0.0, 1.0 - lam_c * lam_t * rho)
    if gc == 0 and gf == 1:
        return max(0.0, 1.0 + lam_c * rho)
    if gc == 1 and gf == 0:
        return max(0.0, 1.0 + lam_t * rho)
    if gc == 1 and gf == 1:
        return max(0.0, 1.0 - rho)
    return 1.0


def stima_match(c, t, hist, avg_goal):
    fc, sc, nc = form_weighted(c, hist, avg_goal)
    ft, st, nt = form_weighted(t, hist, avg_goal)
    lam_c = max(((fc + st) / 2.0) * FATTORE_CAMPO * PENALITA_SQUADRE.get(c, 1.0), 0.15)
    lam_t = max((((ft + sc) / 2.0) / math.sqrt(FATTORE_CAMPO)) * PENALITA_SQUADRE.get(t, 1.0), 0.15)

    p1 = pX = p2 = po = pb = 0.0
    for gc in range(MAX_GOL_POISSON + 1):
        for gf in range(MAX_GOL_POISSON + 1):
            tau = dixon_coles_tau(gc, gf, lam_c, lam_t, RHO_DIXON_COLES)
            p = pois(gc, lam_c) * pois(gf, lam_t) * tau
            if gc > gf:
                p1 += p
            elif gc == gf:
                pX += p
            else:
                p2 += p
            if gc + gf >= 3:
                po += p
            if gc >= 1 and gf >= 1:
                pb += p

    tot = p1 + pX + p2
    probs = {
        "1 (Casa)": p1 / tot,
        "X (Pareggio)": pX / tot,
        "2 (Trasferta)": p2 / tot,
        "Over 2.5": po / tot,
        "Under 2.5": 1.0 - (po / tot),
        "Goal (BTTS)": pb / tot,
        "No Goal": 1.0 - (pb / tot),
    }
    best_mkt, best_prob = max(probs.items(), key=lambda x: x[1])
    return {"probs": probs, "best_mkt": best_mkt, "best_prob": best_prob, "lam_c": lam_c, "lam_t": lam_t}


def fair_probs_h2h(mq):
    keys = ("1 (Casa)", "X (Pareggio)", "2 (Trasferta)")
    if not all(k in mq for k in keys):
        return {}
    inv = {k: 1.0 / mq[k][0] for k in keys}
    overround = sum(inv.values())
    return {k: v / overround for k, v in inv.items()}


def calcola_stake_combo(prob_tot, quota_tot, is_combo=False):
    if quota_tot <= 1.0:
        return 0.0, 0.0
    if USA_FLAT_STAKE:
        pct = FLAT_STAKE_PCT * (DOPPIA_STAKE_FACTOR if is_combo else 1.0)
        return round(pct * 100, 2), round(BANKROLL_VIRTUALE * pct, 2)
    kelly = (prob_tot * quota_tot - 1.0) / (quota_tot - 1.0)
    kelly_adj = max(0.0, min(kelly * KELLY_FRACTION, CAP_STAKE_PCT))
    if is_combo:
        kelly_adj *= DOPPIA_STAKE_FACTOR
    return round(kelly_adj * 100, 2), round(BANKROLL_VIRTUALE * kelly_adj, 2)


def registra_schedina(titolo, badge, combo, rows_out, is_combo=False, save_csv=True):
    quota_tot = 1.0
    prob_tot = 1.0
    for x in combo:
        quota_tot *= x["qr"]
        prob_tot *= x["prob"]
    ev_tot = prob_tot * quota_tot - 1.0
    stake_pct, stake = calcola_stake_combo(prob_tot, quota_tot, is_combo=is_combo)
    ritorno = round(stake * quota_tot, 2)

    print("\n" + "=" * 78)
    print(f"  {titolo}  [{badge}]")
    print("=" * 78)
    for i, x in enumerate(combo, 1):
        m = x["m"]
        edge_txt = f" | EdgeMkt {x['edge_mkt']*100:+.1f}%" if x["edge_mkt"] is not None else ""
        print(
            f"  {i}. {m['d']} | {m['c']} vs {m['t']} -> {x['mkt']} "
            f"@{x['qr']:.2f} ({x['book']}, max {x['q_max']:.2f} {x['book_max']}) | "
            f"Model {x['prob']*100:.1f}% | EV {x['ev']*100:+.1f}%{edge_txt}"
        )
    print("-" * 78)
    print(
        f"  Quota Tot: {quota_tot:.2f} | Prob Modello: {prob_tot*100:.1f}% | "
        f"EV: {ev_tot*100:+.1f}% | Stake%: {stake_pct:.2f}% | Stake: €{stake:.2f} -> Pot. €{ritorno:.2f}"
    )

    if save_csv:
        rows_out.append({
            "tipo": titolo,
            "badge": badge,
            "n_eventi": len(combo),
            "eventi": " ; ".join(
                f"{x['m']['c']} vs {x['m']['t']} [{x['mkt']} @{x['qr']:.2f} {x['book']}]" for x in combo
            ),
            "prob_stimata": round(prob_tot, 4),
            "quota_tot": round(quota_tot, 2),
            "ev": round(ev_tot, 4),
            "stake_pct": stake_pct,
            "stake_eur": stake,
            "potenziale_eur": ritorno,
        })


# --- FETCH ---
dati = req_api(
    f"https://api.football-data.org/v4/competitions/{CAMPIONATO}/matches",
    headers={"X-Auth-Token": FOOTBALL_DATA_KEY},
    tag="FootballData",
)
quotes, odds_raw_pairs, mercati_visti = fetch_odds(ODDS_API_KEY)

now = datetime.now(timezone.utc)
hist, fut = [], []
for m in dati.get("matches", []):
    c, t, utc = norm(m["homeTeam"]["name"]), norm(m["awayTeam"]["name"]), m.get("utcDate", "")
    st = m.get("status")
    if st == "FINISHED":
        ft = m.get("score", {}).get("fullTime", {})
        if ft.get("home") is not None and ft.get("away") is not None:
            hist.append({"d": utc, "c": c, "t": t, "gc": ft["home"], "gf": ft["away"]})
    elif st in ("SCHEDULED", "TIMED", "POSTPONED"):
        fut.append({"d": utc[:16].replace("T", " "), "utc": utc, "c": c, "t": t})

hist.sort(key=lambda x: x["d"])
fut.sort(key=lambda x: x["utc"])
avg_goal = league_avg_goals(hist)
lim = now + timedelta(days=GIORNI_AVANTI)

prossime = [
    m for m in fut
    if m["utc"] and (now - timedelta(hours=2) <= datetime.fromisoformat(m["utc"].replace("Z", "+00:00")) <= lim)
] or fut[:10]

print(f"Finestra: {len(prossime)} gare | Storico: {len(hist)} gare | Media gol/squadra: {avg_goal:.2f}")

# --- ANALISI MATCH ---
analisi = []
match_rows = []

for m in prossime:
    st_res = stima_match(m["c"], m["t"], hist, avg_goal)
    probs = st_res["probs"]
    mq = quotes.get((m["c"], m["t"]), {})
    fair_h2h = fair_probs_h2h(mq)

    best_mkt = st_res["best_mkt"]
    best_prob = probs[best_mkt]
    q_info = mq.get(best_mkt)

    scelto_mkt, scelto_prob, q_tuple = best_mkt, best_prob, q_info
    if q_tuple is None:
        quotati_qui = [(k, probs[k], mq[k]) for k in mq if k in probs]
        if quotati_qui:
            scelto_mkt, scelto_prob, q_tuple = max(quotati_qui, key=lambda item: item[1] * item[2][0])

    if q_tuple is None:
        continue

    qr, book, q_max, book_max = q_tuple
    qg = 1.0 / max(scelto_prob, 1e-6)
    qm = qg * (1.0 + MARGINE_MINIMO)
    ev = scelto_prob * qr - 1.0
    edge_mkt = (scelto_prob - fair_h2h[scelto_mkt]) if scelto_mkt in fair_h2h else None

    anomalia = (qr > MAX_QUOTA_GIOCA) or (
        edge_mkt is not None and abs(edge_mkt) > MAX_EDGE_MKT_ACCETTABILE
    )
    ok_edge_mkt = (
        (edge_mkt >= MIN_EDGE_MKT)
        if (RICHIEDI_EDGE_MKT_SEMPRE or edge_mkt is not None)
        else True
    )
    if RICHIEDI_EDGE_MKT_SEMPRE and edge_mkt is None:
        ok_edge_mkt = False

    gioca = (not anomalia) and ok_edge_mkt and (qr >= qm and ev >= MARGINE_MINIMO)
    verdetto = "ANOMALIA" if anomalia else ("GIOCA" if gioca else ("NO_EDGE_MKT" if (not ok_edge_mkt and ev >= MARGINE_MINIMO) else "SALTA"))

    item = {
        "m": m, "mkt": scelto_mkt, "prob": scelto_prob, "qr": qr, "book": book,
        "q_max": q_max, "book_max": book_max, "qg": qg, "qm": qm, "ev": ev,
        "edge_mkt": edge_mkt, "anomalia": anomalia, "gioca": gioca, "verdetto": verdetto,
        "lam": (st_res["lam_c"], st_res["lam_t"]),
    }
    analisi.append(item)

    match_rows.append({
        "data_utc": m["d"],
        "casa": m["c"],
        "trasferta": m["t"],
        "mercato": scelto_mkt,
        "prob_modello": round(scelto_prob, 4),
        "quota_min": round(qm, 2),
        "quota_med": round(qr, 2),
        "book_med": book,
        "quota_max": round(q_max, 2),
        "book_max": book_max,
        "ev": round(ev, 4),
        "edge_mkt": round(edge_mkt, 4) if edge_mkt is not None else "",
        "xg_casa": round(st_res["lam_c"], 2),
        "xg_trasf": round(st_res["lam_t"], 2),
        "verdetto": verdetto,
    })

print("\n=== TABELLA MATCH (ORDINATA PER EV) ===")
for r in sorted(analisi, key=lambda x: x["ev"], reverse=True):
    edge_s = f"{r['edge_mkt']*100:+.1f}%" if r["edge_mkt"] is not None else "n/d"
    print(
        f"- {r['m']['d']} | {r['m']['c']} vs {r['m']['t']} | {r['mkt']:<13} | "
        f"Model {r['prob']*100:4.1f}% | Min>={r['qm']:.2f} | Med {r['qr']:.2f} (Max {r['q_max']:.2f}) | "
        f"EV {r['ev']*100:+6.1f}% | EdgeMkt {edge_s} | {r['verdetto']}"
    )

# --- OPERATIVO: SINGOLE + DOPPIA ---
rows_op = []
gioca_pool = sorted([x for x in analisi if x["gioca"]], key=lambda x: x["ev"], reverse=True)

for idx, x in enumerate(gioca_pool, 1):
    registra_schedina(f"SINGOLA #{idx}", "CORE / GIOCA", [x], rows_op, is_combo=False, save_csv=True)

if INCLUDI_DOPPIA_OPERATIVA and len(gioca_pool) >= 2:
    registra_schedina("VALORE DOPPIA", "SATELLITE / GIOCA", gioca_pool[:2], rows_op, is_combo=True, save_csv=True)

# --- TRACKING ONLY (NON NEL CSV OPERATIVO) ---
if MOSTRA_MULTIPLA_TRACKING:
    if len(gioca_pool) >= 3:
        registra_schedina("TRACKING TRIPLA", "SOLO LOG", gioca_pool[:3], [], is_combo=True, save_csv=False)
    if len(gioca_pool) >= 4:
        top_ev = gioca_pool[:7]
        best_4 = max(itertools.combinations(top_ev, 4), key=lambda combo: sum(c["ev"] for c in combo))
        registra_schedina("TRACKING 4X", "SOLO LOG", list(best_4), [], is_combo=True, save_csv=False)

# --- EXPORT CSV ---
if rows_op:
    with open(CSV_OPERATIVO, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["tipo", "badge", "n_eventi", "eventi", "prob_stimata", "quota_tot", "ev", "stake_pct", "stake_eur", "potenziale_eur"],
        )
        w.writeheader()
        w.writerows(rows_op)

if match_rows:
    with open(CSV_MATCH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "data_utc", "casa", "trasferta", "mercato", "prob_modello",
                "quota_min", "quota_med", "book_med", "quota_max", "book_max",
                "ev", "edge_mkt", "xg_casa", "xg_trasf", "verdetto",
            ],
        )
        w.writeheader()
        w.writerows(match_rows)

# --- APPEND STORICO CLV (SINGOLE GIOCA, DEDUPLICATO) ---
run_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
clv_fields = [
    "run_utc", "data_match", "match", "mercato", "prob_modello",
    "quota_med", "quota_max_vista", "ev", "edge_mkt", "stake_eur",
    "quota_chiusura_clv", "esito_W_L_V", "pnl_eur",
]

def _day_key(val: str) -> str:
    return str(val or "").strip()[:10]

existing_keys = set()
existing_rows = []
file_exists = os.path.exists(CSV_STORICO_CLV) and os.path.getsize(CSV_STORICO_CLV) > 0

if file_exists:
    with open(CSV_STORICO_CLV, "r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            existing_rows.append(row)
            k = (
                _day_key(row.get("data_match")),
                (row.get("match") or "").strip(),
                (row.get("mercato") or "").strip(),
            )
            existing_keys.add(k)

nuove_righe = []
for x in gioca_pool:
    data_match = x["m"]["d"]
    match_name = f"{x['m']['c']} vs {x['m']['t']}".strip()
    mercato_name = (x["mkt"] or "").strip()
    chiave = (_day_key(data_match), match_name, mercato_name)
    if chiave in existing_keys:
        continue
    existing_keys.add(chiave)
    _, stake_s = calcola_stake_combo(x["prob"], x["qr"], is_combo=False)
    nuove_righe.append({
        "run_utc": run_ts,
        "data_match": data_match,
        "match": match_name,
        "mercato": mercato_name,
        "prob_modello": round(x["prob"], 4),
        "quota_med": round(x["qr"], 2),
        "quota_max_vista": round(x["q_max"], 2),
        "ev": round(x["ev"], 4),
        "edge_mkt": round(x["edge_mkt"], 4) if x["edge_mkt"] is not None else "",
        "stake_eur": stake_s,
        "quota_chiusura_clv": "",
        "esito_W_L_V": "",
        "pnl_eur": "",
    })

if nuove_righe:
    with open(CSV_STORICO_CLV, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=clv_fields)
        if not file_exists:
            w.writeheader()
        w.writerows(nuove_righe)

tot_righe = len(existing_rows) + len(nuove_righe)
print(
    f"\nSalvati: {CSV_OPERATIVO} ({len(rows_op)} righe), {CSV_MATCH} ({len(match_rows)} gare), "
    f"aggiornato {CSV_STORICO_CLV} (+{len(nuove_righe)} nuove singole, totale {tot_righe})."
)
