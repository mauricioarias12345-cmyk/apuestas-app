"""Construye el historial unificado de partidos (CSV + SQLite).

Fuentes (todas públicas, sin claves):
  - xgabora/Club-Football-Match-Data-2000-2025 (datos de football-data.co.uk + Elo de ClubElo):
    LaLiga (SP1), Serie A (I1), Ligue 1 (F1) con resultados, estadísticas y cuotas.
  - openfootball/champions-league: Champions League 2011-12 a 2025-26 (resultados, medio tiempo, prórroga, penales).
  - openfootball/football.json: liga colombiana 2025 y partidos de 2026-27 posteriores al corte de xgabora.

Uso:  python3 -I build_dataset.py <carpeta_raw> <carpeta_salida>
"""
import csv, json, re, sqlite3, sys, difflib, unicodedata
from datetime import date
from pathlib import Path

RAW, OUT = Path(sys.argv[1]), Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

DIV = {"SP1": ("LALIGA", "ESP"), "I1": ("SERIEA", "ITA"), "F1": ("LIGUE1", "FRA")}
COLS = ["match_id", "competition", "season", "stage", "date", "time", "home_team", "away_team",
        "home_country", "away_country", "fthg", "ftag", "result", "hthg", "htag",
        "extra_time", "aet_hg", "aet_ag", "pen_hg", "pen_ag",
        "home_shots", "away_shots", "home_sot", "away_sot", "home_fouls", "away_fouls",
        "home_corners", "away_corners", "home_yellow", "away_yellow", "home_red", "away_red",
        "odd_home", "odd_draw", "odd_away", "max_home", "max_draw", "max_away",
        "odd_over25", "odd_under25", "home_elo", "away_elo", "source"]


def season_of(d):  # temporadas europeas: julio a junio
    y, m = int(d[:4]), int(d[5:7])
    s = y if m >= 7 else y - 1
    return f"{s}-{str(s + 1)[2:]}"


def res(h, a):
    return "H" if h > a else "A" if h < a else "D"


def num(x, f=float):
    try:
        return f(float(x)) if x not in ("", None) else None
    except ValueError:
        return None


rows = []

# 1) Ligas europeas con cuotas y estadísticas
for r in csv.DictReader(open(RAW / "xg/Matches.csv", encoding="utf-8")):
    if r["Division"] not in DIV or r["FTHome"] == "":
        continue
    comp, cc = DIV[r["Division"]]
    g = lambda k, f=float: num(r[k], f)
    rows.append(dict(
        competition=comp, season=season_of(r["MatchDate"]), stage="league", date=r["MatchDate"],
        time=r["MatchTime"][:5] or None, home_team=r["HomeTeam"], away_team=r["AwayTeam"],
        home_country=cc, away_country=cc, fthg=g("FTHome", int), ftag=g("FTAway", int), result=r["FTResult"],
        hthg=g("HTHome", int), htag=g("HTAway", int), extra_time=0,
        home_shots=g("HomeShots", int), away_shots=g("AwayShots", int), home_sot=g("HomeTarget", int),
        away_sot=g("AwayTarget", int), home_fouls=g("HomeFouls", int), away_fouls=g("AwayFouls", int),
        home_corners=g("HomeCorners", int), away_corners=g("AwayCorners", int),
        home_yellow=g("HomeYellow", int), away_yellow=g("AwayYellow", int),
        home_red=g("HomeRed", int), away_red=g("AwayRed", int),
        odd_home=g("OddHome"), odd_draw=g("OddDraw"), odd_away=g("OddAway"),
        max_home=g("MaxHome"), max_draw=g("MaxDraw"), max_away=g("MaxAway"),
        odd_over25=g("Over25"), odd_under25=g("Under25"),
        home_elo=g("HomeElo"), away_elo=g("AwayElo"), source="football-data.co.uk via xgabora"))
last_fd = max(r["date"] for r in rows)

# Nombres de equipos de cada liga (para mapear nombres de otras fuentes)
league_names = {cc: sorted({r["home_team"] for r in rows if r["home_country"] == cc and r["season"] >= "2015-16"})
                for _, cc in DIV.values()}


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(fc|cf|ac|as|ss|ssc|sc|ud|cd|rc|rcd|sd|ca|club|de|football|calcio|olympique|1909|1907|1913|1919)\b", " ", s)
    return re.sub(r"[^a-z ]", " ", s).split()


MANUAL = {  # alias que la similitud de texto no resuelve bien
    "FC Internazionale Milano": "Inter", "Club Atlético de Madrid": "Ath Madrid", "Atlético Madrid": "Ath Madrid",
    "Athletic Club": "Ath Bilbao", "Athletic Bilbao": "Ath Bilbao", "Paris Saint-Germain FC": "Paris SG",
    "Paris Saint-Germain": "Paris SG", "Real Sociedad de Fútbol": "Sociedad", "Real Sociedad": "Sociedad",
    "Olympique Lyonnais": "Lyon", "Olympique de Marseille": "Marseille", "Olympique Marseille": "Marseille",
    "AS Monaco FC": "Monaco", "AS Monaco": "Monaco", "LOSC Lille": "Lille", "Lille OSC": "Lille",
    "Stade Brestois 29": "Brest", "Stade Rennais FC 1901": "Rennes", "Stade Rennais FC": "Rennes", "Stade Rennais": "Rennes",
    "RC Celta de Vigo": "Celta", "RCD Espanyol de Barcelona": "Espanol", "Real Betis Balompié": "Betis",
    "Deportivo Alavés": "Alaves", "Rayo Vallecano de Madrid": "Vallecano", "Real Valladolid CF": "Valladolid",
    "CA Osasuna": "Osasuna", "RCD Mallorca": "Mallorca", "Girona FC": "Girona", "Juventus": "Juventus",
    "AC Milan": "Milan", "AS Roma": "Roma", "SS Lazio": "Lazio", "SSC Napoli": "Napoli", "Atalanta BC": "Atalanta",
    "ACF Fiorentina": "Fiorentina", "Hellas Verona FC": "Verona", "OGC Nice": "Nice", "RC Lens": "Lens",
    "Racing Club de Lens": "Lens", "Montpellier HSC": "Montpellier", "FC Girondins de Bordeaux": "Bordeaux",
    "Girondins Bordeaux": "Bordeaux", "Villarreal CF": "Villarreal", "Valencia CF": "Valencia", "Sevilla FC": "Sevilla",
    "Málaga CF": "Malaga", "Real Madrid CF": "Real Madrid", "FC Barcelona": "Barcelona", "Bologna FC 1909": "Bologna",
}
aliases = []  # (fuente, nombre_original, nombre_canonico, metodo, puntaje)


def canon(name, cc, src):
    if cc not in league_names:
        return name
    cands = league_names[cc]
    if name in MANUAL and MANUAL[name] in cands:
        aliases.append((src, name, MANUAL[name], "manual", 1.0)); return MANUAL[name]
    if name in cands:
        return name
    key = " ".join(norm(name))
    best, score = None, 0.0
    for c in cands:
        s = difflib.SequenceMatcher(None, key, " ".join(norm(c))).ratio()
        if set(norm(c)) & set(norm(name)):
            s += 0.25
        if s > score:
            best, score = c, s
    if score >= 0.75:
        aliases.append((src, name, best, "fuzzy", round(score, 2))); return best
    aliases.append((src, name, name, "sin_mapear", round(score, 2)))
    return name


# 2) Champions League (formato Football.TXT)
MONTHS = {m: i for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), 1)}
DATE_RE = re.compile(r"^\s+(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\w{3}) (\d{1,2})(?: (\d{4}))?\s*$")
MATCH_RE = re.compile(r"^\s+(?:(\d\d:\d\d)\s+)?(.+?) \(([A-Z]{3})\)\s+v\s+(.+?) \(([A-Z]{3})\)\s+(.+?)\s*$")
SC = r"(\d+)-(\d+)"
cl_count = 0
for f in sorted((RAW / "of").glob("cl_*.txt")):
    season = f.stem[3:]
    start = int(season[:4])
    stage, d, t = None, None, None
    for line in open(f, encoding="utf-8"):
        if line.startswith("▪"):
            stage = line[1:].strip(); continue
        m = DATE_RE.match(line)
        if m:
            mo = MONTHS[m.group(1)]
            y = int(m.group(3)) if m.group(3) else (start if mo >= 7 else start + 1)
            d = date(y, mo, int(m.group(2))).isoformat(); continue
        m = MATCH_RE.match(line)
        if not m or d is None:
            continue
        t = m.group(1) or t
        home, hc, away, ac, sc = m.group(2).strip(), m.group(3), m.group(4).strip(), m.group(5), m.group(6)
        pen = re.search(SC + r" pen\.", sc)
        aet = re.search(SC + r" a\.e\.t\.", sc)
        par = re.findall(SC, (re.search(r"\((.*)\)", sc) or [None, ""])[1]) if "(" in sc else []
        lead = re.match(SC, sc)
        if not lead:
            continue  # partido sin resultado
        rec = dict(competition="UCL", season=season, stage=stage, date=d, time=t,
                   home_country=hc, away_country=ac, extra_time=0, source="openfootball/champions-league")
        if aet:
            rec.update(extra_time=1, aet_hg=int(aet.group(1)), aet_ag=int(aet.group(2)))
            if pen:
                rec.update(pen_hg=int(pen.group(1)), pen_ag=int(pen.group(2)))
            ft = par[0] if par else None
            ht = par[1] if len(par) > 1 else None
        else:
            ft, ht = lead.groups(), (par[0] if par else None)
        if not ft:
            continue
        rec.update(fthg=int(ft[0]), ftag=int(ft[1]))
        if ht:
            rec.update(hthg=int(ht[0]), htag=int(ht[1]))
        rec["result"] = res(rec["fthg"], rec["ftag"])  # resultado a los 90 minutos
        rec["home_team"] = canon(home, hc, "UCL")
        rec["away_team"] = canon(away, ac, "UCL")
        rows.append(rec); cl_count += 1

# 3) football.json: Colombia y ligas europeas posteriores al corte de xgabora
def load_fj(path, comp, cc, season_fn, only_after=None):
    n = 0
    for mt in json.load(open(path, encoding="utf-8"))["matches"]:
        sc = mt.get("score")
        if not sc:
            continue
        ft = sc if isinstance(sc, list) else sc.get("ft")
        if not ft or (only_after and mt["date"] <= only_after):
            continue
        ht = sc.get("ht") if isinstance(sc, dict) else None
        src = f"openfootball/football.json ({path.name})"
        rows.append(dict(competition=comp, season=season_fn(mt["date"]), stage=mt.get("round"), date=mt["date"],
                         time=mt.get("time"), home_team=canon(mt["team1"], cc, comp), away_team=canon(mt["team2"], cc, comp),
                         home_country=cc, away_country=cc, fthg=ft[0], ftag=ft[1], result=res(*ft),
                         hthg=ht[0] if ht else None, htag=ht[1] if ht else None, extra_time=0, source=src))
        n += 1
    return n


def load_espn_col():
    """Liga BetPlay desde ESPN (fetch_espn.py). Fecha en hora de Colombia (UTC-5)."""
    from datetime import datetime, timedelta
    n = 0
    for f in sorted((RAW / "espn").glob("col.1_*.csv")):
        for e in csv.DictReader(open(f, encoding="utf-8")):
            if e["terminado"] != "True" or e["goles_local"] == "":
                continue
            dt = datetime.strptime(e["fecha_utc"], "%Y-%m-%dT%H:%MZ") - timedelta(hours=5)
            g = lambda k: num(e[k], int)
            rows.append(dict(competition="COL1", season=e["temporada"], stage=e["fase"], date=dt.date().isoformat(),
                             time=dt.strftime("%H:%M"), home_team=e["local"], away_team=e["visitante"],
                             home_country="COL", away_country="COL", fthg=g("goles_local"), ftag=g("goles_visitante"),
                             result=res(g("goles_local"), g("goles_visitante")), hthg=g("ht_local") if e["goles_minuto"] or g("goles_local") + g("goles_visitante") == 0 else None,
                             htag=g("ht_visitante") if e["goles_minuto"] or g("goles_local") + g("goles_visitante") == 0 else None,
                             extra_time=0, home_shots=g("tiros_local"), away_shots=g("tiros_visitante"),
                             home_sot=g("al_arco_local"), away_sot=g("al_arco_visitante"),
                             home_fouls=g("faltas_local"), away_fouls=g("faltas_visitante"),
                             home_corners=g("corners_local"), away_corners=g("corners_visitante"),
                             home_yellow=sum(1 for t in e["tarjetas_minuto"].split() if t[:2] == "HY") if e["tarjetas_minuto"] or e["tiros_local"] else None,
                             away_yellow=sum(1 for t in e["tarjetas_minuto"].split() if t[:2] == "AY") if e["tarjetas_minuto"] or e["tiros_local"] else None,
                             home_red=sum(1 for t in e["tarjetas_minuto"].split() if t[:2] == "HR") if e["tarjetas_minuto"] or e["tiros_local"] else None,
                             away_red=sum(1 for t in e["tarjetas_minuto"].split() if t[:2] == "AR") if e["tarjetas_minuto"] or e["tiros_local"] else None,
                             source=f"ESPN ({e['espn_id']})"))
            n += 1
    return n


# Colombia: ESPN si ya se descargó (más completo); si no, openfootball 2025
co = load_espn_col() if list((RAW / "espn").glob("col.1_*.csv")) else load_fj(RAW / "of/co_2025.json", "COL1", "COL", lambda d: d[:4])
for pre, (comp, cc) in {"es": DIV["SP1"], "it": DIV["I1"], "fr": DIV["F1"]}.items():
    load_fj(RAW / f"of/{pre}_2026-27.json", comp, cc, season_of, only_after=last_fd)

# Id estable y orden
rows.sort(key=lambda r: (r["date"], r["competition"], r["home_team"]))
for r in rows:
    r["match_id"] = f'{r["competition"]}-{r["date"]}-{re.sub(r"[^A-Za-z0-9]", "", r["home_team"])}-{re.sub(r"[^A-Za-z0-9]", "", r["away_team"])}'

with open(OUT / "partidos.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, COLS); w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c) for c in COLS})

seen = {}
for a in aliases:
    seen[(a[0], a[1])] = a
with open(OUT / "alias_equipos.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh); w.writerow(["fuente", "nombre_original", "nombre_canonico", "metodo", "puntaje"])
    w.writerows(sorted(seen.values()))

db = OUT / "historial.sqlite"
db.unlink(missing_ok=True)
con = sqlite3.connect(db)
types = {c: "INTEGER" for c in COLS}
for c in ["match_id", "competition", "season", "stage", "date", "time", "home_team", "away_team",
          "home_country", "away_country", "result", "source"]:
    types[c] = "TEXT"
for c in COLS:
    if c.startswith(("odd_", "max_")) or c.endswith("_elo"):
        types[c] = "REAL"
con.execute(f'CREATE TABLE matches ({", ".join(f"{c} {types[c]}" for c in COLS)}, PRIMARY KEY(match_id))')
con.executemany(f'INSERT OR REPLACE INTO matches VALUES ({",".join("?" * len(COLS))})', [[r.get(c) for c in COLS] for r in rows])
con.execute("CREATE INDEX ix_comp_date ON matches(competition, date)")
con.execute("CREATE INDEX ix_home ON matches(home_team, date)")
con.execute("CREATE INDEX ix_away ON matches(away_team, date)")
con.execute("CREATE TABLE team_aliases (fuente TEXT, nombre_original TEXT, nombre_canonico TEXT, metodo TEXT, puntaje REAL)")
con.executemany("INSERT INTO team_aliases VALUES (?,?,?,?,?)", sorted(seen.values()))
# Elo histórico de los clubes de los países relevantes
con.execute("CREATE TABLE elo (date TEXT, club TEXT, country TEXT, elo REAL)")
con.executemany("INSERT INTO elo VALUES (?,?,?,?)",
                ((e["date"], e["club"], e["country"], num(e["elo"])) for e in csv.DictReader(open(RAW / "xg/EloRatings.csv", encoding="utf-8"))
                 if e["country"] in ("ESP", "ITA", "FRA")))
con.execute("CREATE INDEX ix_elo ON elo(club, date)")
con.commit()
print(f"partidos={len(rows)} ucl={cl_count} col={co} corte_football_data={last_fd}")
