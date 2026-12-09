"""
Core logic for the EV charging site scorer (v3, real data).

Data: AFDC public chargers, IDOT traffic counts (AADT), Census ACS housing and income, Census LEHD jobs.
Build the files in data/ with build_data.py. If they are missing, the app falls back to the v2 fake data
and says so on screen.

Design rule: the LLM interprets and explains. The transparent scoring model decides the ranking.
"""
import json
import os
import re

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data")

LAT_MIN, LAT_MAX = 41.64, 42.03
LON_MIN, LON_MAX = -87.95, -87.52
LOOP = (41.8819, -87.6278)
MILES_PER_DEG_LAT = 69.0
TRAFFIC_RADIUS_MI = 0.25


def miles_between(lat1, lon1, lat2, lon2):
    """Equirectangular distance in miles. Error under 0.1% at city scale, so no projection is needed."""
    mean_lat = np.radians((np.asarray(lat1) + np.asarray(lat2)) / 2.0)
    dy = (np.asarray(lat2) - np.asarray(lat1)) * MILES_PER_DEG_LAT
    dx = (np.asarray(lon2) - np.asarray(lon1)) * MILES_PER_DEG_LAT * np.cos(mean_lat)
    return np.sqrt(dx ** 2 + dy ** 2)


# ----------------------------------------------------------------------------
# Site details and climate model (PLACEHOLDER ASSUMPTIONS, unchanged from v2)
# ----------------------------------------------------------------------------
PARKING_TYPES = {  # share of weather exposure removed. Assumed values.
    "Open surface lot": 0.0,
    "Canopy (partly covered)": 0.45,
    "Covered garage (unheated)": 0.65,
    "Underground or heated garage": 0.85,
}
CHARGER_TYPES = {  # how much cold hurts this use. DC fast is hit hardest; overnight Level 2 least.
    "Level 2, overnight": 0.25,
    "Level 2, daytime": 0.45,
    "DC fast": 0.80,
}
DEFAULT_PARKING = "Open surface lot"
DEFAULT_CHARGER = "DC fast"


def climate_score(parking, charger, heat_risk, flood_risk):
    """0-1, higher is better. Garages cut exposure; underground loses protection where flood risk is high."""
    protection = PARKING_TYPES.get(parking, 0.0)
    if parking == "Underground or heated garage":
        protection -= 0.6 * flood_risk
    elif parking == "Covered garage (unheated)":
        protection -= 0.2 * flood_risk
    exposure = float(np.clip(1.0 - protection, 0.0, 1.0))
    cold_pen = CHARGER_TYPES.get(charger, 0.5) * exposure
    heat_pen = 0.3 * heat_risk * exposure
    return float(np.clip(1.0 - cold_pen - heat_pen, 0.0, 1.0))


# ----------------------------------------------------------------------------
# Data
# ----------------------------------------------------------------------------
def _point_in_poly(lat, lon, rings):
    """Ray casting over a list of (lon, lat) rings. Avoids a shapely dependency in the app."""
    inside = False
    for ring in rings:
        xs, ys = ring[:, 0], ring[:, 1]
        x2, y2 = np.roll(xs, -1), np.roll(ys, -1)
        cross = ((ys > lat) != (y2 > lat)) & (lon < (x2 - xs) * (lat - ys) / (y2 - ys + 1e-12) + xs)
        inside ^= bool(cross.sum() % 2)
    return inside


def _load_boundary(path):
    with open(path) as f:
        gj = json.load(f)
    geom = gj["features"][0]["geometry"]
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    return [np.array(ring) for poly in polys for ring in poly]


class Data:
    """Loads the real layers from data/. `charger_cutoff` keeps only chargers opened before that date
    (used by the backtest in evaluate.py)."""

    def __init__(self, data_dir=DATA_DIR, charger_cutoff=None):
        need = ["chargers.csv", "traffic_points.csv", "tracts.csv"]
        self.is_real = all(os.path.exists(os.path.join(data_dir, f)) for f in need)
        # Layers we could not source in time: neutral value, no effect on the ranking, flagged in the UI
        self.available = {"grid_capacity": False, "heat_risk": False, "flood_risk": False}
        if self.is_real:
            self.chargers = pd.read_csv(os.path.join(data_dir, "chargers.csv"))
            if charger_cutoff is not None:
                od = pd.to_datetime(self.chargers.open_date, errors="coerce")
                self.chargers = self.chargers[od < pd.Timestamp(charger_cutoff)].reset_index(drop=True)
            self.traffic = pd.read_csv(os.path.join(data_dir, "traffic_points.csv"))
            self.tracts = pd.read_csv(os.path.join(data_dir, "tracts.csv"), dtype={"GEOID": str})
            bpath = os.path.join(data_dir, "chicago_boundary.geojson")
            self.boundary = _load_boundary(bpath) if os.path.exists(bpath) else None
        else:
            from fake_data import make_fake_chargers, make_fake_traffic, make_fake_tracts
            self.chargers, self.traffic, self.tracts = make_fake_chargers(), make_fake_traffic(), make_fake_tracts()
            self.boundary = None
            self.available = {"grid_capacity": True, "heat_risk": True, "flood_risk": True}

        self._ch = (self.chargers.lat.values, self.chargers.lon.values)
        self._dc = self.chargers.dc_ports.values > 0
        self._tr = (self.traffic.lat.values, self.traffic.lon.values, self.traffic.aadt.values)
        self._ce = (self.tracts.lat.values, self.tracts.lon.values)

        keep = (self.tracts.population.fillna(0) > 0) | (self.tracts.jobs.fillna(0) > 0)
        self.candidates = self.tracts.loc[keep, ["GEOID", "lat", "lon"]].reset_index(drop=True)
        feats = pd.DataFrame([self.point_features(r.lat, r.lon) for r in self.candidates.itertuples()])
        self.candidates = pd.concat([self.candidates, feats], axis=1)
        cols = ["traffic", "ev_proxy", "chargers_1mi", "dc_1mi", "l2_1mi", "grid_capacity",
                "pop_density", "multi_unit", "jobs_density"]
        # 5th-95th percentile scaling: expressways (up to ~344,000 vehicles/day) would otherwise squash
        # every ordinary street to the bottom of the traffic scale
        self.ranges = {c: (np.nanpercentile(feats[c], 5), np.nanpercentile(feats[c], 95)) for c in cols}

    def point_features(self, lat, lon):
        d_ch = miles_between(lat, lon, *self._ch)
        d_tr = miles_between(lat, lon, self._tr[0], self._tr[1])
        d_ce = miles_between(lat, lon, *self._ce)
        near = d_tr <= TRAFFIC_RADIUS_MI
        if near.any():  # busiest counted road within a quarter mile
            road_idx = int(np.flatnonzero(near)[int(np.argmax(self._tr[2][near]))])
        else:           # otherwise the nearest counted road
            road_idx = int(np.argmin(d_tr))
        traffic = float(self._tr[2][road_idx])
        cell = self.tracts.iloc[int(np.argmin(d_ce))]
        within = d_ch <= 1.0
        g = lambda c, default=np.nan: float(cell[c]) if c in cell and pd.notna(cell[c]) else default
        return {
            "tract": str(cell.get("GEOID", "")),
            "nearest_charger_mi": float(d_ch.min()) if len(d_ch) else np.nan,
            "nearest_dc_mi": float(d_ch[self._dc].min()) if self._dc.any() else np.nan,
            "chargers_1mi": int(within.sum()),
            "dc_1mi": int((within & self._dc).sum()),
            "l2_1mi": int((within & ~self._dc).sum()),
            "traffic": traffic,
            "busiest_road": str(self.traffic.road.iloc[road_idx]) if "road" in self.traffic else "",
            "ev_proxy": g("median_income"),
            "grid_capacity": g("grid_capacity", 0.5),
            "pop_density": g("pop_density", 0.0),
            "multi_unit": g("multi_unit"),
            "jobs_density": g("jobs_density", 0.0),
            "heat_risk": g("heat_risk", 0.0),
            "flood_risk": g("flood_risk", 0.0),
        }


def inside_service_area(lat, lon, data=None):
    if not (LAT_MIN <= lat <= LAT_MAX and LON_MIN <= lon <= LON_MAX):
        return False
    if data is not None and data.boundary is not None:
        return _point_in_poly(lat, lon, data.boundary)
    return True


# ----------------------------------------------------------------------------
# Scoring: hard requirements first, then a transparent weighted model
# ----------------------------------------------------------------------------
FACTORS = ["traffic", "ev_proxy", "no_home", "daytime", "competition", "grid_capacity", "climate"]
LABELS = {
    "traffic": "traffic nearby",
    "ev_proxy": "likely EV ownership",
    "no_home": "need for public charging",
    "daytime": "daytime activity",
    "competition": "few competing chargers",
    "grid_capacity": "grid capacity",
    "climate": "climate resilience",
}
GROUPS = [("Demand", ["traffic", "ev_proxy", "no_home", "daytime"]),
          ("Supply and site", ["competition", "grid_capacity", "climate"])]
HELP = {
    "traffic": "Highest IDOT daily traffic count within a quarter mile.",
    "ev_proxy": "Median household income of the tract (Census ACS). A proxy: EV owners skew to higher incomes. "
                "Tract-level EV registrations are not public.",
    "no_home": "Share of homes in buildings with 5+ units, plus population density (Census ACS). "
               "These drivers are less likely to charge at home.",
    "daytime": "Jobs per square mile (Census LEHD), for charging while people work or shop.",
    "competition": "Public charger sites within one mile (AFDC). Counts DC fast sites when you plan DC fast, "
                   "Level 2 sites otherwise.",
    "grid_capacity": "Not available yet: ComEd's capacity map cannot be exported. Every site gets the same "
                     "neutral value, so this weight does not change the ranking.",
    "climate": "Uses the parking and charger type you pick. Local heat and flood layers are not loaded yet.",
}
ROLE_WEIGHTS = {  # percent; editable in the app
    "Fleet operator": {"traffic": 25, "ev_proxy": 10, "no_home": 5, "daytime": 10, "competition": 20,
                       "grid_capacity": 20, "climate": 10},
    "City / municipality": {"traffic": 10, "ev_proxy": 15, "no_home": 25, "daytime": 5, "competition": 25,
                            "grid_capacity": 10, "climate": 10},
    "Property owner": {"traffic": 20, "ev_proxy": 20, "no_home": 10, "daytime": 15, "competition": 15,
                       "grid_capacity": 10, "climate": 10},
}
FLOOD_EXCLUDE_AT = 0.7


def _scale(v, rng):
    lo, hi = rng
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return 0.5  # missing value: neutral rather than best or worst
    return float(np.clip((v - lo) / (hi - lo + 1e-9), 0, 1))


def factor_parts(data, f, parking, charger):
    """All factors on a 0-1 scale (1 = better)."""
    comp_key = "dc_1mi" if charger == "DC fast" else "l2_1mi"
    mu = f["multi_unit"]
    return {
        "traffic": _scale(f["traffic"], data.ranges["traffic"]),
        "ev_proxy": _scale(f["ev_proxy"], data.ranges["ev_proxy"]),
        "no_home": 0.6 * _scale(mu, data.ranges["multi_unit"]) + 0.4 * _scale(f["pop_density"], data.ranges["pop_density"]),
        "daytime": _scale(f["jobs_density"], data.ranges["jobs_density"]),
        "competition": 1.0 - _scale(f[comp_key], data.ranges[comp_key]),
        "grid_capacity": _scale(f["grid_capacity"], data.ranges["grid_capacity"])
        if data.available["grid_capacity"] else 0.5,
        "climate": climate_score(parking, charger, f["heat_risk"], f["flood_risk"]),
    }


def check_requirements(f, req, data=None):
    """Return a list of reasons a location fails the hard requirements (empty list = passes)."""
    why = []
    if f["traffic"] < req.get("min_traffic", 0):
        why.append(f"traffic below {req['min_traffic']:,.0f} vehicles per day")
    if f["chargers_1mi"] > req.get("max_chargers", 10 ** 6):
        why.append(f"more than {req['max_chargers']} charger sites within one mile")
    if data is None or data.available["grid_capacity"]:
        if f["grid_capacity"] < req.get("min_grid", 0):
            why.append(f"grid capacity below {req['min_grid']:.2f}")
    if req.get("exclude_flood") and f["flood_risk"] >= FLOOD_EXCLUDE_AT:
        why.append("high flood risk area")
    return why


def score_pool(data, points, weights, req=None, default_parking=DEFAULT_PARKING, default_charger=DEFAULT_CHARGER):
    """Score every point. Returns (passed, excluded) DataFrames. `passed` is ranked best to worst."""
    req = req or {}
    wsum = sum(weights.values()) or 1
    rows = []
    for p in points:
        parking = p.get("parking") or default_parking
        charger = p.get("charger") or default_charger
        f = p["_f"] if "_f" in p else data.point_features(p["lat"], p["lon"])
        parts = factor_parts(data, f, parking, charger)
        contrib = {k: parts[k] * weights[k] / wsum * 100 for k in FACTORS}
        informative = [k for k in FACTORS if not (k == "grid_capacity" and not data.available["grid_capacity"])]
        top2 = sorted(informative, key=contrib.get, reverse=True)[:2]
        rows.append({**{k: v for k, v in p.items() if k != "_f"}, "parking": parking, "charger": charger, **f,
                     "score": round(sum(contrib.values()), 1),
                     "why": " and ".join(LABELS[k] for k in top2),
                     "climate": parts["climate"],
                     "fails": check_requirements(f, req, data),
                     "_contrib": contrib, "_parts": parts})
    df = pd.DataFrame(rows)
    if df.empty:
        return df, df
    passed = df[df.fails.apply(len) == 0].sort_values("score", ascending=False).reset_index(drop=True)
    excluded = df[df.fails.apply(len) > 0].reset_index(drop=True)
    passed.insert(0, "rank", passed.index + 1)
    return passed, excluded


def stability(passed, weights, k, runs=300, seed=0):
    """Share of random weight variations (each weight scaled 0.5x to 1.5x) in which a location stays
    in the top k. Returns a list aligned with `passed`, or None if not meaningful."""
    n = len(passed)
    if n < 2 or k is None or k < 1 or k >= n:
        return None
    rng = np.random.default_rng(seed)
    parts = np.array([[r[f] for f in FACTORS] for r in passed["_parts"]])
    base = np.array([weights[f] for f in FACTORS], dtype=float)
    hits = np.zeros(n)
    for _ in range(runs):
        w = base * rng.uniform(0.5, 1.5, len(FACTORS))
        s = parts @ (w / (w.sum() or 1))
        hits[np.argsort(-s)[:k]] += 1
    return [float(x) for x in (hits / runs * 100).round(0)]


def tract_label(geoid):
    g = str(geoid)
    return f"Census tract {int(g[5:9])}.{g[9:]}" if len(g) == 11 else f"Area {g}"


def candidate_points(data, near=None, radius_mi=3.0):
    """Tract centres as candidate areas. Features are precomputed, so the area view is fast."""
    out = []
    feat_cols = [c for c in data.candidates.columns if c not in ("GEOID", "lat", "lon")]
    for r in data.candidates.itertuples(index=False):
        if near is not None and miles_between(r.lat, r.lon, near[0], near[1]) > radius_mi:
            continue
        f = {c: getattr(r, c) for c in feat_cols}
        out.append({"label": tract_label(r.GEOID), "lat": r.lat, "lon": r.lon, "_f": f})
    return out


# ----------------------------------------------------------------------------
# Geocoding
# ----------------------------------------------------------------------------
OFFLINE_GAZETTEER = {  # used only if the Census geocoder is unreachable
    "233 s wacker dr": (41.8789, -87.6359),
    "121 n lasalle st": (41.8832, -87.6324),
    "1060 w addison st": (41.9484, -87.6553),
    "2301 s dr martin luther king jr dr": (41.8493, -87.6170),
    "1901 w madison st": (41.8814, -87.6753),
    "5700 s cottage grove ave": (41.7907, -87.6063),
}


def geocode(address, use_census=True):
    """Return (lat, lon, source) or None. Tries the free US Census geocoder, then a tiny offline list."""
    addr = address.strip()
    if use_census:
        try:
            import requests
            r = requests.get(
                "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress",
                params={"address": addr if "chicago" in addr.lower() else addr + ", Chicago, IL",
                        "benchmark": "Public_AR_Current", "format": "json"}, timeout=8)
            matches = r.json()["result"]["addressMatches"]
            if matches:
                c = matches[0]["coordinates"]
                return c["y"], c["x"], "Census geocoder"
        except Exception:
            pass
    key = re.sub(r"[.,]", "", addr.lower()).split(" chicago")[0].strip()
    if key in OFFLINE_GAZETTEER:
        lat, lon = OFFLINE_GAZETTEER[key]
        return lat, lon, "offline sample list"
    return None


def local_candidates(data, center, radius_mi, max_points=150):
    """Candidate sites inside a circle: a regular grid of points plus tract centres, all inside Chicago.
    Spacing adapts so a 0.5-mile circle and a 5-mile circle both give a useful number of sites."""
    lat0, lon0 = center
    spacing = max(0.15, radius_mi * np.sqrt(np.pi / max_points))
    n = int(np.ceil(radius_mi / spacing))
    dlat = spacing / MILES_PER_DEG_LAT
    dlon = spacing / (MILES_PER_DEG_LAT * np.cos(np.radians(lat0)))
    out, seen = [], set()
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            lat, lon = lat0 + i * dlat, lon0 + j * dlon
            d = float(miles_between(lat0, lon0, lat, lon))
            if d > radius_mi or (i == 0 and j == 0) or not inside_service_area(lat, lon, data):
                continue
            f = data.point_features(lat, lon)
            road = f["busiest_road"].strip() or "unnamed road"
            label = f"Near {road} ({lat:.4f}, {lon:.4f})"
            if label in seen:
                continue
            seen.add(label)
            out.append({"label": label, "lat": lat, "lon": lon, "dist_mi": round(d, 2), "_f": f})
    for p in candidate_points(data, center, radius_mi):
        p["dist_mi"] = round(float(miles_between(lat0, lon0, p["lat"], p["lon"])), 2)
        out.append(p)
    return out


def spread_out(passed, n, min_sep_mi):
    """Best n sites, skipping any site closer than min_sep_mi to one already chosen,
    so the shortlist offers real alternatives instead of neighbouring points on one road."""
    chosen = []
    for i, r in passed.iterrows():
        if all(miles_between(r.lat, r.lon, passed.at[j, "lat"], passed.at[j, "lon"]) >= min_sep_mi for j in chosen):
            chosen.append(i)
        if len(chosen) == n:
            break
    return passed.loc[chosen]
