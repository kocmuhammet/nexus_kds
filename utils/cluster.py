"""Kümeleme yardımcıları (K-Means, dengeleme, varyans ayrıştırma)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score


def to_km(lat, lon, lat0, lon0):
    x = (np.asarray(lon) - lon0) * 111.320 * math.cos(math.radians(lat0))
    y = (np.asarray(lat) - lat0) * 110.574
    return x, y


def from_km(x, y, lat0, lon0):
    lat = lat0 + np.asarray(y) / 110.574
    lon = lon0 + np.asarray(x) / (111.320 * math.cos(math.radians(lat0)))
    return lat, lon


def evaluate_k(X, kmax=10, seed=42) -> pd.DataFrame:
    rows = []
    for k in range(2, min(kmax, len(X) - 1) + 1):
        km = KMeans(n_clusters=k, random_state=seed, n_init=10).fit(X)
        rows.append({"k": k, "WSS (inertia)": float(km.inertia_),
                     "Silhouette": float(silhouette_score(X, km.labels_))})
    return pd.DataFrame(rows)


def rebalance(X, labels, centers, tolerance=0.10):
    """Kümeleri üst sınıra (ceil(N/k*(1+tol))) çeker: taşan kümeden, en az 'pişmanlık' maliyetiyle nokta taşır."""
    n, k = len(X), len(centers)
    cap = int(math.ceil(n / k * (1 + tolerance)))
    labels = np.array(labels).copy()
    d = np.linalg.norm(X[:, None, :] - centers[None, :, :], axis=2)
    for _ in range(n * k):
        sizes = np.bincount(labels, minlength=k)
        over = [c for c in range(k) if sizes[c] > cap]
        if not over:
            break
        c = max(over, key=lambda q: sizes[q])
        best = None
        for i in np.where(labels == c)[0]:
            for c2 in range(k):
                if c2 == c or sizes[c2] >= cap:
                    continue
                regret = d[i, c2] - d[i, c]
                if best is None or regret < best[0]:
                    best = (regret, i, c2)
        if best is None:
            break
        labels[best[1]] = best[2]
    return labels


def variance_decomposition(X, labels) -> dict:
    """Toplam kareler toplamını (TSS) küme içi (WSS) ve kümeler arası (BSS) olarak ayrıştırır."""
    X = np.asarray(X, float)
    mu = X.mean(axis=0)
    tss = float(((X - mu) ** 2).sum())
    wss = 0.0
    for c in np.unique(labels):
        P = X[labels == c]
        wss += float(((P - P.mean(axis=0)) ** 2).sum())
    bss = tss - wss
    return {"TSS": tss, "WSS": wss, "BSS": bss, "R2": bss / tss if tss > 0 else 0.0}


def imbalance_cv(sizes) -> float:
    s = np.asarray(sizes, float)
    return float(s.std() / s.mean()) if s.mean() > 0 else 0.0
