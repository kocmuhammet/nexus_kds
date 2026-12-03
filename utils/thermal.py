"""Soğuk zincir termal modeli: Newton ısınma yasası (zamana bağlı)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def simulate(t0: float, t_amb: float, tau_h: float, schedule: list[dict], dwell_mult: float = 3.0,
             wait_mult: float = 1.0, dt_min: float = 1.0) -> pd.DataFrame:
    """Ürün sıcaklığını zaman içinde hesaplar.

    T(t+dt) = T_amb - (T_amb - T(t)) * exp(-dt * k / tau)
      k = 1 yolda ve beklemede, k = dwell_mult teslimat (kapı açık) anında.
    schedule öğeleri: travel, wait, service (dakika)
    """
    t, temp = 0.0, float(t0)
    rows = [(0.0, temp)]

    def advance(dur, mult):
        nonlocal t, temp
        if dur <= 1e-9:
            return
        steps = max(1, int(math.ceil(dur / dt_min)))
        dt = dur / steps
        for _ in range(steps):
            temp = t_amb - (t_amb - temp) * math.exp(-dt * mult / (tau_h * 60.0))
            t += dt
            rows.append((t, temp))

    for s in schedule:
        advance(s["travel"], 1.0)
        advance(s["wait"], wait_mult)
        advance(s["service"], dwell_mult)
    return pd.DataFrame(rows, columns=["dk", "sicaklik"])


def temp_at(df: pd.DataFrame, minute: float) -> float:
    return float(np.interp(minute, df["dk"].values, df["sicaklik"].values))
