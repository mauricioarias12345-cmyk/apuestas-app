"""Descarga partidos de la API pública de ESPN (sin registro ni clave).

Sirve para el historial (resultado, estadísticas, goles y tarjetas por minuto) y para el marcador en vivo.
No trae cuotas.

Uso:
  Historial:  python3 -I fetch_espn.py historial --liga col.1 --anios 2015-2026 --salida raw/espn
  En vivo:    python3 -I fetch_espn.py vivo --liga col.1
Ligas ESPN: col.1 (Liga BetPlay), uefa.champions, esp.1, ita.1, fra.1.

La API solo acepta un día por consulta, así que primero lee el calendario de la temporada
(los días con partidos) y luego baja solo esos días.
"""
import argparse, csv, json, re, sys, time, urllib.request
from pathlib import Path

BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"


def get(liga, fecha=None):
    url = f"{BASE}/{liga}/scoreboard" + (f"?dates={fecha}" if fecha else "")
    req = urllib.request.Request(url, headers={"User-Agent": "historial-futbol/1.0", "Accept-Encoding": "identity"})
    for intento in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception as e:  # reintenta errores de red
            if intento == 3:
                raise
            time.sleep(2 ** intento)


def minuto(clock):
    """'45'+2'' -> (45, 2); '67'' -> (67, 0)"""
    m = re.match(r"(\d+)'?(?:\+(\d+))?", clock or "")
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (None, 0)


def fila(ev, liga):
    c = ev["competitions"][0]
    eq = {x["homeAway"]: x for x in c["competitors"]}
    h, a = eq["home"], eq["away"]
    st = lambda x, k: next((s["displayValue"] for s in x.get("statistics", []) if s["name"] == k), None)
    hid = h["team"]["id"]
    hthg = htag = 0
    goles, tarjetas = [], []
    for d in c.get("details", []):
        mn, extra = minuto(d.get("clock", {}).get("displayValue"))
        lado = "H" if d.get("team", {}).get("id") == hid else "A"
        if d.get("scoringPlay") and not d.get("shootout"):
            goles.append(f"{lado}{mn}{'+' + str(extra) if extra else ''}")
            if mn is not None and mn <= 45:
                if lado == "H":
                    hthg += 1
                else:
                    htag += 1
        if d.get("redCard") or d.get("yellowCard"):
            tarjetas.append(f"{lado}{'R' if d.get('redCard') else 'Y'}{mn}")
    estado = ev["status"]["type"]
    return dict(
        espn_id=ev["id"], liga=liga, temporada=ev["season"]["year"], fase=ev["season"].get("slug"),
        fecha_utc=ev["date"], estado=estado["name"], terminado=estado.get("completed"),
        local=h["team"]["displayName"], visitante=a["team"]["displayName"],
        goles_local=h.get("score"), goles_visitante=a.get("score"),
        ht_local=hthg if estado.get("completed") else None, ht_visitante=htag if estado.get("completed") else None,
        tiros_local=st(h, "totalShots"), tiros_visitante=st(a, "totalShots"),
        al_arco_local=st(h, "shotsOnTarget"), al_arco_visitante=st(a, "shotsOnTarget"),
        corners_local=st(h, "wonCorners"), corners_visitante=st(a, "wonCorners"),
        faltas_local=st(h, "foulsCommitted"), faltas_visitante=st(a, "foulsCommitted"),
        posesion_local=st(h, "possessionPct"), posesion_visitante=st(a, "possessionPct"),
        goles_minuto=" ".join(goles), tarjetas_minuto=" ".join(tarjetas),
        estadio=(c.get("venue") or {}).get("fullName"),
    )


def historial(a):
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    y0, y1 = map(int, a.anios.split("-"))
    for y in range(y0, y1 + 1):
        f = out / f"{a.liga}_{y}.csv"
        cal = get(a.liga, f"{y}{a.sonda}")["leagues"][0]
        dias = sorted({d[:10].replace("-", "") for d in cal.get("calendar", []) if isinstance(d, str)})
        filas, vistos = [], set()
        for d in dias:
            for ev in get(a.liga, d).get("events", []):
                if ev["id"] not in vistos:
                    vistos.add(ev["id"]); filas.append(fila(ev, a.liga))
            time.sleep(a.pausa)
        if filas:
            with open(f, "w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, list(filas[0])); w.writeheader(); w.writerows(filas)
        print(f"{a.liga} {cal['season'].get('displayName', y)}: {len(dias)} días, {len(filas)} partidos", flush=True)


def vivo(a):
    for ev in get(a.liga).get("events", []):
        r = fila(ev, a.liga)
        print(f"{r['fecha_utc']} {r['estado']:<18} {r['local']} {r['goles_local']}-{r['goles_visitante']} {r['visitante']}"
              f"  {ev['status'].get('displayClock', '')}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="modo", required=True)
    h = sub.add_parser("historial")
    h.add_argument("--liga", default="col.1")
    h.add_argument("--anios", default="2015-2026")
    h.add_argument("--sonda", default="0301", help="MMDD de un día dentro de la temporada, para leer su calendario")
    h.add_argument("--salida", default="raw/espn")
    h.add_argument("--pausa", type=float, default=0.3)
    v = sub.add_parser("vivo")
    v.add_argument("--liga", default="col.1")
    a = ap.parse_args()
    historial(a) if a.modo == "historial" else vivo(a)
