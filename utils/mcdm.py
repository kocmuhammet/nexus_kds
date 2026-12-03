"""Çok kriterli karar verme (MCDM) çekirdeği.

İçerik
------
* AHP  : ikili karşılaştırma matrisi -> özvektör ağırlıkları + tutarlılık oranı (CR)
* TOPSIS : fayda/maliyet kriteri ayrımı ve elenen (uygun olmayan) alternatif desteği
* Duyarlılık analizi : bir kriterin ağırlığı değişince sıralama nasıl değişir?
* Monte Carlo : ağırlık belirsizliği altında "kazanma olasılığı"
"""
from __future__ import annotations

from itertools import combinations

import numpy as np

# Saaty (1980) rassal tutarlılık indeksleri
RI = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}


# --------------------------------------------------------------------------- AHP
def saaty_value(v: int) -> float:
    """Slider değerini (-8..+8) Saaty ölçeğine (1/9 .. 9) çevirir.

    v > 0  : soldaki kriter (v+1) kat daha önemli
    v < 0  : sağdaki kriter (|v|+1) kat daha önemli
    v == 0 : eşit önem
    """
    if v > 0:
        return float(v + 1)
    if v < 0:
        return 1.0 / (abs(v) + 1)
    return 1.0


def matrix_from_values(n: int, values) -> np.ndarray:
    """combinations(range(n), 2) sırasındaki slider değerlerinden ikili karşılaştırma matrisi kurar."""
    A = np.ones((n, n))
    for (i, j), v in zip(combinations(range(n), 2), values):
        a = saaty_value(int(round(v)))
        A[i, j] = a
        A[j, i] = 1.0 / a
    return A


def ahp(matrix) -> dict:
    """Özvektör yöntemiyle AHP ağırlıkları ve tutarlılık oranı."""
    A = np.asarray(matrix, dtype=float)
    n = A.shape[0]
    vals, vecs = np.linalg.eig(A)
    k = int(np.argmax(vals.real))
    w = np.abs(vecs[:, k].real)
    w = w / w.sum()
    lam = float(vals[k].real)
    ci = max((lam - n) / (n - 1), 0.0) if n > 1 else 0.0
    ri = RI.get(n, 1.49)
    cr = ci / ri if ri > 0 else 0.0
    return {"weights": w, "lambda_max": lam, "ci": float(ci), "cr": float(cr), "consistent": cr < 0.10}


# ------------------------------------------------------------------------- TOPSIS
def topsis(matrix, weights, benefit, mask=None) -> dict:
    """TOPSIS.

    matrix  : (m alternatif x n kriter)
    weights : n ağırlık (otomatik normalize edilir)
    benefit : n elemanlı bool; True = büyük iyi (fayda), False = küçük iyi (maliyet)
    mask    : m elemanlı bool; False olan alternatifler (kısıtı sağlamayan) hesaba katılmaz, skoru NaN olur
    """
    X = np.asarray(matrix, dtype=float)
    m, n = X.shape
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    ben = np.asarray(benefit, dtype=bool)
    mask = np.ones(m, dtype=bool) if mask is None else np.asarray(mask, dtype=bool)

    scores = np.full(m, np.nan)
    d_pos = np.full(m, np.nan)
    d_neg = np.full(m, np.nan)
    if mask.sum() == 0:
        return {"scores": scores, "d_pos": d_pos, "d_neg": d_neg, "mask": mask}

    Xs = X[mask]
    norm = np.sqrt((Xs ** 2).sum(axis=0))
    norm[norm == 0] = 1.0
    V = Xs / norm * w
    ideal = np.where(ben, V.max(axis=0), V.min(axis=0))
    anti = np.where(ben, V.min(axis=0), V.max(axis=0))
    dp = np.sqrt(((V - ideal) ** 2).sum(axis=1))
    dn = np.sqrt(((V - anti) ** 2).sum(axis=1))
    denom = dp + dn
    s = np.where(denom == 0, 0.5, dn / np.where(denom == 0, 1.0, denom))
    scores[mask] = s
    d_pos[mask] = dp
    d_neg[mask] = dn
    return {"scores": scores, "d_pos": d_pos, "d_neg": d_neg, "mask": mask}


def utility_matrix(matrix, benefit, mask=None) -> np.ndarray:
    """Radar grafiği için 0-1 arası performans (1 = o kriterde en iyi). Elenen satırlar NaN."""
    X = np.asarray(matrix, dtype=float)
    m, n = X.shape
    mask = np.ones(m, dtype=bool) if mask is None else np.asarray(mask, dtype=bool)
    U = np.full((m, n), np.nan)
    if mask.sum() == 0:
        return U
    Xs = X[mask]
    lo, hi = Xs.min(axis=0), Xs.max(axis=0)
    span = np.where(hi - lo == 0, 1.0, hi - lo)
    util = np.where(np.asarray(benefit, bool), (Xs - lo) / span, (hi - Xs) / span)
    util = np.where(hi - lo == 0, 1.0, util)
    U[mask] = util
    return U


def best_index(scores) -> int | None:
    s = np.asarray(scores, dtype=float)
    if np.all(np.isnan(s)):
        return None
    return int(np.nanargmax(s))


# --------------------------------------------------------------- Duyarlılık analizi
def _renormalize(w0: np.ndarray, k: int, new_wk: float) -> np.ndarray:
    others = [i for i in range(len(w0)) if i != k]
    w = np.empty_like(w0)
    w[k] = new_wk
    base = w0[others]
    w[others] = base / base.sum() * (1 - new_wk) if base.sum() > 0 else (1 - new_wk) / len(others)
    return w


def weight_sweep(matrix, weights, benefit, crit_idx, mask=None, steps=41):
    """Bir kriterin ağırlığını 0.02-0.98 arasında gezdirir (diğerleri orantılı küçülür/büyür).

    Dönüş: (grid, S) ; S[g, alternatif] = TOPSIS skoru
    """
    w0 = np.asarray(weights, float)
    w0 = w0 / w0.sum()
    grid = np.linspace(0.02, 0.98, steps)
    S = np.array([topsis(matrix, _renormalize(w0, crit_idx, g), benefit, mask)["scores"] for g in grid])
    return grid, S


def stability(matrix, weights, benefit, mask=None, resolution=0.01) -> list[dict]:
    """Her kriter için: birinci sıradaki alternatifi değiştiren en yakın ağırlık değeri."""
    w0 = np.asarray(weights, float)
    w0 = w0 / w0.sum()
    base = best_index(topsis(matrix, w0, benefit, mask)["scores"])
    out = []
    grid = np.arange(0.01, 1.0, resolution)
    for k in range(len(w0)):
        flips = []
        for g in grid:
            b = best_index(topsis(matrix, _renormalize(w0, k, g), benefit, mask)["scores"])
            if b is not None and b != base:
                flips.append((abs(g - w0[k]), g, b))
        if flips:
            _, g, b = min(flips)
            out.append({"kriter": k, "mevcut": float(w0[k]), "esik": float(g), "yeni_kazanan": int(b)})
        else:
            out.append({"kriter": k, "mevcut": float(w0[k]), "esik": None, "yeni_kazanan": None})
    return out


def monte_carlo_win_prob(matrix, weights, benefit, mask=None, n=1500, concentration=40.0, seed=7) -> np.ndarray:
    """Ağırlıkları Dirichlet dağılımıyla rastgele bozarak her alternatifin 1. gelme olasılığını bulur."""
    w0 = np.asarray(weights, float)
    w0 = w0 / w0.sum()
    m = np.asarray(matrix).shape[0]
    rng = np.random.default_rng(seed)
    W = rng.dirichlet(np.maximum(w0 * concentration, 1e-3), size=n)
    wins = np.zeros(m)
    for w in W:
        b = best_index(topsis(matrix, w, benefit, mask)["scores"])
        if b is not None:
            wins[b] += 1
    return wins / max(wins.sum(), 1)
