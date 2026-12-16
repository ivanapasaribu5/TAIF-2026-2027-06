"""Statistical analysis utilities: Mean, Median, IQR, 95% Bootstrap CI, Spearman."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.stats import spearmanr


def summarize_metric(
    values: list[float],
    bootstrap_iterations: int = 1000,
    confidence_level: float = 0.95,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Mean, Median, IQR, and 95% percentile bootstrap CI."""
    n = len(values)
    if n == 0:
        return {
            "n": 0,
            "mean": None,
            "median": None,
            "iqr": None,
            "ci95_low": None,
            "ci95_high": None,
            "bootstrap_iterations": bootstrap_iterations,
            "sufficient": False,
        }

    arr = np.asarray(values, dtype=np.float64)
    mean_v = float(np.mean(arr))
    median_v = float(np.median(arr))
    q75, q25 = np.percentile(arr, [75, 25])
    iqr_v = float(q75 - q25)

    rng = np.random.default_rng(seed)
    if n == 1:
        ci_low, ci_high = mean_v, mean_v
    else:
        idx = rng.integers(0, n, size=(bootstrap_iterations, n))
        boot_means = np.mean(arr[idx], axis=1)
        alpha = (1.0 - confidence_level) / 2.0
        ci_low = float(np.percentile(boot_means, alpha * 100.0))
        ci_high = float(np.percentile(boot_means, (1.0 - alpha) * 100.0))

    return {
        "n": n,
        "mean": round(mean_v, 6),
        "median": round(median_v, 6),
        "iqr": round(iqr_v, 6),
        "ci95_low": round(ci_low, 6),
        "ci95_high": round(ci_high, 6),
        "bootstrap_iterations": bootstrap_iterations,
        "sufficient": True,
    }


def compute_spearman(
    x: list[float],
    y: list[float],
    min_samples: int = 10,
    label: str = "",
) -> dict[str, Any]:
    """Compute Spearman rank correlation with explicit sample-size sufficiency check."""
    n = min(len(x), len(y))
    if n < min_samples:
        return {
            "label": label,
            "n": n,
            "sufficient": False,
            "rho": None,
            "p_value": None,
            "note": f"Data tidak mencukupi untuk korelasi Spearman (n={n} < {min_samples}).",
        }
    res = spearmanr(x[:n], y[:n])
    rho = None if np.isnan(res.statistic) else round(float(res.statistic), 6)
    pval = None if np.isnan(res.pvalue) else round(float(res.pvalue), 6)
    return {
        "label": label,
        "n": n,
        "sufficient": True,
        "rho": rho,
        "p_value": pval,
        "note": "Korelasi Spearman dihitung dari data aktual." if rho is not None else "Varians nol; korelasi tidak terdefinisi.",
    }
