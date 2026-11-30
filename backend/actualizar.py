"""Genera los pronósticos de los próximos partidos para la app.

1. Baja de ESPN la temporada en curso de cada liga (resultados y partidos por jugar).
2. Junta esos resultados con el historial (historial.sqlite).
3. Entrena el modelo Dixon-Coles con datos hasta hoy.
4. Escribe pronosticos.json, que la app descarga.

Uso: python3 actualizar.py --historial ../data/historial.sqlite --salida ../public/pronosticos.json [--dias 10]
"""
import argparse, json, sqlite3, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import espn, modelo  # noqa: E402

LIGAS = [
    # id interno, slug ESPN, nombre, día sonda para leer el calendario de la temporada en curso
    ("LALIGA", "esp.1", "LaLiga", "0801"),
    ("SERIEA", "ita.1", "Serie A", "0801"),
    ("LIGUE1", "fra.1", "Ligue 1", "0801"),
    ("COL1", "col.1", "Liga BetPlay", "0115"),
]
# Nombres de ESPN -> nombres del historial (football-data.co.uk)
ALIAS = {
    "Alavés": "Alaves", "Athletic Club": "Ath Bilbao", "Atlético Madrid": "Ath Madrid", "Celta Vigo": "Celta",
    "Deportivo": "La Coruna", "Espanyol": "Espanol", "Málaga": "Malaga", "Racing Santander": "Santander",
    "Rayo Vallecano": "Vallecano", "Real Betis": "Betis", "Real Sociedad": "Sociedad",
    "AC Milan": "Milan", "AS Roma": "Roma", "Internazionale": "Inter",
    "AJ Auxerre": "Auxerre", "AS Monaco": "Monaco", "Le Havre AC": "Le Havre", "Paris Saint-Germain": "Paris SG",
    "Stade Rennais": "Rennes", "Saint-Étienne": "St Etienne", "Hellas Verona": "Verona",
}


def temporada_actual(slug, sonda, hoy):
    y = hoy.year if hoy.month >= int(sonda[:2]) else hoy.year - 1
    cal = espn.get(slug, f"{y}{sonda}")["leagues"][0]
    dias = sorted({d[:10].replace("-", "") for d in cal.get("calendar", []) if isinstance(d, str)})
    filas, vistos = [], set()
    for d in dias:
        for ev in espn.get(slug, d).get("events", []):
            if ev["id"] not in vistos:
                vistos.add(ev["id"]); filas.append(espn.fila(ev, slug))
    return cal["season"].get("displayName", str(y)), pd.DataFrame(filas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--historial", required=True)
    ap.add_argument("--salida", required=True)
    ap.add_argument("--dias", type=int, default=10)
    a = ap.parse_args()
    hoy = datetime.now(timezone.utc)
    hist = pd.read_sql("select competition, date, home_team, away_team, fthg, ftag from matches where fthg is not null",
                       sqlite3.connect(a.historial), parse_dates=["date"])
    salida = {"generado_utc": hoy.strftime("%Y-%m-%dT%H:%MZ"), "dias": a.dias,
              "nota": "Probabilidades del modelo Dixon-Coles. En la prueba 2019-2026 acertó el 51-54 % en ligas europeas, "
                      "un poco menos que las casas de apuestas. Úsalo como referencia, no como garantía.",
              "ligas": []}
    for lid, slug, nombre, sonda in LIGAS:
        temp, cur = temporada_actual(slug, sonda, hoy)
        cur["fecha"] = pd.to_datetime(cur.fecha_utc, format="%Y-%m-%dT%H:%MZ", utc=True)
        cur["h"] = cur.local.map(lambda n: ALIAS.get(n, n)); cur["a"] = cur.visitante.map(lambda n: ALIAS.get(n, n))
        jugados = cur[cur.terminado.astype(str) == "True"]
        inicio = cur.fecha.min().tz_localize(None).normalize()
        base = hist[(hist.competition == lid) & (hist.date < inicio)]
        nuevos = pd.DataFrame({"date": jugados.fecha.dt.tz_localize(None).dt.normalize(), "home_team": jugados.h, "away_team": jugados.a,
                               "fthg": jugados.goles_local.astype(int), "ftag": jugados.goles_visitante.astype(int)})
        ent = pd.concat([base, nuevos], ignore_index=True)
        ref = pd.Timestamp(hoy.date())
        ent = ent[ent.date >= ref - pd.Timedelta(days=modelo.VENTANA_DIAS)]
        m = modelo.ajustar(ent, ref)
        sin_historia = sorted({t for t in set(cur.h) | set(cur.a) if t not in m["idx"]})
        prox = cur[(cur.terminado.astype(str) != "True") & (cur.fecha >= hoy - timedelta(hours=3))
                   & (cur.fecha <= hoy + timedelta(days=a.dias))].sort_values("fecha")
        partidos = []
        for _, r in prox.iterrows():
            p = modelo.predecir(m, r.h, r.a)
            partidos.append({
                "id": r.espn_id, "fecha_utc": r.fecha_utc, "fase": r.fase, "estadio": r.estadio, "estado": r.estado,
                "local": r.local, "visitante": r.visitante,
                "prob": {"local": round(p["p_h"], 4), "empate": round(p["p_d"], 4), "visitante": round(p["p_a"], 4)},
                "cuota_justa": {"local": round(1 / p["p_h"], 2), "empate": round(1 / p["p_d"], 2), "visitante": round(1 / p["p_a"], 2)},
                "goles_esperados": {"local": round(p["lam_h"], 2), "visitante": round(p["lam_a"], 2)},
                "mas_de_2_5": round(p["p_over25"], 4), "ambos_marcan": round(p["p_btts"], 4),
                "marcador_probable": p["marcador"],
                "aviso": "Equipo con poca historia en esta liga" if r.h in sin_historia or r.a in sin_historia else None,
            })
        salida["ligas"].append({"id": lid, "nombre": nombre, "temporada": temp, "partidos": partidos,
                                "partidos_entrenamiento": len(ent), "equipos_sin_historia": sin_historia})
        print(f"{nombre}: {len(partidos)} partidos próximos, entrenado con {len(ent)}; sin historia: {sin_historia}", flush=True)
    Path(a.salida).parent.mkdir(parents=True, exist_ok=True)
    Path(a.salida).write_text(json.dumps(salida, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
