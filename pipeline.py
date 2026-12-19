import sys

sys.dont_write_bytecode = True

import csv
import importlib
import itertools
import math
import os
import re
import statistics
import subprocess
import time
import unicodedata
from datetime import datetime, timedelta, timezone
import requests

print("1. Avvio pipeline Serie A (v4.2 - Sharp Fair, 1T/2T Shadow, Doppie/Triple & Atomic CSV)...")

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
    raise RuntimeError("Manca FOOTBALL_DATA_KEY: impostala nei Secrets o in os.environ.")

# --- CONFIGURAZIONE ---
CAMPIONATO = "SA"
SPORT_KEY_ODDS = "soccer_italy_serie_a"
ULTIME_N = 8
HALF_LIFE_GIORNI = 45.0
FATTORE_CAMPO = 1.10
RHO_DIXON_COLES = -0.06
SHRINK_K = 6.0
SOS_ITERAZIONI = 4
GIORNI_AVANTI = 7

MARGINE_MINIMO = 0.08
MIN_EDGE_MKT_H2H = 0.08
MIN_EDGE_MKT_TOTALS = 0.11
MIN_EDGE_MKT_FRAZIONI = 0.13
RICHIEDI_EDGE_MKT_SEMPRE = True
MAX_QUOTA_GIOCA = 4.20
MAX_EDGE_MKT_ACCETTABILE = 0.16
MAX_SPREAD_RATIO = 1.22
USARE_MEDIANA_QUOTE = True

# --- MERCATI 1T / 2T (PEPITOS) ---
ABILITA_MERCATI_FRAZIONI = True
FRAZIONI_IN_SHADOW = True          # Shadow attivo finché OddsAPI non espone 1T/2T
CONSENTI_FRAZIONI_IN_SCHEDINE = True
CONSENTI_FRAZIONI_CON_QUOTA_FAIR = False
FRAZIONI_STAKE_FACTOR = 0.50       # riduce lo stake sulle frazioni quando mancano quote reali
MAX_FRAZIONI_PER_TURNO = 2
MIN_PROB_FRAZIONE_SCHEDINA = 0.65
LINEE_FRAZIONI = (0.5, 1.5, 2.5)
QUOTA_1T_DEFAULT = 0.44            # quota media gol/xG nel 1° tempo se manca HT reale
QUOTA_2T_DEFAULT = 0.56            # quota media gol/xG nel 2° tempo se manca HT reale

# --- MULTIGOL (SHADOW / REPORT) ---
ABILITA_MULTIGOL = True
MULTIGOL_RANGES = {
    "Multigol 1-2": (1, 2),
    "Multigol 1-3": (1, 3),
    "Multigol 1-4": (1, 4),
    "Multigol 2-4": (2, 4),
    "Multigol 2-5": (2, 5),
    "Multigol 3-5": (3, 5),
}

SHARP_BOOK_WEIGHTS = {
    "pinnacle": 3.0,
    "matchbook": 2.0,
    "betfair": 2.0,
    "coolbet": 1.3,
    "nordic": 1.2,
}
SHARP_KEYWORDS = ("pinnacle", "matchbook", "betfair")

# --- CARTELLINI GIALLI / ROSSI GIOCATORI (SHADOW / REPORT) ---
ABILITA_CARTELLINI_GIOCATORI = True
CSV_GIOCATORI_CARTELLINI = "giocatori_cartellini_serie_a.csv"
CSV_REPORT_CARTELLINI = "report_cartellini_giocatori.csv"
DEFAULT_MINUTI_GIOCATORE = 75.0
DEFAULT_GIALLI_PER_90 = 0.22
DEFAULT_ROSSI_PER_90 = 0.012
CARTELLINI_FATTORE_ARBITRO_DEFAULT = 1.0

# --- SCHEDINE CARTELLINI & FALLI GIOCATORI (SHADOW / REPORT) ---
ABILITA_SCHEDINE_CARTELLINI_FALLI = True
CSV_SCHEDINE_CARTELLINI_FALLI = "report_schedine_cartellini_falli.csv"
DEFAULT_FALLI_PER_90 = 1.65
LINEA_FALLI_GIOCATORE = 1.5
CSV_STORICO_GIOCATORI_CARTELLINI = "storico_giocatori_cartellini_falli.csv"
ABILITA_AUTO_FETCH_GIOCATORI = True
API_FOOTBALL_KEY = os.getenv("API_FOOTBALL_KEY", "")
API_FOOTBALL_SEASON = int(os.getenv("API_FOOTBALL_SEASON", "2026"))
PESO_ANDAMENTO_GIOCATORE = 0.25
PESO_CARATTERE_SPORTIVO = 0.20
PESO_FALLI_GIA_FATTI = 0.15
MIN_PROB_SINGOLA_CARTELLINO = 0.24
MIN_PROB_FALLI_GIOCATORE = 0.50
MAX_GAMBE_SCHEDINA_CARTELLINI = 3
STAKE_PERC_SCHEDINA_CARTELLINI = 0.01  # 1% del bankroll virtuale (shadow/satellite)

# --- GESTIONE BANKROLL & ESPOSIZIONE ---
BANKROLL_VIRTUALE = 500.0          # alzato da 100€ a 500€
USA_FLAT_STAKE = True
FLAT_STAKE_PCT = 0.02              # 2% per singola (€10,00 su €500)
DOPPIA_STAKE_FACTOR = 0.50         # 1% per doppia (€5,00)
TRIPLA_STAKE_FACTOR = 0.25         # 0.5% per tripla (€2,50)
KELLY_FRACTION = 0.10
CAP_STAKE_PCT = 0.04               # tetto singolo alzato al 4%
MAX_ESPOSIZIONE_MATCH_PCT = 0.05   # max 5% su singola partita (€25,00)
MAX_ESPOSIZIONE_TURNO_PCT = 0.20   # tetto totale turno alzato al 20% (€100,00)

INCLUDI_DOPPIA_OPERATIVA = True
INCLUDI_TRIPLA_OPERATIVA = True
MOSTRA_MULTIPLA_TRACKING = True

MAX_GOL_POISSON = 8
ABILITA_H2H_35 = True
H2H_MAX_GARE = 6
H2H_HALF_LIFE_GIORNI = 365.0
H2H_SHRINK_K = 4.0
H2H_BLEND_MODEL_WEIGHT = 0.55
CSV_OPERATIVO = "report_schedine_dettagliato.csv"
CSV_MATCH = "report_match_completo.csv"
CSV_STORICO_CLV = "storico_giocate_clv.csv"
CSV_SHADOW_FRAZIONI = "shadow_frazioni_1t_2t.csv"
CSV_XG_STORICO = "xg_storico_serie_a.csv"
CSV_ASSENZE = "assenze_serie_a.csv"
CSV_DIAGNOSI_SQUADRE = "diagnosi_squadre_serie_a.csv"
TREND_FINESTRA_GARE = 5
SERIE_NEGATIVA_SOGLIA = 3
CALO_GOL_SOGLIA = 0.65
MIN_CAMPIONE_TUNING = 30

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


def parse_dt(val: str):
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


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


def salva_csv_atomico(path: str, fieldnames: list, rows: list):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp_path, path)


def carica_xg_csv(path: str) -> dict:
    xg_map = {}
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return xg_map
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            day = (row.get("data") or "").strip()[:10]
            c = norm(row.get("casa", ""))
            t = norm(row.get("trasferta", ""))
            try:
                xg_c = float(row["xg_c"])
                xg_t = float(row["xg_t"])
            except (KeyError, TypeError, ValueError):
                continue
            xg_1t_c = xg_1t_t = None
            try:
                if row.get("xg_1t_c") not in (None, "") and row.get("xg_1t_t") not in (None, ""):
                    xg_1t_c = float(row["xg_1t_c"])
                    xg_1t_t = float(row["xg_1t_t"])
            except ValueError:
                xg_1t_c = xg_1t_t = None
            xg_map[(day, c, t)] = (xg_c, xg_t, xg_1t_c, xg_1t_t)
    print(f"[xG] Caricate {len(xg_map)} gare da {path}.")
    return xg_map


def carica_assenze_csv(path: str) -> dict:
    pen = dict(PENALITA_SQUADRE)
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return pen
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sq = norm(row.get("squadra", ""))
            try:
                val = float(row["penalita"])
            except (KeyError, TypeError, ValueError):
                continue
            pen[sq] = max(0.75, min(1.05, val))
    print(f"[Assenze] Caricate {len(pen)} penalità da {path}.")
    return pen


def carica_dettaglio_assenze_csv(path: str) -> dict:
    """Legge penalità e colonne descrittive opzionali (giocatori mancanti, motivo, panchina, note) da assenze_serie_a.csv."""
    info = {}
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return info
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sq = norm(row.get("squadra", ""))
            if not sq:
                continue
            try:
                pen = float(row.get("penalita"))
            except (TypeError, ValueError):
                pen = 1.0
            info[sq] = {
                "penalita": max(0.75, min(1.05, pen)),
                "giocatori_mancanti": (row.get("giocatori_mancanti") or "").strip(),
                "motivo_assenze": (row.get("motivo_assenze") or "").strip(),
                "panchina_ok": (row.get("panchina_ok") or "").strip(),
                "panchina_riserve": (row.get("panchina_riserve") or "").strip(),
                "note": (row.get("note") or row.get("infortuni") or row.get("assenze") or "").strip(),
            }
    return info


def analizza_andamento_e_problemi(sq: str, hist: list, avg_goal: float, penalita_map: dict, assenze_info: dict):
    """Analizza forma recente (W/D/L, gol fatti/subiti), cali offensivi/difensivi,
    infortuni/penalità rilevate e segnala criticità operative."""
    rec = [p for p in hist if p["c"] == sq or p["t"] == sq][-TREND_FINESTRA_GARE:]
    n = len(rec)
    seq = []
    gf_list, ga_list = [], []
    for p in rec:
        if p["c"] == sq:
            gf, ga = p["gc"], p["gf"]
        else:
            gf, ga = p["gf"], p["gc"]
        gf_list.append(gf)
        ga_list.append(ga)
        seq.append("W" if gf > ga else ("D" if gf == ga else "L"))

    loss_streak = 0
    for res in reversed(seq):
        if res == "L":
            loss_streak += 1
        else:
            break

    winless_streak = 0
    for res in reversed(seq):
        if res in ("L", "D"):
            winless_streak += 1
        else:
            break

    media_gf = (sum(gf_list) / n) if n else avg_goal
    media_ga = (sum(ga_list) / n) if n else avg_goal

    pen = penalita_map.get(sq, 1.0)
    det_ass = assenze_info.get(sq) or {}
    mancanti = det_ass.get("giocatori_mancanti", "")
    motivo = det_ass.get("motivo_assenze", "")
    panchina_ok = det_ass.get("panchina_ok", "")
    riserve = det_ass.get("panchina_riserve", "")
    note_raw = det_ass.get("note", "")

    parti_nota = [x for x in [
        f"out: {mancanti}" if mancanti else "",
        f"({motivo})" if motivo else "",
        f"panchina: {panchina_ok}" if panchina_ok else "",
        note_raw,
    ] if x]
    note_ass = " | ".join(parti_nota)

    problemi = []
    if loss_streak >= SERIE_NEGATIVA_SOGLIA:
        problemi.append(f"serie_ko_{loss_streak}")
    elif winless_streak >= SERIE_NEGATIVA_SOGLIA:
        problemi.append(f"senza_vittorie_{winless_streak}")
    if n >= 3 and media_gf <= avg_goal * CALO_GOL_SOGLIA:
        problemi.append("calo_attacco")
    if n >= 3 and media_ga >= avg_goal * (2.0 - CALO_GOL_SOGLIA):
        problemi.append("difesa_fragile")
    if pen < 0.96 or note_ass:
        problemi.append("infortuni_rilevati")

    fattore_problemi = 1.0
    if "infortuni_rilevati" in problemi and pen < 0.96:
        fattore_problemi *= 0.97
    if "serie_ko_3" in problemi or loss_streak >= 3:
        fattore_problemi *= 0.96

    return {
        "squadra": sq,
        "forma": "".join(seq) if seq else "n/d",
        "media_gf": round(media_gf, 2),
        "media_ga": round(media_ga, 2),
        "penalita": round(pen, 3),
        "giocatori_mancanti": mancanti,
        "motivo_assenze": motivo,
        "panchina_ok": panchina_ok,
        "panchina_riserve": riserve,
        "note_infortuni": note_ass or ("nessuna nota CSV" if pen == 1.0 else f"penalità {pen:.2f}"),
        "problemi": ", ".join(problemi) if problemi else "nessuno",
        "fattore_problemi": round(fattore_problemi, 3),
    }


def norm_player_name(s: str) -> str:
    cleaned = strip_accents((s or "").strip().lower())
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def fetch_giocatori_api_football(squadre_finestra: list) -> tuple:
    """Fetch opzionale di rose e statistiche giocatori da API-Football (se API_FOOTBALL_KEY è impostata).
    Include controllo errori API, paginazione e tetto squadre per proteggere la quota giornaliera.
    Restituisce (players_list, storico_dict) oppure ([], {})."""
    if not ABILITA_AUTO_FETCH_GIOCATORI or not API_FOOTBALL_KEY or not squadre_finestra:
        return [], {}
    headers = {"x-apisports-key": API_FOOTBALL_KEY}
    max_teams = int(os.getenv("API_FOOTBALL_MAX_TEAMS", "12"))
    try:
        teams_resp = req_api(
            "https://v3.football.api-sports.io/teams",
            headers=headers,
            params={"league": 135, "season": API_FOOTBALL_SEASON},
            tag="APIFootball-Teams",
        )
    except Exception as e:
        print(f"[Cartellini/AutoFetch] Teams non disponibili ({e}), uso solo CSV.")
        return [], {}

    if teams_resp.get("errors"):
        print(f"[Cartellini/AutoFetch] Errore API Teams: {teams_resp.get('errors')}, uso solo CSV.")
        return [], {}

    team_id_map = {}
    for item in teams_resp.get("response", []) or []:
        t_info = item.get("team") or {}
        t_name = norm(t_info.get("name", ""))
        t_id = t_info.get("id")
        if t_name and t_id:
            team_id_map[t_name] = t_id

    players_out = []
    storico_out = {}
    squadre_da_fetchare = squadre_finestra[:max_teams] if max_teams > 0 else squadre_finestra

    for sq in squadre_da_fetchare:
        tid = team_id_map.get(sq)
        if not tid:
            continue
        page = 1
        total_pages = 1
        while page <= total_pages:
            try:
                p_resp = req_api(
                    "https://v3.football.api-sports.io/players",
                    headers=headers,
                    params={"team": tid, "season": API_FOOTBALL_SEASON, "page": page},
                    tag="APIFootball-Players",
                )
            except Exception as e:
                print(f"[Cartellini/AutoFetch] Errore giocatori {sq} (pag {page}): {e}")
                break

            if p_resp.get("errors"):
                print(f"[Cartellini/AutoFetch] Errore API Players {sq}: {p_resp.get('errors')}")
                break

            paging = p_resp.get("paging") or {}
            total_pages = min(3, max(1, int(paging.get("total") or 1)))

            for entry in p_resp.get("response", []) or []:
                p_info = entry.get("player") or {}
                nome = (p_info.get("name") or "").strip()
                if not nome:
                    continue
                stats_list = entry.get("statistics") or []
                st = stats_list[0] if stats_list else {}
                games = st.get("games") or {}
                cards = st.get("cards") or {}
                fouls = st.get("fouls") or {}
                app = max(1, int(games.get("appearences") or 1))
                mins = float(games.get("minutes") or (app * 70))
                min_att = max(25.0, min(90.0, mins / app))
                yc = float(cards.get("yellow") or 0)
                rc = float(cards.get("red") or 0)
                fc = float(fouls.get("committed") or 0)
                y90 = max(0.02, min(1.2, (yc * 90.0) / max(mins, 90.0)))
                r90 = max(0.001, min(0.25, (rc * 90.0) / max(mins, 90.0)))
                f90 = max(0.2, min(5.5, (fc * 90.0) / max(mins, 90.0)))
                ruolo = ((games.get("position") or "")[:3]).upper()
                players_out.append({
                    "squadra": sq,
                    "giocatore": nome,
                    "ruolo": ruolo,
                    "gialli_per_90": y90,
                    "rossi_per_90": r90,
                    "minuti_attesi": min_att,
                    "fattore_arbitro": CARTELLINI_FATTORE_ARBITRO_DEFAULT,
                    "diffidato": False,
                    "falli_per_90": f90,
                    "linea_falli": LINEA_FALLI_GIOCATORE,
                    "carattere_sportivo": 1.0,
                    "falli_gia_fatti": fc,
                    "partite_giocate": float(app),
                    "andamento_recente": 1.0,
                    "gialli_ultime_n": yc,
                    "falli_ultime_n": fc,
                })
                storico_out[(sq, norm_player_name(nome))] = {
                    "ultime_partite_gialli": yc,
                    "ultime_partite_rossi": rc,
                    "ultime_partite_falli": fc,
                    "carattere_sportivo": max(0.6, min(1.6, 1.0 + 0.12 * (f90 - DEFAULT_FALLI_PER_90))),
                    "falli_gia_fatti_stagione": fc,
                    "partite_giocate_stagione": float(app),
                    "andamento_recente_score": max(0.7, min(1.4, 1.0 + 0.10 * (y90 - DEFAULT_GIALLI_PER_90) / max(DEFAULT_GIALLI_PER_90, 0.05))),
                }
            page += 1

    if players_out:
        print(f"[Cartellini/AutoFetch] Scaricati {len(players_out)} giocatori da API-Football.")
    return players_out, storico_out

def carica_storico_giocatori_cf(path: str) -> dict:
    """Carica storico recente per giocatore (ultime gare gialli/rossi/falli, indice carattere, falli già fatti)."""
    storico = {}
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return storico
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sq = norm(row.get("squadra", ""))
            giocatore = norm_player_name(row.get("giocatore") or row.get("nome") or "")
            if not giocatore:
                continue
            def _f(key, default):
                try:
                    val = row.get(key)
                    return float(val) if val not in (None, "") else default
                except (TypeError, ValueError):
                    return default
            storico[(sq, giocatore)] = {
                "ultime_partite_gialli": _f("ultime_partite_gialli", 0.0),
                "ultime_partite_rossi": _f("ultime_partite_rossi", 0.0),
                "ultime_partite_falli": _f("ultime_partite_falli", 0.0),
                "carattere_sportivo": max(0.5, min(1.8, _f("carattere_sportivo", 1.0))),
                "falli_gia_fatti_stagione": max(0.0, _f("falli_gia_fatti_stagione", 0.0)),
                "partite_giocate_stagione": max(1.0, _f("partite_giocate_stagione", 1.0)),
                "andamento_recente_score": max(0.6, min(1.6, _f("andamento_recente_score", 1.0))),
            }
    print(f"[Cartellini/Falli] Caricati {len(storico)} profili storici individuali da {path}.")
    return storico


def carica_giocatori_cartellini_csv(path: str) -> list:
    """Carica statistiche per giocatore (gialli/90, rossi/90, minuti attesi, ruolo, squadra, arbitro/match)."""
    rows = []
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return rows
    with open(path, "r", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            sq = norm(row.get("squadra", ""))
            giocatore = (row.get("giocatore") or row.get("nome") or "").strip()
            if not sq or not giocatore:
                continue
            try:
                y90 = float(row.get("gialli_per_90") or DEFAULT_GIALLI_PER_90)
            except (TypeError, ValueError):
                y90 = DEFAULT_GIALLI_PER_90
            try:
                r90 = float(row.get("rossi_per_90") or DEFAULT_ROSSI_PER_90)
            except (TypeError, ValueError):
                r90 = DEFAULT_ROSSI_PER_90
            try:
                min_att = float(row.get("minuti_attesi") or DEFAULT_MINUTI_GIOCATORE)
            except (TypeError, ValueError):
                min_att = DEFAULT_MINUTI_GIOCATORE
            try:
                fatt_arb = float(row.get("fattore_arbitro") or CARTELLINI_FATTORE_ARBITRO_DEFAULT)
            except (TypeError, ValueError):
                fatt_arb = CARTELLINI_FATTORE_ARBITRO_DEFAULT
            try:
                f90 = float(row.get("falli_per_90") or DEFAULT_FALLI_PER_90)
            except (TypeError, ValueError):
                f90 = DEFAULT_FALLI_PER_90
            try:
                linea_falli = float(row.get("linea_falli") or LINEA_FALLI_GIOCATORE)
            except (TypeError, ValueError):
                linea_falli = LINEA_FALLI_GIOCATORE
            def _opt_float(k, default):
                try:
                    v = row.get(k)
                    return float(v) if v not in (None, "") else default
                except (TypeError, ValueError):
                    return default
            carattere_sportivo = max(0.5, min(1.8, _opt_float("carattere_sportivo", 1.0)))
            falli_gia_fatti = max(0.0, _opt_float("falli_gia_fatti", 0.0))
            partite_giocate = max(1.0, _opt_float("partite_giocate", 1.0))
            andamento_recente = max(0.6, min(1.6, _opt_float("andamento_recente", 1.0)))
            gialli_ultime_n = max(0.0, _opt_float("gialli_ultime_n", 0.0))
            falli_ultime_n = max(0.0, _opt_float("falli_ultime_n", 0.0))
            rows.append({
                "squadra": sq,
                "giocatore": giocatore,
                "ruolo": (row.get("ruolo") or "").strip(),
                "gialli_per_90": max(0.0, min(1.5, y90)),
                "rossi_per_90": max(0.0, min(0.5, r90)),
                "minuti_attesi": max(1.0, min(95.0, min_att)),
                "fattore_arbitro": max(0.6, min(1.6, fatt_arb)),
                "diffidato": (row.get("diffidato") or "").strip().lower() in ("1", "si", "sì", "true", "yes"),
                "falli_per_90": max(0.1, min(6.0, f90)),
                "linea_falli": max(0.5, min(5.5, linea_falli)),
                "carattere_sportivo": carattere_sportivo,
                "falli_gia_fatti": falli_gia_fatti,
                "partite_giocate": partite_giocate,
                "andamento_recente": andamento_recente,
                "gialli_ultime_n": gialli_ultime_n,
                "falli_ultime_n": falli_ultime_n,
            })
    print(f"[Cartellini] Caricati {len(rows)} giocatori da {path}.")
    return rows


def stima_cartellini_giocatore(player: dict, match_info: dict, d_sq: dict, d_opp: dict, storico_player: dict = None) -> dict:
    """Stima lambda e probabilità (Poisson) di giallo, rosso e almeno 1 cartellino per giocatore."""
    min_ratio = player["minuti_attesi"] / 90.0
    fatt_arb = player["fattore_arbitro"]

    # Aggiustamento contestuale leggero: ritmo partita (xG attesi) e problemi difensivi/infortuni
    xg_tot = match_info.get("xg_tot", 2.6)
    fatt_ritmo = max(0.85, min(1.20, xg_tot / 2.6))
    fatt_diff = 1.08 if player.get("diffidato") else 1.0
    fatt_problemi = 1.06 if "difesa_fragile" in (d_sq.get("problemi") or "") else 1.0
    fatt_panchina = 1.05 if (d_sq.get("panchina_ok") or "").strip().lower() == "corta" else 1.0

    st_p = storico_player or {}
    carattere = max(0.5, min(1.8, st_p.get("carattere_sportivo", player.get("carattere_sportivo", 1.0))))
    andamento = max(0.6, min(1.6, st_p.get("andamento_recente_score", player.get("andamento_recente", 1.0))))
    falli_fatti = max(0.0, st_p.get("falli_gia_fatti_stagione", player.get("falli_gia_fatti", 0.0)))
    partite_g = max(1.0, st_p.get("partite_giocate_stagione", player.get("partite_giocate", 1.0)))
    falli_per_gara_reali = falli_fatti / partite_g

    fatt_carattere = max(0.75, min(1.45, 1.0 + PESO_CARATTERE_SPORTIVO * (carattere - 1.0)))
    fatt_andamento = max(0.75, min(1.45, 1.0 + PESO_ANDAMENTO_GIOCATORE * (andamento - 1.0)))
    ratio_falli_reali = falli_per_gara_reali / max(player.get("falli_per_90", DEFAULT_FALLI_PER_90), 0.5)
    fatt_falli_fatti = max(0.80, min(1.35, 1.0 + PESO_FALLI_GIA_FATTI * (ratio_falli_reali - 1.0)))

    gialli_ult = max(0.0, st_p.get("ultime_partite_gialli", player.get("gialli_ultime_n", 0.0)))
    falli_ult = max(0.0, st_p.get("ultime_partite_falli", player.get("falli_ultime_n", 0.0)))
    fatt_ult_g = max(0.85, min(1.30, 1.0 + 0.08 * min(gialli_ult, 3.0)))
    fatt_ult_f = max(0.85, min(1.25, 1.0 + 0.04 * min(falli_ult / max(partite_g, 1.0), 3.0)))

    mult_base = fatt_arb * fatt_ritmo * fatt_diff * fatt_problemi * fatt_panchina
    mult_giallo = mult_base * fatt_carattere * fatt_andamento * fatt_ult_g
    mult_rosso = mult_base * (0.5 * (1.0 + fatt_carattere * fatt_andamento))

    lam_giallo = max(0.01, player["gialli_per_90"] * min_ratio * mult_giallo)
    lam_rosso = max(0.001, player["rossi_per_90"] * min_ratio * mult_rosso)

    p_giallo = 1.0 - math.exp(-lam_giallo)
    p_rosso = 1.0 - math.exp(-lam_rosso)
    p_qualsiasi = 1.0 - math.exp(-(lam_giallo + lam_rosso))

    falli_base_90 = 0.65 * player.get("falli_per_90", DEFAULT_FALLI_PER_90) + 0.35 * falli_per_gara_reali
    lam_falli = max(0.1, falli_base_90 * min_ratio * (0.5 * (1.0 + mult_base)) * fatt_carattere * fatt_falli_fatti * fatt_ult_f)
    linea_f = player.get("linea_falli", LINEA_FALLI_GIOCATORE)
    p_under_falli = poisson_under_prob(lam_falli, linea_f)
    p_over_falli = max(0.01, min(0.99, 1.0 - p_under_falli))

    return {
        "data_utc": match_info["d"],
        "match": f"{match_info['c']} vs {match_info['t']}",
        "squadra": player["squadra"],
        "giocatore": player["giocatore"],
        "ruolo": player["ruolo"],
        "minuti_attesi": round(player["minuti_attesi"], 1),
        "diffidato": "si" if player.get("diffidato") else "no",
        "lam_giallo": round(lam_giallo, 3),
        "prob_giallo": round(p_giallo, 4),
        "quota_fair_giallo": round(1.0 / max(p_giallo, 1e-4), 2),
        "lam_rosso": round(lam_rosso, 4),
        "prob_rosso": round(p_rosso, 4),
        "quota_fair_rosso": round(1.0 / max(p_rosso, 1e-5), 2),
        "prob_qualsiasi_cartellino": round(p_qualsiasi, 4),
        "quota_fair_qualsiasi": round(1.0 / max(p_qualsiasi, 1e-4), 2),
        "carattere_sportivo": round(carattere, 2),
        "andamento_recente": round(andamento, 2),
        "falli_gia_fatti": round(falli_fatti, 1),
        "falli_per_gara_reali": round(falli_per_gara_reali, 2),
        "lam_falli": round(lam_falli, 2),
        "linea_falli": linea_f,
        "prob_over_falli": round(p_over_falli, 4),
        "quota_fair_over_falli": round(1.0 / max(p_over_falli, 1e-4), 2),
    }


def book_weight(title: str) -> float:
    low = (title or "").lower()
    for key, w in SHARP_BOOK_WEIGHTS.items():
        if key in low:
            return w
    return 1.0


def is_sharp_book(title: str) -> bool:
    low = (title or "").lower()
    return any(k in low for k in SHARP_KEYWORDS)


def weighted_price(pairs):
    best_price, best_book = max(pairs, key=lambda x: x[0])
    prices = [p for p, _ in pairs]
    sharp_pairs = [(p, b) for p, b in pairs if is_sharp_book(b)]
    if USARE_MEDIANA_QUOTE:
        med = statistics.median(prices)
        num = sum(p * book_weight(b) for p, b in pairs)
        den = sum(book_weight(b) for _, b in pairs)
        ref = (0.5 * med + 0.5 * (num / den)) if den > 0 else med
        closest_book = min(pairs, key=lambda item: abs(item[0] - ref))[1]
        sharp_ref = statistics.median([p for p, _ in sharp_pairs]) if sharp_pairs else ref
        return float(ref), f"{closest_book} [w-med]", float(best_price), best_book, float(sharp_ref)
    sharp_ref = statistics.median([p for p, _ in sharp_pairs]) if sharp_pairs else best_price
    return float(best_price), best_book, float(best_price), best_book, float(sharp_ref)


RICHIEDI_FRAZIONI_ODDS_API = False  # Disabilitato di default: evita HTTP 422 e doppio consumo crediti


def fetch_odds(api_key):
    if not api_key:
        return {}, set(), set()
    markets_param = "h2h,totals,h2h_h1,totals_h1" if (ABILITA_MERCATI_FRAZIONI and RICHIEDI_FRAZIONI_ODDS_API) else "h2h,totals"
    try:
        evs = req_api(
            f"https://api.the-odds-api.com/v4/sports/{SPORT_KEY_ODDS}/odds",
            headers={},
            params={"apiKey": api_key, "regions": "eu", "markets": markets_param, "oddsFormat": "decimal"},
            tag="OddsAPI",
        )
    except Exception as e:
        if markets_param != "h2h,totals":
            print("[!] OddsAPI mercati estesi non disponibili, riprovo con h2h,totals:", e)
            try:
                evs = req_api(
                    f"https://api.the-odds-api.com/v4/sports/{SPORT_KEY_ODDS}/odds",
                    headers={},
                    params={"apiKey": api_key, "regions": "eu", "markets": "h2h,totals", "oddsFormat": "decimal"},
                    tag="OddsAPI",
                )
            except Exception as e2:
                print("[!] OddsAPI errore:", e2)
                return {}, set(), set()
        else:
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
                for o in mkt.get("outcomes", []):
                    p = o.get("price")
                    if not isinstance(p, (int, float)) or p <= 1.0:
                        continue
                    price = float(p)
                    n = norm(o.get("name", ""))
                    lbl = None
                    if k == "h2h":
                        lbl = "1 (Casa)" if n == c else ("2 (Trasferta)" if n == t else "X (Pareggio)")
                    elif k == "totals" and o.get("point") in (2.5, 3.5) and o.get("name") in ("Over", "Under"):
                        lbl = f"{o['name']} {o['point']}"
                    elif k in ("h2h_h1", "totals_h1") and o.get("name") in ("Over", "Under"):
                        pt = o.get("point")
                        if pt in LINEE_FRAZIONI:
                            lbl = f"{o['name']} {pt} 1T"
                    if lbl:
                        bucket.setdefault(lbl, []).append((price, bm_title))

    mappa = {}
    for key_match, mkts in raccolta.items():
        mappa[key_match] = {}
        for lbl, pairs in mkts.items():
            mappa[key_match][lbl] = weighted_price(pairs)

    return mappa, raw_pairs, mercati_visti


def league_avg_goals(hist):
    if not hist:
        return 1.30
    tot = sum(p["gc_eff"] + p["gf_eff"] for p in hist)
    return max(0.8, min(2.0, tot / (2.0 * len(hist))))


def compute_split_ratios(hist):
    """Stima la quota media di gol/xG in 1°T e 2°T rispetto al totale."""
    ratios_1t = []
    for p in hist:
        tot_eff = p["gc_eff"] + p["gf_eff"]
        if tot_eff <= 0:
            continue
        if p.get("xg_1t_c") is not None and p.get("xg_1t_t") is not None:
            r = (p["xg_1t_c"] + p["xg_1t_t"]) / tot_eff
            ratios_1t.append(max(0.25, min(0.65, r)))
        elif p.get("ht_c") is not None and p.get("ht_t") is not None and (p["gc"] + p["gf"]) > 0:
            r = (p["ht_c"] + p["ht_t"]) / (p["gc"] + p["gf"])
            ratios_1t.append(max(0.25, min(0.65, r)))
    r_1t = statistics.mean(ratios_1t) if ratios_1t else QUOTA_1T_DEFAULT
    r_1t = max(0.30, min(0.60, r_1t))
    return r_1t, 1.0 - r_1t


def compute_sos_ratings(hist, avg_goal):
    teams = {p["c"] for p in hist} | {p["t"] for p in hist}
    att = {sq: 1.0 for sq in teams}
    defn = {sq: 1.0 for sq in teams}
    if not hist:
        return att, defn

    ref_dt = parse_dt(hist[-1]["d"]) or datetime.now(timezone.utc)
    for _ in range(SOS_ITERAZIONI):
        num_a = {sq: 0.0 for sq in teams}
        den_a = {sq: 0.0 for sq in teams}
        num_d = {sq: 0.0 for sq in teams}
        den_d = {sq: 0.0 for sq in teams}

        for p in hist:
            dt = parse_dt(p["d"]) or ref_dt
            days = max(0.0, (ref_dt - dt).total_seconds() / 86400.0)
            w = math.exp(-math.log(2.0) * days / HALF_LIFE_GIORNI)
            c, t = p["c"], p["t"]
            gc, gf = p["gc_eff"], p["gf_eff"]

            num_a[c] += w * (gc / max(defn[t] * avg_goal, 0.2))
            den_a[c] += w
            num_d[t] += w * (gc / max(att[c] * avg_goal, 0.2))
            den_d[t] += w

            num_a[t] += w * (gf / max(defn[c] * avg_goal, 0.2))
            den_a[t] += w
            num_d[c] += w * (gf / max(att[t] * avg_goal, 0.2))
            den_d[c] += w

        for sq in teams:
            raw_a = (num_a[sq] / den_a[sq]) if den_a[sq] > 0 else 1.0
            raw_d = (num_d[sq] / den_d[sq]) if den_d[sq] > 0 else 1.0
            att[sq] = max(0.65, min(1.45, 0.7 * raw_a + 0.3))
            defn[sq] = max(0.65, min(1.45, 0.7 * raw_d + 0.3))

    return att, defn


def form_split_weighted(sq, hist, avg_goal, sos_att, sos_def, match_dt, is_home):
    rec = [p for p in hist if (p["c"] == sq if is_home else p["t"] == sq)][-ULTIME_N:]
    n = len(rec)
    if n == 0:
        return avg_goal, avg_goal, 0

    ref_dt = match_dt or (parse_dt(hist[-1]["d"]) if hist else datetime.now(timezone.utc))
    w_sum = f_sum = s_sum = 0.0
    for p in rec:
        dt = parse_dt(p["d"]) or ref_dt
        days = max(0.0, (ref_dt - dt).total_seconds() / 86400.0)
        w = math.exp(-math.log(2.0) * days / HALF_LIFE_GIORNI)
        if is_home:
            gf_sq, ga_sq, opp = p["gc_eff"], p["gf_eff"], p["t"]
        else:
            gf_sq, ga_sq, opp = p["gf_eff"], p["gc_eff"], p["c"]

        adj_f = gf_sq / max(sos_def.get(opp, 1.0), 0.7)
        adj_s = ga_sq / max(sos_att.get(opp, 1.0), 0.7)
        f_sum += w * adj_f
        s_sum += w * adj_s
        w_sum += w

    raw_f = f_sum / w_sum if w_sum > 0 else avg_goal
    raw_s = s_sum / w_sum if w_sum > 0 else avg_goal
    alpha = n / (n + SHRINK_K)
    return (
        alpha * raw_f + (1 - alpha) * avg_goal,
        alpha * raw_s + (1 - alpha) * avg_goal,
        n,
    )


def rest_days_and_factor(sq, hist, match_dt):
    if not match_dt:
        return None, 1.0
    prev_dts = [parse_dt(p["d"]) for p in hist if p["c"] == sq or p["t"] == sq]
    prev_dts = [dt for dt in prev_dts if dt and dt < match_dt]
    if not prev_dts:
        return None, 1.0
    days = (match_dt - max(prev_dts)).total_seconds() / 86400.0
    if days < 3.5:
        return round(days, 1), 0.94
    if days < 5.0:
        return round(days, 1), 0.98
    return round(days, 1), 1.0


def pois(k, lam):
    return (math.exp(-lam) * (lam ** k)) / math.factorial(k)


def poisson_under_prob(lam_total: float, line: float) -> float:
    max_k = int(math.floor(line))
    return sum(pois(k, lam_total) for k in range(max_k + 1))


def stima_h2h_over_35(c: str, t: str, match_utc: str, hist: list, model_over_35: float):
    """Calcola la probabilità Over/Under 3.5 dagli scontri diretti storici (indipendente da casa/trasferta),
    con decadimento temporale e shrinkage bayesiana verso la stima del modello."""
    mdt = parse_dt(match_utc) or datetime.now(timezone.utc)
    scontri = [
        p for p in hist
        if {p["c"], p["t"]} == {c, t} and (parse_dt(p["d"]) or mdt) < mdt
    ]
    scontri = scontri[-H2H_MAX_GARE:]
    n = len(scontri)
    if n == 0:
        return {
            "n_h2h": 0,
            "media_gol_h2h": None,
            "over_35_h2h": None,
            "over_35_blend": model_over_35,
            "under_35_blend": 1.0 - model_over_35,
        }

    w_sum = over_sum = gol_sum = 0.0
    for p in scontri:
        dt = parse_dt(p["d"]) or mdt
        days = max(0.0, (mdt - dt).total_seconds() / 86400.0)
        w = math.exp(-math.log(2.0) * days / H2H_HALF_LIFE_GIORNI)
        tot_gol = p["gc"] + p["gf"]
        is_over = 1.0 if tot_gol >= 4.0 else 0.0
        w_sum += w
        over_sum += w * is_over
        gol_sum += w * tot_gol

    raw_over = over_sum / w_sum if w_sum > 0 else model_over_35
    media_gol = gol_sum / w_sum if w_sum > 0 else 0.0
    alpha_h2h = n / (n + H2H_SHRINK_K)
    h2h_shrunk = alpha_h2h * raw_over + (1.0 - alpha_h2h) * model_over_35
    over_blend = H2H_BLEND_MODEL_WEIGHT * model_over_35 + (1.0 - H2H_BLEND_MODEL_WEIGHT) * h2h_shrunk
    over_blend = max(0.01, min(0.99, over_blend))
    return {
        "n_h2h": n,
        "media_gol_h2h": round(media_gol, 2),
        "over_35_h2h": raw_over,
        "over_35_blend": over_blend,
        "under_35_blend": 1.0 - over_blend,
    }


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


def stima_match(c, t, match_utc, hist, avg_goal, sos_att, sos_def, penalita_map, ratio_1t, ratio_2t):
    mdt = parse_dt(match_utc)
    fc, sc, _ = form_split_weighted(c, hist, avg_goal, sos_att, sos_def, mdt, is_home=True)
    ft, st, _ = form_split_weighted(t, hist, avg_goal, sos_att, sos_def, mdt, is_home=False)

    rest_c, f_rest_c = rest_days_and_factor(c, hist, mdt)
    rest_t, f_rest_t = rest_days_and_factor(t, hist, mdt)

    lam_c = max(
        ((fc + st) / 2.0) * FATTORE_CAMPO * penalita_map.get(c, 1.0) * f_rest_c * (0.75 + 0.25 * sos_att.get(c, 1.0)),
        0.15,
    )
    lam_t = max(
        (((ft + sc) / 2.0) / math.sqrt(FATTORE_CAMPO)) * penalita_map.get(t, 1.0) * f_rest_t * (0.75 + 0.25 * sos_att.get(t, 1.0)),
        0.15,
    )

    p1 = pX = p2 = po = pb = 0.0
    mg_sums = {k: 0.0 for k in MULTIGOL_RANGES} if ABILITA_MULTIGOL else {}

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
            tot_g = gc + gf
            if tot_g >= 3:
                po += p
            if gc >= 1 and gf >= 1:
                pb += p
            if ABILITA_MULTIGOL:
                for mg_name, (lo, hi) in MULTIGOL_RANGES.items():
                    if lo <= tot_g <= hi:
                        mg_sums[mg_name] += p

    tot = p1 + pX + p2
    u35_pois = poisson_under_prob(lam_c + lam_t, 3.5)
    o35_model = 1.0 - u35_pois
    h2h_35 = stima_h2h_over_35(c, t, match_utc, hist, o35_model) if ABILITA_H2H_35 else {
        "n_h2h": 0, "media_gol_h2h": None, "over_35_h2h": None,
        "over_35_blend": o35_model, "under_35_blend": 1.0 - o35_model,
    }
    probs = {
        "1 (Casa)": p1 / tot,
        "X (Pareggio)": pX / tot,
        "2 (Trasferta)": p2 / tot,
        "Over 2.5": po / tot,
        "Under 2.5": 1.0 - (po / tot),
        "Over 3.5": h2h_35["over_35_blend"],
        "Under 3.5": h2h_35["under_35_blend"],
        "Goal (BTTS)": pb / tot,
        "No Goal": 1.0 - (pb / tot),
    }

    multigol_probs = {}
    if ABILITA_MULTIGOL:
        for mg_name, val in mg_sums.items():
            p_mg = val / tot
            probs[mg_name] = p_mg
            multigol_probs[mg_name] = p_mg

    if ABILITA_MERCATI_FRAZIONI:
        lam_1t_tot = (lam_c + lam_t) * ratio_1t
        lam_2t_tot = (lam_c + lam_t) * ratio_2t
        for line in LINEE_FRAZIONI:
            u1 = poisson_under_prob(lam_1t_tot, line)
            probs[f"Under {line} 1T"] = u1
            probs[f"Over {line} 1T"] = 1.0 - u1

            u2 = poisson_under_prob(lam_2t_tot, line)
            probs[f"Under {line} 2T"] = u2
            probs[f"Over {line} 2T"] = 1.0 - u2

    core_keys = ("1 (Casa)", "X (Pareggio)", "2 (Trasferta)", "Over 2.5", "Under 2.5", "Goal (BTTS)", "No Goal")
    best_mkt, best_prob = max(((k, probs[k]) for k in core_keys), key=lambda x: x[1])

    mg_best = ("", 0.0)
    if multigol_probs:
        mg_best = max(multigol_probs.items(), key=lambda x: x[1])

    frazioni_best = []
    if ABILITA_MERCATI_FRAZIONI:
        for periodo in ("1T", "2T"):
            cand = [
                (k, probs[k])
                for k in probs
                if k.endswith(f" {periodo}") and ("0.5" in k or "1.5" in k)
            ]
            if cand:
                frazioni_best.append(max(cand, key=lambda x: x[1]))

    return {
        "probs": probs,
        "best_mkt": best_mkt,
        "best_prob": best_prob,
        "multigol_probs": multigol_probs,
        "mg_best": mg_best,
        "frazioni_best": frazioni_best,
        "lam_c": lam_c,
        "lam_t": lam_t,
        "rest_c": rest_c,
        "rest_t": rest_t,
        "h2h_35": h2h_35,
    }


def fair_probs_market(mq):
    fair = {}
    groups = [
        ("1 (Casa)", "X (Pareggio)", "2 (Trasferta)"),
        ("Over 2.5", "Under 2.5"),
        ("Over 3.5", "Under 3.5"),
    ]
    for line in LINEE_FRAZIONI:
        groups.append((f"Over {line} 1T", f"Under {line} 1T"))
    for keys in groups:
        if all(k in mq for k in keys):
            inv = {k: 1.0 / mq[k][4] for k in keys}
            s = sum(inv.values())
            for k, v in inv.items():
                fair[k] = v / s
    return fair


def min_edge_for_market(mkt: str) -> float:
    m = mkt or ""
    if m.endswith(" 1T") or m.endswith(" 2T"):
        return MIN_EDGE_MKT_FRAZIONI
    if "2.5" in m:
        return MIN_EDGE_MKT_TOTALS
    return MIN_EDGE_MKT_H2H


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


def registra_schedina(titolo, badge, combo, rows_out, is_combo=False, save_csv=True, match_exposure=None, stake_override=None):
    quota_tot = 1.0
    prob_tot = 1.0
    for x in combo:
        quota_tot *= x["qr"]
        prob_tot *= x["prob"]
    ev_tot = prob_tot * quota_tot - 1.0
    if stake_override is not None:
        stake = round(stake_override, 2)
        stake_pct = round((stake / BANKROLL_VIRTUALE) * 100.0, 2)
    else:
        stake_pct, stake = calcola_stake_combo(prob_tot, quota_tot, is_combo=is_combo)

    if is_combo and match_exposure is not None:
        max_eur = BANKROLL_VIRTUALE * MAX_ESPOSIZIONE_MATCH_PCT
        capped = [max(0.0, max_eur - match_exposure.get(f"{x['m']['c']} vs {x['m']['t']}", 0.0)) for x in combo]
        if capped:
            stake = round(min(stake, min(capped)), 2)
            stake_pct = round((stake / BANKROLL_VIRTUALE) * 100.0, 2)
        for x in combo:
            m_key = f"{x['m']['c']} vs {x['m']['t']}"
            match_exposure[m_key] = round(match_exposure.get(m_key, 0.0) + stake, 2)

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


def esegui_riconciliazione_e_tuning(storico_path: str, matches_raw: list):
    aggiornate = 0
    esterno_eseguito = False
    if os.path.exists("riconcilia_clv.py"):
        try:
            mod = importlib.import_module("riconcilia_clv")
            if hasattr(mod, "riconcilia"):
                res = mod.riconcilia(storico_path, matches_raw)
                if isinstance(res, int):
                    aggiornate = res
                esterno_eseguito = True
            elif hasattr(mod, "main"):
                mod.main()
                esterno_eseguito = True
        except Exception as e:
            print(f"[!] Riconciliazione esterna non eseguita: {e}")

    print(f"Riconciliazione completata | Righe aggiornate: {aggiornate}")

    rows = []
    if os.path.exists(storico_path) and os.path.getsize(storico_path) > 0:
        with open(storico_path, "r", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))

    clv_vals, pnl_vals, stake_vals = [], [], []
    chiuse_con_clv = 0

    for r in rows:
        try:
            st = float(r.get("stake_eur") or 0)
        except ValueError:
            st = 0.0
        esito = (r.get("esito_W_L_V") or "").strip().upper()
        try:
            qo, qc = float(r.get("quota_med")), float(r.get("quota_chiusura_clv"))
            if qo > 1.0 and qc > 1.0:
                clv_vals.append((qo / qc) - 1.0)
                if esito in ("W", "L", "V"):
                    chiuse_con_clv += 1
        except (TypeError, ValueError):
            pass

        if esito in ("W", "L", "V") and st > 0:
            stake_vals.append(st)
            try:
                pnl_vals.append(float(r.get("pnl_eur")))
            except (TypeError, ValueError):
                pass

    print(f"Righe totali in storico: {len(rows)}")
    if clv_vals:
        print(f"CLV medio: {sum(clv_vals)/len(clv_vals)*100:+.2f}% (su {len(clv_vals)} righe)")
    else:
        print("CLV medio: n/d (compila 'quota_chiusura_clv').")

    if stake_vals and len(pnl_vals) == len(stake_vals):
        print(f"ROI / P&L: {sum(pnl_vals)/sum(stake_vals)*100:+.2f}% / €{sum(pnl_vals):+.2f}")
    else:
        print("ROI / P&L: n/d (compila 'esito_W_L_V' e 'pnl_eur').")

    if chiuse_con_clv < MIN_CAMPIONE_TUNING:
        print(f"Shadow tuning: campione < {MIN_CAMPIONE_TUNING} giocate chiuse con CLV, nessuna modifica candidata.")
    elif os.path.exists("tune_agent.py"):
        try:
            subprocess.run([sys.executable, "-B", "tune_agent.py"], check=False)
        except Exception as e:
            print(f"[!] tune_agent.py errore: {e}")


# --- FETCH ---
dati = req_api(
    f"https://api.football-data.org/v4/competitions/{CAMPIONATO}/matches",
    headers={"X-Auth-Token": FOOTBALL_DATA_KEY},
    tag="FootballData",
)
quotes, odds_raw_pairs, mercati_visti = fetch_odds(ODDS_API_KEY)
xg_map = carica_xg_csv(CSV_XG_STORICO)
penalita_map = carica_assenze_csv(CSV_ASSENZE)
assenze_info = carica_dettaglio_assenze_csv(CSV_ASSENZE)
giocatori_cartellini_raw = carica_giocatori_cartellini_csv(CSV_GIOCATORI_CARTELLINI) if ABILITA_CARTELLINI_GIOCATORI else []
storico_giocatori_cf = carica_storico_giocatori_cf(CSV_STORICO_GIOCATORI_CARTELLINI) if ABILITA_CARTELLINI_GIOCATORI else {}

now = datetime.now(timezone.utc)
hist, fut = [], []
matches_raw = dati.get("matches", [])
for m in matches_raw:
    c, t, utc = norm(m["homeTeam"]["name"]), norm(m["awayTeam"]["name"]), m.get("utcDate", "")
    st = m.get("status")
    if st == "FINISHED":
        score = m.get("score", {})
        ft = score.get("fullTime", {})
        ht = score.get("halfTime", {})
        if ft.get("home") is not None and ft.get("away") is not None:
            gc, gf = float(ft["home"]), float(ft["away"])
            xg_entry = xg_map.get((utc[:10], c, t))
            if xg_entry:
                xg_c, xg_t, xg_1t_c, xg_1t_t = xg_entry
                gc_eff, gf_eff = xg_c, xg_t
            else:
                xg_1t_c = xg_1t_t = None
                gc_eff, gf_eff = gc, gf
            hist.append({
                "d": utc, "c": c, "t": t, "gc": gc, "gf": gf,
                "ht_c": float(ht["home"]) if ht.get("home") is not None else None,
                "ht_t": float(ht["away"]) if ht.get("away") is not None else None,
                "xg_1t_c": xg_1t_c, "xg_1t_t": xg_1t_t,
                "gc_eff": gc_eff, "gf_eff": gf_eff,
            })
    elif st in ("SCHEDULED", "TIMED", "POSTPONED"):
        fut.append({"d": utc[:16].replace("T", " "), "utc": utc, "c": c, "t": t})

hist.sort(key=lambda x: x["d"])
fut.sort(key=lambda x: x["utc"])
avg_goal = league_avg_goals(hist)
ratio_1t, ratio_2t = compute_split_ratios(hist)
sos_att, sos_def = compute_sos_ratings(hist, avg_goal)

lim = now + timedelta(days=GIORNI_AVANTI)
prossime = [
    m for m in fut
    if m["utc"] and (now - timedelta(hours=2) <= datetime.fromisoformat(m["utc"].replace("Z", "+00:00")) <= lim)
] or fut[:10]

frazioni_mkt_api = sorted(k for k in mercati_visti if k and ("h1" in k or "1t" in k or "2t" in k))
print(
    f"Finestra: {len(prossime)} gare | Storico: {len(hist)} gare | "
    f"Media eff. gol/squadra: {avg_goal:.2f} | Split 1T/2T: {ratio_1t*100:.1f}%/{ratio_2t*100:.1f}% | "
    f"Mercati frazioni API: {frazioni_mkt_api or 'nessuno'}"
)

# --- DIAGNOSI ANDAMENTO, INFORTUNI & PROBLEMI SQUADRE ---
squadre_finestra = sorted({m["c"] for m in prossime} | {m["t"] for m in prossime})
diagnosi_map = {
    sq: analizza_andamento_e_problemi(sq, hist, avg_goal, penalita_map, assenze_info)
    for sq in squadre_finestra
}
diagnosi_rows = [diagnosi_map[sq] for sq in squadre_finestra]

print("\n=== DIAGNOSI FORMA, INFORTUNI & PROBLEMI SQUADRE ===")
for d in diagnosi_rows:
    print(
        f"- {d['squadra']:<26} | Forma {d['forma']:<5} | GF/GA {d['media_gf']:.2f}/{d['media_ga']:.2f} | "
        f"Pen {d['penalita']:.2f} | Problemi: {d['problemi']} | Note: {d['note_infortuni']}"
    )

# --- ANALISI MATCH ---
analisi = []
frazioni_shadow_rows = []
match_rows = []

for m in prossime:
    d_c = diagnosi_map.get(m["c"], {})
    d_t = diagnosi_map.get(m["t"], {})
    pen_eff = dict(penalita_map)
    pen_eff[m["c"]] = penalita_map.get(m["c"], 1.0) * d_c.get("fattore_problemi", 1.0)
    pen_eff[m["t"]] = penalita_map.get(m["t"], 1.0) * d_t.get("fattore_problemi", 1.0)
    st_res = stima_match(m["c"], m["t"], m["utc"], hist, avg_goal, sos_att, sos_def, pen_eff, ratio_1t, ratio_2t)
    probs = st_res["probs"]
    mq = quotes.get((m["c"], m["t"]), {})
    fair_mkt = fair_probs_market(mq)

    # Registra le migliori opzioni 1T / 2T in shadow (anche senza quota API)
    for f_mkt, f_prob in st_res["frazioni_best"]:
        q_f = mq.get(f_mkt)
        qr_f = q_f[0] if q_f else None
        ev_f = (f_prob * qr_f - 1.0) if qr_f else None
        edge_f = (f_prob - fair_mkt[f_mkt]) if f_mkt in fair_mkt else None
        frazioni_shadow_rows.append({
            "data_utc": m["d"], "casa": m["c"], "trasferta": m["t"],
            "mercato": f_mkt, "prob_modello": round(f_prob, 4),
            "quota_fair": round(1.0 / max(f_prob, 1e-6), 2),
            "quota_med": round(qr_f, 2) if qr_f else "",
            "ev": round(ev_f, 4) if ev_f is not None else "",
            "edge_mkt": round(edge_f, 4) if edge_f is not None else "",
            "modalita": "ATTIVO_SCHEDINE" if (ABILITA_MERCATI_FRAZIONI and CONSENTI_FRAZIONI_IN_SCHEDINE) else "SHADOW",
        })

    best_mkt = st_res["best_mkt"]
    best_prob = probs[best_mkt]
    q_info = mq.get(best_mkt)

    scelto_mkt, scelto_prob, q_tuple = best_mkt, best_prob, q_info
    if q_tuple is None:
        core_keys = ("1 (Casa)", "X (Pareggio)", "2 (Trasferta)", "Over 2.5", "Under 2.5", "Goal (BTTS)", "No Goal")
        quotati_qui = [(k, probs[k], mq[k]) for k in mq if k in core_keys]
        if quotati_qui:
            scelto_mkt, scelto_prob, q_tuple = max(quotati_qui, key=lambda item: item[1] * item[2][0])

    if q_tuple is None:
        continue

    qr, book, q_max, book_max, sharp_ref = q_tuple
    spread_ratio = (q_max / max(qr, 1e-6)) if qr > 0 else 1.0
    qg = 1.0 / max(scelto_prob, 1e-6)
    qm = qg * (1.0 + MARGINE_MINIMO)
    ev = scelto_prob * qr - 1.0
    edge_mkt = (scelto_prob - fair_mkt[scelto_mkt]) if scelto_mkt in fair_mkt else None

    anomalia = (
        (qr > MAX_QUOTA_GIOCA)
        or (q_max > MAX_QUOTA_GIOCA * 1.5)
        or (spread_ratio > MAX_SPREAD_RATIO)
        or (edge_mkt is not None and abs(edge_mkt) > MAX_EDGE_MKT_ACCETTABILE)
    )
    req_edge = min_edge_for_market(scelto_mkt)
    ok_edge_mkt = (edge_mkt >= req_edge) if edge_mkt is not None else (not RICHIEDI_EDGE_MKT_SEMPRE)

    gioca = (not anomalia) and ok_edge_mkt and (qr >= qm and ev >= MARGINE_MINIMO)
    verdetto = (
        "ANOMALIA" if anomalia
        else ("GIOCA" if gioca else ("NO_EDGE_MKT" if (not ok_edge_mkt and ev >= MARGINE_MINIMO) else "SALTA"))
    )

    f_1t = next((f"{k} ({p*100:.1f}%)" for k, p in st_res["frazioni_best"] if k.endswith(" 1T")), "")
    f_2t = next((f"{k} ({p*100:.1f}%)" for k, p in st_res["frazioni_best"] if k.endswith(" 2T")), "")
    mg_probs = st_res.get("multigol_probs", {})
    mg_best_name, mg_best_prob = st_res.get("mg_best", ("", 0.0))
    mg_best_str = f"{mg_best_name} ({mg_best_prob*100:.1f}%)" if mg_best_name else ""

    analisi.append({
        "m": m, "mkt": scelto_mkt, "prob": scelto_prob, "qr": qr, "book": book,
        "q_max": q_max, "book_max": book_max, "sharp_ref": sharp_ref,
        "qg": qg, "qm": qm, "ev": ev, "edge_mkt": edge_mkt,
        "anomalia": anomalia, "gioca": gioca, "verdetto": verdetto,
        "lam": (st_res["lam_c"], st_res["lam_t"]),
        "rest": (st_res["rest_c"], st_res["rest_t"]),
    })

    match_rows.append({
        "data_utc": m["d"], "casa": m["c"], "trasferta": m["t"], "mercato": scelto_mkt,
        "prob_modello": round(scelto_prob, 4), "quota_min": round(qm, 2), "quota_med": round(qr, 2),
        "book_med": book, "quota_max": round(q_max, 2), "book_max": book_max,
        "sharp_ref": round(sharp_ref, 2), "ev": round(ev, 4),
        "edge_mkt": round(edge_mkt, 4) if edge_mkt is not None else "",
        "xg_casa": round(st_res["lam_c"], 2), "xg_trasf": round(st_res["lam_t"], 2),
        "riposo_c": st_res["rest_c"] if st_res["rest_c"] is not None else "",
        "riposo_t": st_res["rest_t"] if st_res["rest_t"] is not None else "",
        "shadow_1t": f_1t, "shadow_2t": f_2t,
        "multigol_best": mg_best_str,
        "mg_1_2": round(mg_probs.get("Multigol 1-2", 0.0), 4) if mg_probs else "",
        "mg_1_3": round(mg_probs.get("Multigol 1-3", 0.0), 4) if mg_probs else "",
        "mg_1_4": round(mg_probs.get("Multigol 1-4", 0.0), 4) if mg_probs else "",
        "mg_2_4": round(mg_probs.get("Multigol 2-4", 0.0), 4) if mg_probs else "",
        "mg_2_5": round(mg_probs.get("Multigol 2-5", 0.0), 4) if mg_probs else "",
        "mg_3_5": round(mg_probs.get("Multigol 3-5", 0.0), 4) if mg_probs else "",
        "h2h_n": st_res["h2h_35"]["n_h2h"],
        "h2h_gol_med": st_res["h2h_35"]["media_gol_h2h"] if st_res["h2h_35"]["media_gol_h2h"] is not None else "",
        "h2h_over35_raw": round(st_res["h2h_35"]["over_35_h2h"], 4) if st_res["h2h_35"]["over_35_h2h"] is not None else "",
        "prob_over35": round(probs["Over 3.5"], 4),
        "prob_under35": round(probs["Under 3.5"], 4),
        "forma_c": d_c.get("forma", ""), "forma_t": d_t.get("forma", ""),
        "problemi_c": d_c.get("problemi", ""), "problemi_t": d_t.get("problemi", ""),
        "verdetto": verdetto,
        "_xg_tot": round(st_res["lam_c"] + st_res["lam_t"], 2),
    })

    if ABILITA_MERCATI_FRAZIONI and CONSENTI_FRAZIONI_IN_SCHEDINE:
        for f_mkt, f_prob in st_res["frazioni_best"]:
            if f_prob < MIN_PROB_FRAZIONE_SCHEDINA:
                continue
            q_f = mq.get(f_mkt)
            if q_f:
                qr_f, book_f, q_max_f, book_max_f, sharp_ref_f = q_f
                ev_f = f_prob * qr_f - 1.0
                edge_f = (f_prob - fair_mkt[f_mkt]) if f_mkt in fair_mkt else None
                qg_f = 1.0 / max(f_prob, 1e-6)
                qm_f = qg_f * (1.0 + MARGINE_MINIMO)
                ok_f = (qr_f <= MAX_QUOTA_GIOCA) and (qr_f >= qm_f) and (ev_f >= MARGINE_MINIMO)
                if edge_f is not None:
                    ok_f = ok_f and (edge_f >= MIN_EDGE_MKT_FRAZIONI) and (abs(edge_f) <= MAX_EDGE_MKT_ACCETTABILE)
                gia_presente = any(
                    a["m"]["c"] == m["c"] and a["m"]["t"] == m["t"] and a["mkt"] == f_mkt
                    for a in analisi
                )
                if ok_f and not gia_presente:
                    analisi.append({
                        "m": m, "mkt": f_mkt, "prob": f_prob, "qr": qr_f, "book": book_f,
                        "q_max": q_max_f, "book_max": book_max_f, "sharp_ref": sharp_ref_f,
                        "qg": qg_f, "qm": qm_f, "ev": ev_f, "edge_mkt": edge_f,
                        "anomalia": False, "gioca": True, "verdetto": "GIOCA_FRAZIONE",
                        "is_frazione": True, "usa_fair": False,
                        "lam": (st_res["lam_c"], st_res["lam_t"]),
                        "rest": (st_res["rest_c"], st_res["rest_t"]),
                    })


print("\n=== TABELLA MATCH (ORDINATA PER EV) ===")
for r in sorted(analisi, key=lambda x: x["ev"], reverse=True):
    edge_s = f"{r['edge_mkt']*100:+.1f}%" if r["edge_mkt"] is not None else "n/d"
    print(
        f"- {r['m']['d']} | {r['m']['c']} vs {r['m']['t']} | {r['mkt']:<13} | "
        f"Model {r['prob']*100:4.1f}% | Min>={r['qm']:.2f} | Med {r['qr']:.2f} (Max {r['q_max']:.2f}) | "
        f"EV {r['ev']*100:+6.1f}% | EdgeMkt {edge_s} | {r['verdetto']}"
    )

print("\n=== H2H STORICO & PROBABILITÀ 3.5 OVER/UNDER ===")
for mr in match_rows:
    h2h_txt = f"{mr['h2h_over35_raw']*100:.1f}%" if mr["h2h_over35_raw"] != "" else "n/d"
    gol_txt = f"{mr['h2h_gol_med']:.2f}" if mr["h2h_gol_med"] != "" else "n/d"
    print(
        f"- {mr['data_utc']} | {mr['casa']} vs {mr['trasferta']} | H2H n={mr['h2h_n']} (gol {gol_txt}, O3.5 raw {h2h_txt}) | "
        f"Over 3.5: {mr['prob_over35']*100:.1f}% | Under 3.5: {mr['prob_under35']*100:.1f}%"
    )

if ABILITA_MULTIGOL and match_rows:
    print("\n=== MULTIGOL (STIME POISSON / DIXON-COLES) ===")
    for mr in match_rows:
        print(
            f"- {mr['data_utc']} | {mr['casa']} vs {mr['trasferta']} | Top: {mr['multigol_best']} | "
            f"1-3: {mr['mg_1_3']*100:.1f}% | 2-4: {mr['mg_2_4']*100:.1f}% | 2-5: {mr['mg_2_5']*100:.1f}%"
        )

if diagnosi_rows:
    salva_csv_atomico(
        CSV_DIAGNOSI_SQUADRE,
        [
            "squadra", "forma", "media_gf", "media_ga", "penalita",
            "problemi", "fattore_problemi", "giocatori_mancanti",
            "motivo_assenze", "panchina_ok", "panchina_riserve", "note_infortuni",
        ],
        diagnosi_rows,
    )

if frazioni_shadow_rows:
    print("\n=== SHADOW 1T / 2T (STIME PROBABILISTICHE) ===")
    for fr in frazioni_shadow_rows:
        q_txt = f"Med {fr['quota_med']:.2f}" if fr["quota_med"] != "" else "no quota"
        print(f"- {fr['data_utc']} | {fr['casa']} vs {fr['trasferta']} | {fr['mercato']:<14} | Model {fr['prob_modello']*100:.1f}% | Fair @{fr['quota_fair']:.2f} | {q_txt}")

# --- OPERATIVO: SINGOLE + DOPPIA + TRIPLA + TETTO TURNO ---
rows_op = []
match_exposure = {}
core_gioca_pool = sorted([x for x in analisi if x["gioca"] and not x.get("is_frazione")], key=lambda x: x["ev"], reverse=True)
frazioni_pool = sorted(
    [x for x in analisi if x["gioca"] and x.get("is_frazione")],
    key=lambda x: (not x.get("usa_fair", False), x["ev"], x["prob"]),
    reverse=True,
)[:MAX_FRAZIONI_PER_TURNO]
gioca_pool = core_gioca_pool + frazioni_pool
budget_turno_residuo = BANKROLL_VIRTUALE * MAX_ESPOSIZIONE_TURNO_PCT
singole_giocate = []

for idx, x in enumerate(gioca_pool, 1):
    _, stake_s = calcola_stake_combo(x["prob"], x["qr"], is_combo=False)
    if x.get("is_frazione"):
        stake_s = round(stake_s * FRAZIONI_STAKE_FACTOR, 2)
    if stake_s <= 0 or budget_turno_residuo < 0.50:
        continue
    stake_eff = min(stake_s, budget_turno_residuo)
    budget_turno_residuo = round(budget_turno_residuo - stake_eff, 2)
    m_key = f"{x['m']['c']} vs {x['m']['t']}"
    match_exposure[m_key] = round(match_exposure.get(m_key, 0.0) + stake_eff, 2)
    singole_giocate.append(x)
    badge = "SHADOW/FAIR 1T-2T" if x.get("usa_fair") else ("FRAZIONE / GIOCA" if x.get("is_frazione") else "CORE / GIOCA")
    registra_schedina(f"SINGOLA #{idx}", badge, [x], rows_op, is_combo=False, save_csv=True, stake_override=stake_eff)

if INCLUDI_DOPPIA_OPERATIVA and len(gioca_pool) >= 2 and budget_turno_residuo >= 0.50:
    _, stake_d = calcola_stake_combo(1.0, 2.0, is_combo=True)
    stake_d = min(stake_d, budget_turno_residuo)
    if stake_d >= 0.50:
        budget_turno_residuo = round(budget_turno_residuo - stake_d, 2)
        registra_schedina(
            "VALORE DOPPIA", "SATELLITE / GIOCA", gioca_pool[:2], rows_op,
            is_combo=True, save_csv=True, match_exposure=match_exposure, stake_override=stake_d,
        )

if INCLUDI_TRIPLA_OPERATIVA and len(gioca_pool) >= 3 and budget_turno_residuo >= 0.50:
    _, stake_base = calcola_stake_combo(1.0, 2.0, is_combo=False)
    stake_t = round(min(stake_base * TRIPLA_STAKE_FACTOR, budget_turno_residuo), 2)
    if stake_t >= 0.50:
        budget_turno_residuo = round(budget_turno_residuo - stake_t, 2)
        registra_schedina(
            "VALORE TRIPLA", "SATELLITE / GIOCA", gioca_pool[:3], rows_op,
            is_combo=True, save_csv=True, match_exposure=match_exposure, stake_override=stake_t,
        )

if MOSTRA_MULTIPLA_TRACKING:
    if len(gioca_pool) >= 4:
        best_4 = max(itertools.combinations(gioca_pool[:7], 4), key=lambda combo: sum(c["ev"] for c in combo))
        registra_schedina("TRACKING 4X", "SOLO LOG", list(best_4), [], is_combo=True, save_csv=False)

# --- CARTELLINI GIALLI / ROSSI GIOCATORI (SHADOW / REPORT) ---
cartellini_rows = []
if ABILITA_CARTELLINI_GIOCATORI and giocatori_cartellini_raw and match_rows:
    match_by_team = {}
    for mr in match_rows:
        m_ctx = {
            "d": mr["data_utc"],
            "c": mr["casa"],
            "t": mr["trasferta"],
            "xg_tot": mr.get("_xg_tot", 2.6),
        }
        match_by_team[mr["casa"]] = (m_ctx, "casa")
        match_by_team[mr["trasferta"]] = (m_ctx, "trasferta")

    auto_players, auto_storico = fetch_giocatori_api_football(squadre_finestra)
    if auto_storico:
        merged_storico = dict(auto_storico)
        merged_storico.update(storico_giocatori_cf)
        storico_giocatori_cf = merged_storico

    csv_keys = {(p["squadra"], norm_player_name(p["giocatore"])) for p in giocatori_cartellini_raw}
    players_pool = list(giocatori_cartellini_raw) + [
        p for p in auto_players if (p["squadra"], norm_player_name(p["giocatore"])) not in csv_keys
    ]

    for pl in players_pool:
        sq = pl["squadra"]
        if sq not in match_by_team:
            continue
        m_ctx, lato = match_by_team[sq]
        opp = m_ctx["t"] if lato == "casa" else m_ctx["c"]
        d_sq = diagnosi_map.get(sq, {})
        d_opp = diagnosi_map.get(opp, {})
        st_pl = storico_giocatori_cf.get((sq, norm_player_name(pl['giocatore'])))
        cartellini_rows.append(stima_cartellini_giocatore(pl, m_ctx, d_sq, d_opp, st_pl))

    cartellini_rows.sort(key=lambda r: (r["prob_giallo"], r["prob_rosso"]), reverse=True)
    print("\n=== PROBABILITÀ CARTELLINI GIALLI / ROSSI GIOCATORI (TOP 15) ===")
    for cr in cartellini_rows[:15]:
        diff_txt = " [DIFFIDATO]" if cr["diffidato"] == "si" else ""
        print(
            f"- {cr['match']} | {cr['squadra']} | {cr['giocatore']} ({cr['ruolo'] or 'n/d'}){diff_txt} | "
            f"Min {cr['minuti_attesi']:.0f} | Giallo {cr['prob_giallo']*100:4.1f}% (@{cr['quota_fair_giallo']:.2f}) | "
            f"Rosso {cr['prob_rosso']*100:4.2f}% (@{cr['quota_fair_rosso']:.2f})"
        )
    salva_csv_atomico(
        CSV_REPORT_CARTELLINI,
        [
            "data_utc", "match", "squadra", "giocatore", "ruolo", "minuti_attesi", "diffidato",
            "lam_giallo", "prob_giallo", "quota_fair_giallo",
            "lam_rosso", "prob_rosso", "quota_fair_rosso",
            "prob_qualsiasi_cartellino", "quota_fair_qualsiasi",
            "carattere_sportivo", "andamento_recente", "falli_gia_fatti", "falli_per_gara_reali",
            "lam_falli", "linea_falli", "prob_over_falli", "quota_fair_over_falli",
        ],
        cartellini_rows,
    )
# --- SCHEDINE CARTELLINI & FALLI GIOCATORI ---
schedine_cf_rows = []
if ABILITA_SCHEDINE_CARTELLINI_FALLI and cartellini_rows:
    stake_cf = round(BANKROLL_VIRTUALE * STAKE_PERC_SCHEDINA_CARTELLINI, 2)

    top_gialli = [r for r in cartellini_rows if r["prob_giallo"] >= MIN_PROB_SINGOLA_CARTELLINO][:3]
    for i, r in enumerate(top_gialli, 1):
        schedine_cf_rows.append({
            "tipo": f"SINGOLA CARTELLINO #{i}",
            "badge": "FAIR / SHADOW",
            "n_eventi": 1,
            "eventi": f"{r['match']} | {r['giocatore']} ({r['squadra']}) [Cartellino Giallo @{r['quota_fair_giallo']:.2f}]",
            "prob_stimata": r["prob_giallo"],
            "quota_tot": r["quota_fair_giallo"],
            "stake_eur": stake_cf,
            "potenziale_eur": round(stake_cf * r["quota_fair_giallo"], 2),
        })

    top_falli = sorted(
        [r for r in cartellini_rows if r["prob_over_falli"] >= MIN_PROB_FALLI_GIOCATORE],
        key=lambda x: x["prob_over_falli"],
        reverse=True,
    )[:3]
    for i, r in enumerate(top_falli, 1):
        schedine_cf_rows.append({
            "tipo": f"SINGOLA FALLI #{i}",
            "badge": "FAIR / SHADOW",
            "n_eventi": 1,
            "eventi": f"{r['match']} | {r['giocatore']} ({r['squadra']}) [Over {r['linea_falli']} Falli @{r['quota_fair_over_falli']:.2f}]",
            "prob_stimata": r["prob_over_falli"],
            "quota_tot": r["quota_fair_over_falli"],
            "stake_eur": stake_cf,
            "potenziale_eur": round(stake_cf * r["quota_fair_over_falli"], 2),
        })

    combo_legs = []
    used_players = set()
    for r in top_falli:
        if r["giocatore"] not in used_players:
            combo_legs.append((
                f"{r['match']} | {r['giocatore']} [Over {r['linea_falli']} Falli @{r['quota_fair_over_falli']:.2f}]",
                r["prob_over_falli"],
                r["quota_fair_over_falli"],
            ))
            used_players.add(r["giocatore"])
        if len(combo_legs) >= 2:
            break
    for r in top_gialli:
        if r["giocatore"] not in used_players:
            combo_legs.append((
                f"{r['match']} | {r['giocatore']} [Cartellino Giallo @{r['quota_fair_giallo']:.2f}]",
                r["prob_giallo"],
                r["quota_fair_giallo"],
            ))
            used_players.add(r["giocatore"])
        if len(combo_legs) >= MAX_GAMBE_SCHEDINA_CARTELLINI:
            break

    if len(combo_legs) >= 2:
        p_combo = 1.0
        q_combo = 1.0
        for _, p_leg, q_leg in combo_legs:
            p_combo *= p_leg
            q_combo *= q_leg
        q_combo = round(q_combo, 2)
        schedine_cf_rows.append({
            "tipo": f"COMBO FALLI+CARTELLINI {len(combo_legs)}X",
            "badge": "FAIR / SHADOW",
            "n_eventi": len(combo_legs),
            "eventi": " ; ".join(lbl for lbl, _, _ in combo_legs),
            "prob_stimata": round(p_combo, 4),
            "quota_tot": q_combo,
            "stake_eur": stake_cf,
            "potenziale_eur": round(stake_cf * q_combo, 2),
        })

    if schedine_cf_rows:
        print("\n=== SCHEDINE CARTELLINI & FALLI GIOCATORI (FAIR / SHADOW) ===")
        for sc in schedine_cf_rows:
            print(
                f"- {sc['tipo']:<28} | @{sc['quota_tot']:.2f} | Prob {sc['prob_stimata']*100:.1f}% | "
                f"Stake €{sc['stake_eur']:.2f} -> Pot. €{sc['potenziale_eur']:.2f} | {sc['eventi']}"
            )
        salva_csv_atomico(
            CSV_SCHEDINE_CARTELLINI_FALLI,
            ["tipo", "badge", "n_eventi", "eventi", "prob_stimata", "quota_tot", "stake_eur", "potenziale_eur"],
            schedine_cf_rows,
        )

elif ABILITA_CARTELLINI_GIOCATORI:
    print(f"\n[Cartellini] Nessun dato in {CSV_GIOCATORI_CARTELLINI} (colonne attese: squadra,giocatore,ruolo,gialli_per_90,rossi_per_90,minuti_attesi,fattore_arbitro,diffidato).")

# --- EXPORT CSV ATOMICO ---
if rows_op:
    salva_csv_atomico(
        CSV_OPERATIVO,
        ["tipo", "badge", "n_eventi", "eventi", "prob_stimata", "quota_tot", "ev", "stake_pct", "stake_eur", "potenziale_eur"],
        rows_op,
    )

if match_rows:
    salva_csv_atomico(
        CSV_MATCH,
        [
            "data_utc", "casa", "trasferta", "mercato", "prob_modello",
            "quota_min", "quota_med", "book_med", "quota_max", "book_max",
            "sharp_ref", "ev", "edge_mkt", "xg_casa", "xg_trasf", "riposo_c", "riposo_t",
            "shadow_1t", "shadow_2t",
            "multigol_best", "mg_1_2", "mg_1_3", "mg_1_4", "mg_2_4", "mg_2_5", "mg_3_5",
            "h2h_n", "h2h_gol_med", "h2h_over35_raw", "prob_over35", "prob_under35",
            "forma_c", "forma_t", "problemi_c", "problemi_t", "verdetto",
        ],
        match_rows,
    )

if frazioni_shadow_rows:
    salva_csv_atomico(
        CSV_SHADOW_FRAZIONI,
        ["data_utc", "casa", "trasferta", "mercato", "prob_modello", "quota_fair", "quota_med", "ev", "edge_mkt", "modalita"],
        frazioni_shadow_rows,
    )

# --- APPEND STORICO CLV (CHIAVE DATA + MATCH + MERCATO, DEDUPLICATO) ---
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
        for row in csv.DictReader(f):
            existing_rows.append(row)
            existing_keys.add((
                _day_key(row.get("data_match")),
                (row.get("match") or "").strip(),
                (row.get("mercato") or "").strip(),
            ))

nuove_righe = []
for x in singole_giocate:
    data_match = x["m"]["d"]
    match_name = f"{x['m']['c']} vs {x['m']['t']}".strip()
    mkt_name = (x["mkt"] or "").strip()
    chiave = (_day_key(data_match), match_name, mkt_name)
    if chiave in existing_keys:
        continue
    existing_keys.add(chiave)
    _, stake_s = calcola_stake_combo(x["prob"], x["qr"], is_combo=False)
    nuove_righe.append({
        "run_utc": run_ts, "data_match": data_match, "match": match_name,
        "mercato": mkt_name, "prob_modello": round(x["prob"], 4),
        "quota_med": round(x["qr"], 2), "quota_max_vista": round(x["q_max"], 2),
        "ev": round(x["ev"], 4), "edge_mkt": round(x["edge_mkt"], 4) if x["edge_mkt"] is not None else "",
        "stake_eur": stake_s, "quota_chiusura_clv": "", "esito_W_L_V": "", "pnl_eur": "",
    })

if nuove_righe:
    salva_csv_atomico(CSV_STORICO_CLV, clv_fields, existing_rows + nuove_righe)

tot_righe = len(existing_rows) + len(nuove_righe)
print(
    f"\nSalvati: {CSV_OPERATIVO} ({len(rows_op)} righe), {CSV_MATCH} ({len(match_rows)} gare), "
    f"{CSV_SHADOW_FRAZIONI} ({len(frazioni_shadow_rows)} righe), "
    f"aggiornato {CSV_STORICO_CLV} (+{len(nuove_righe)} nuove singole, totale {tot_righe})."
)

esegui_riconciliazione_e_tuning(CSV_STORICO_CLV, matches_raw)





