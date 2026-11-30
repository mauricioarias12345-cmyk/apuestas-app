"""Evalúa las predicciones walk-forward contra el mercado (cuotas Bet365) y simula apuestas de valor.

Uso: python3 -I evaluar.py <predicciones_walkforward.csv> <salida.json>
"""
import json, sys
import numpy as np
import pandas as pd

p = pd.read_csv(sys.argv[1], parse_dates=["date"])
y = p.result.map({"H": 0, "D": 1, "A": 2}).to_numpy()
P = p[["p_h", "p_d", "p_a"]].to_numpy()


def metr(P, y):
    P = np.clip(P, 1e-9, 1)
    oh = np.eye(3)[y]
    return dict(logloss=float(-np.mean(np.log(P[np.arange(len(y)), y]))),
                brier=float(np.mean(((P - oh) ** 2).sum(1))),
                acierto=float(np.mean(P.argmax(1) == y)))


res = {}
for liga, g in p.groupby("competition"):
    yy, PP = y[g.index], P[g.index]
    # línea base: frecuencias históricas de la liga (local / empate / visita)
    base = np.tile([np.mean(yy == 0), np.mean(yy == 1), np.mean(yy == 2)], (len(yy), 1))
    r = dict(partidos=len(g), modelo=metr(PP, yy), base_frecuencias=metr(base, yy))
    con = g.odd_home.notna() & g.odd_draw.notna() & g.odd_away.notna()
    if con.any():
        gi = g[con]; yi = y[gi.index]
        O = gi[["odd_home", "odd_draw", "odd_away"]].to_numpy()
        imp = 1 / O; mk = imp / imp.sum(1, keepdims=True)
        r["con_cuotas"] = int(con.sum())
        r["modelo_mismos_partidos"] = metr(P[gi.index], yi)
        r["mercado"] = metr(mk, yi)
        r["mezcla_50_50"] = metr(0.5 * P[gi.index] + 0.5 * mk, yi)
        # apuestas de valor: 1 unidad cuando prob_modelo * cuota - 1 > umbral
        ap = {}
        for cuota_col, nombre in [(["odd_home", "odd_draw", "odd_away"], "bet365"), (["max_home", "max_draw", "max_away"], "mejor_cuota")]:
            O2 = gi[cuota_col].to_numpy()
            for u in [0.0, 0.05, 0.10, 0.20]:
                ev = P[gi.index] * O2 - 1
                sel = ev > u
                gan = np.where(np.eye(3)[yi].astype(bool), O2 - 1, -1.0)
                n = int(np.nansum(sel)); g_ = float(np.nansum(gan[sel]))
                ap[f"{nombre}_umbral_{int(u*100)}"] = dict(apuestas=n, ganancia_u=round(g_, 1), roi=round(g_ / n, 4) if n else None)
        r["apuestas_valor_1x2"] = ap
        # más / menos de 2.5 goles con cuota Bet365
        ou = gi.odd_over25.notna() & gi.odd_under25.notna()
        if ou.any():
            go = gi[ou]; over = (go.fthg + go.ftag > 2.5).to_numpy()
            po = go.p_over25.to_numpy()
            io, iu = 1 / go.odd_over25.to_numpy(), 1 / go.odd_under25.to_numpy()
            mo = io / (io + iu)
            ll = lambda q: float(-np.mean(np.where(over, np.log(q), np.log(1 - q))))
            res_ou = dict(partidos=int(ou.sum()), logloss_modelo=ll(np.clip(po, 1e-9, 1 - 1e-9)), logloss_mercado=ll(mo))
            for u in [0.0, 0.05, 0.10]:
                eo = po * go.odd_over25.to_numpy() - 1; eu = (1 - po) * go.odd_under25.to_numpy() - 1
                gan = np.concatenate([np.where(over, go.odd_over25 - 1, -1)[eo > u], np.where(~over, go.odd_under25 - 1, -1)[eu > u]])
                res_ou[f"umbral_{int(u*100)}"] = dict(apuestas=len(gan), roi=round(float(gan.mean()), 4) if len(gan) else None)
            r["mas_menos_25"] = res_ou
    # por temporada (log-loss modelo vs mercado), para ver si es estable
    por_temp = {}
    for t, gt in g.groupby("season"):
        e = dict(partidos=len(gt), modelo=round(metr(P[gt.index], y[gt.index])["logloss"], 4))
        c2 = gt.odd_home.notna() & gt.odd_draw.notna() & gt.odd_away.notna()
        if c2.any():
            O = gt[c2][["odd_home", "odd_draw", "odd_away"]].to_numpy(); imp = 1 / O
            e["mercado"] = round(metr(imp / imp.sum(1, keepdims=True), y[gt[c2].index])["logloss"], 4)
        por_temp[str(t)] = e
    r["por_temporada"] = por_temp
    res[liga] = r

json.dump(res, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
for liga, r in res.items():
    print(f"\n== {liga} ({r['partidos']} partidos)")
    print(" modelo   ", r["modelo"]); print(" base     ", r["base_frecuencias"])
    if "mercado" in r:
        print(" modelo*  ", r["modelo_mismos_partidos"]); print(" mercado  ", r["mercado"]); print(" mezcla   ", r["mezcla_50_50"])
        for k, v in r["apuestas_valor_1x2"].items(): print("  ", k, v)
        print("  O/U", r.get("mas_menos_25"))
