"""Modelo Dixon-Coles (ataque/defensa por equipo, localía y corrección de marcadores bajos).
Copiado de apuestas/modelo/dixon_coles.py, que tiene la prueba walk-forward."""
import math
import numpy as np
from scipy.optimize import minimize
from scipy.stats import poisson

VENTANA_DIAS, VIDA_MEDIA, RIDGE, MAXG = 3 * 365, 240.0, 2.0, 10  # ajuste con mejor log-loss en la prueba


def ajustar(df, ref):
    equipos = sorted(set(df.home_team) | set(df.away_team))
    idx = {t: i for i, t in enumerate(equipos)}
    n = len(equipos)
    h = df.home_team.map(idx).to_numpy(); a = df.away_team.map(idx).to_numpy()
    x = df.fthg.to_numpy(float); y = df.ftag.to_numpy(float)
    w = np.exp(-math.log(2) / VIDA_MEDIA * (ref - df.date).dt.days.to_numpy())

    def nll(p):
        mu, hfa, att, dfn = p[0], p[1], p[2:2 + n], p[2 + n:]
        lh = mu + hfa + att[h] - dfn[a]; la = mu + att[a] - dfn[h]
        eh, ea = np.exp(lh), np.exp(la)
        f = -np.sum(w * (x * lh - eh + y * la - ea)) + RIDGE * (att @ att + dfn @ dfn)
        rh, ra = w * (x - eh), w * (y - ea)  # gradiente
        g = np.empty_like(p)
        g[0] = -(rh.sum() + ra.sum()); g[1] = -rh.sum()
        ga = -(np.bincount(h, rh, n) + np.bincount(a, ra, n)) + 2 * RIDGE * att
        gd = (np.bincount(a, rh, n) + np.bincount(h, ra, n)) + 2 * RIDGE * dfn
        g[2:2 + n], g[2 + n:] = ga, gd
        return f, g

    p0 = np.zeros(2 + 2 * n); p0[0] = math.log(max(y.mean(), 0.3))
    r = minimize(nll, p0, jac=True, method="L-BFGS-B")
    p = r.x
    mu, hfa, att, dfn = p[0], p[1], p[2:2 + n], p[2 + n:]
    eh = np.exp(mu + hfa + att[h] - dfn[a]); ea = np.exp(mu + att[a] - dfn[h])
    # rho de Dixon-Coles por búsqueda en grilla
    best, rho = -1e18, 0.0
    for r_ in np.linspace(-0.2, 0.1, 31):
        tau = np.ones_like(x)
        m00, m01, m10, m11 = (x == 0) & (y == 0), (x == 0) & (y == 1), (x == 1) & (y == 0), (x == 1) & (y == 1)
        tau[m00] = 1 - eh[m00] * ea[m00] * r_; tau[m01] = 1 + eh[m01] * r_
        tau[m10] = 1 + ea[m10] * r_; tau[m11] = 1 - r_
        if (tau <= 0).any():
            continue
        ll = np.sum(w * np.log(tau))
        if ll > best:
            best, rho = ll, r_
    return dict(idx=idx, mu=mu, hfa=hfa, att=att, dfn=dfn, rho=rho)


def predecir(m, local, visit):
    i, j = m["idx"].get(local), m["idx"].get(visit)
    # equipo sin historia reciente (recién ascendido): se le asume un poco por debajo del promedio
    ai, di = (m["att"][i], m["dfn"][i]) if i is not None else (-0.15, -0.15)
    aj, dj = (m["att"][j], m["dfn"][j]) if j is not None else (-0.15, -0.15)
    lh = math.exp(m["mu"] + m["hfa"] + ai - dj); la = math.exp(m["mu"] + aj - di)
    g = np.arange(MAXG + 1)
    M = np.outer(poisson.pmf(g, lh), poisson.pmf(g, la))
    r = m["rho"]
    M[0, 0] *= 1 - lh * la * r; M[0, 1] *= 1 + lh * r; M[1, 0] *= 1 + la * r; M[1, 1] *= 1 - r
    M /= M.sum()
    tot = np.add.outer(g, g)
    return dict(lam_h=lh, lam_a=la, p_h=np.tril(M, -1).sum(), p_d=np.trace(M), p_a=np.triu(M, 1).sum(),
                p_over25=M[tot > 2.5].sum(), p_btts=M[1:, 1:].sum(),
                marcador=f"{np.unravel_index(M.argmax(), M.shape)[0]}-{np.unravel_index(M.argmax(), M.shape)[1]}")


