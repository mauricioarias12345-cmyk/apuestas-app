"""Descarga partidos de API-Football (en pausa hasta tener una clave).

Funciona con las dos vías de acceso:
  - Directa:  host v3.football.api-sports.io, encabezado x-apisports-key
  - RapidAPI: host api-football-v1.p.rapidapi.com, encabezados x-rapidapi-key y x-rapidapi-host

La clave se lee de la variable de entorno API_FOOTBALL_KEY (nunca se escribe en el código).
Si la clave está guardada como "Network secret" del entorno, el proxy la agrega solo y la variable puede quedar vacía.

Uso:
  python3 -I fetch_api_football.py --via directa --liga 239 --temporadas 2015-2025 --salida raw/apifootball
Ligas: 239 = Liga BetPlay (Colombia), 2 = Champions League, 140 = LaLiga, 135 = Serie A, 61 = Ligue 1.
Plan gratis: 100 consultas al día; cada temporada de liga = 1 consulta (fixtures).
"""
import argparse, json, os, time, urllib.request, urllib.parse
from pathlib import Path

VIAS = {
    "directa": ("https://v3.football.api-sports.io", lambda k: {"x-apisports-key": k}),
    "rapidapi": ("https://api-football-v1.p.rapidapi.com/v3",
                 lambda k: {"x-rapidapi-key": k, "x-rapidapi-host": "api-football-v1.p.rapidapi.com"}),
}


def get(base, headers, path, params):
    url = f"{base}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={**headers, "User-Agent": "historial-futbol/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    if data.get("errors"):
        raise SystemExit(f"Error de la API: {data['errors']}")
    return data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--via", choices=VIAS, default="directa")
    ap.add_argument("--liga", type=int, required=True)
    ap.add_argument("--temporadas", default="2015-2025", help="rango AAAA-AAAA")
    ap.add_argument("--salida", default="raw/apifootball")
    ap.add_argument("--cuotas", action="store_true", help="también bajar cuotas (1 consulta por página)")
    a = ap.parse_args()
    base, mk = VIAS[a.via]
    headers = mk(os.environ.get("API_FOOTBALL_KEY", ""))
    out = Path(a.salida); out.mkdir(parents=True, exist_ok=True)
    y0, y1 = map(int, a.temporadas.split("-"))
    for season in range(y0, y1 + 1):
        f = out / f"fixtures_{a.liga}_{season}.json"
        if f.exists():
            continue
        d = get(base, headers, "fixtures", {"league": a.liga, "season": season})
        f.write_text(json.dumps(d, ensure_ascii=False))
        print(season, d.get("results"), "partidos")
        if a.cuotas:
            page = 1
            while True:
                o = get(base, headers, "odds", {"league": a.liga, "season": season, "page": page})
                (out / f"odds_{a.liga}_{season}_p{page}.json").write_text(json.dumps(o, ensure_ascii=False))
                if page >= o.get("paging", {}).get("total", 1):
                    break
                page += 1
                time.sleep(7)
        time.sleep(7)  # el plan gratis limita a 10 consultas por minuto


if __name__ == "__main__":
    main()
