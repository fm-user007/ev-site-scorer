"""Fallback fake data (used only when data/ is missing, and for offline tests). Same columns as the real files."""
import numpy as np
import pandas as pd

LAT_MIN, LAT_MAX, LON_MIN, LON_MAX = 41.70, 41.98, -87.80, -87.52
LOOP = (41.8819, -87.6278)


def _lake_edge(lat):
    return -87.612 - 0.35 * (np.asarray(lat) - 41.88)


def _miles(lat1, lon1, lat2, lon2):
    m = np.radians((lat1 + lat2) / 2)
    return np.sqrt(((lat2 - lat1) * 69) ** 2 + ((lon2 - lon1) * 69 * np.cos(m)) ** 2)


def make_fake_chargers(seed=42, n=140):
    rng = np.random.default_rng(seed)
    pts = np.vstack([rng.normal(LOOP, [0.025, 0.02], (84, 2)),
                     rng.normal([41.95, -87.66], [0.02, 0.025], (28, 2)),
                     rng.uniform([LAT_MIN, LON_MIN], [LAT_MAX, LON_MAX], (n - 112, 2))])
    df = pd.DataFrame({"lat": pts[:, 0].clip(LAT_MIN, LAT_MAX), "lon": pts[:, 1].clip(LON_MIN, LON_MAX)})
    df["dc_ports"] = np.where(rng.random(len(df)) < 0.15, rng.integers(2, 8, len(df)), 0)
    df["l2_ports"] = rng.integers(1, 10, len(df))
    df["ports"] = df.dc_ports + df.l2_ports
    df["open_date"] = pd.to_datetime("2015-01-01") + pd.to_timedelta(rng.integers(0, 3900, len(df)), "D")
    df["open_date"] = df.open_date.dt.strftime("%Y-%m-%d")
    df["name"] = [f"Fake station {i}" for i in range(len(df))]
    return df[df.lon <= _lake_edge(df.lat)].reset_index(drop=True)


def make_fake_traffic(seed=7, n=400):
    rng = np.random.default_rng(seed)
    pts = rng.uniform([LAT_MIN, LON_MIN], [LAT_MAX, LON_MAX], (n, 2))
    d = _miles(pts[:, 0], pts[:, 1], *LOOP)
    aadt = (60000 * np.exp(-d / 6) + rng.uniform(4000, 14000, n)).round(-2)
    df = pd.DataFrame({"lat": pts[:, 0], "lon": pts[:, 1], "aadt": aadt.astype(int), "road": "Fake Rd"})
    return df[df.lon <= _lake_edge(df.lat)].reset_index(drop=True)


def make_fake_tracts(seed=11, rows=14, cols=11):
    rng = np.random.default_rng(seed)
    la, lo = np.meshgrid(np.linspace(LAT_MIN, LAT_MAX, rows), np.linspace(LON_MIN, LON_MAX, cols), indexing="ij")
    la, lo = la.ravel(), lo.ravel()
    keep = lo <= _lake_edge(la)
    la, lo = la[keep], lo[keep]
    d = _miles(la, lo, *LOOP)
    north = (la - LAT_MIN) / (LAT_MAX - LAT_MIN)
    return pd.DataFrame({
        "GEOID": [f"17031{800000 + i:06d}" for i in range(la.size)], "lat": la, "lon": lo,
        "population": rng.integers(800, 6000, la.size),
        "median_income": (45000 + 60000 * north + rng.normal(0, 12000, la.size)).clip(18000).round(-2),
        "multi_unit": np.clip(0.75 * np.exp(-d / 9) + 0.1 + rng.normal(0, 0.07, la.size), 0.05, 0.95).round(2),
        "pop_density": (26000 * np.exp(-d / 7) + rng.normal(0, 2500, la.size)).clip(1500).round(-2),
        "jobs": rng.integers(100, 9000, la.size),
        "jobs_density": (60000 * np.exp(-d / 3.5) + rng.uniform(1500, 9000, la.size)).round(-2),
        "grid_capacity": rng.uniform(0.15, 1.0, la.size).round(2),
        "heat_risk": np.clip(0.2 + 0.5 * np.exp(-d / 8) + rng.normal(0, 0.12, la.size), 0, 1).round(2),
        "flood_risk": rng.beta(1.2, 4.0, la.size).round(2),
    })
