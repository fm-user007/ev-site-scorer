"""
Build the real data layers for the EV charging site scorer (v3).

Run once (Google Colab is easiest), then copy the files in data/ next to app.py.

    pip install geopandas pygris requests
    CENSUS_KEY=your_key python build_data.py --afdc afdc_chicago.csv --idot idot_aadt_chicago_2025.geojson

Free Census key (arrives by email in a few minutes): https://api.census.gov/data/key_signup.html

Outputs (all small, safe to commit):
    data/chargers.csv            AFDC open public stations: lat, lon, ports, l2_ports, dc_ports, network, open_date
    data/traffic_points.csv      IDOT AADT sampled every 150 m along each road segment
    data/tracts.csv              one row per Chicago census tract: centroid, population, housing, income, jobs
    data/community_areas.geojson   the 77 official community areas (search by neighbourhood, labels)
    data/chicago_boundary.geojson  city outline on land, used to reject points outside Chicago or in the lake
    data/build_log.txt           counts and checks, to paste into the report
"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

OUT = "data"
UTM = "EPSG:26916"  # UTM zone 16N, metres; correct for distances in Chicago
LOG = []


def log(*parts):
    msg = " ".join(str(p) for p in parts)
    print(msg)
    LOG.append(msg)


# ----------------------------------------------------------------------------- AFDC
def build_chargers(path):
    df = pd.read_csv(path, low_memory=False)
    n0 = len(df)
    if "Fuel Type Code" in df:
        df = df[df["Fuel Type Code"] == "ELEC"]
    if "Status Code" in df:
        df = df[df["Status Code"] == "E"]              # E = open
    if "Access Code" in df:
        df = df[df["Access Code"].str.lower() == "public"]
    for c in ("EV Level1 EVSE Num", "EV Level2 EVSE Num", "EV DC Fast Count"):
        df[c] = pd.to_numeric(df.get(c), errors="coerce").fillna(0)
    out = pd.DataFrame({
        "name": df["Station Name"],
        "lat": df["Latitude"].astype(float),
        "lon": df["Longitude"].astype(float),
        "l2_ports": (df["EV Level1 EVSE Num"] + df["EV Level2 EVSE Num"]).astype(int),
        "dc_ports": df["EV DC Fast Count"].astype(int),
        "network": df.get("EV Network", ""),
        "open_date": pd.to_datetime(df.get("Open Date"), errors="coerce").dt.strftime("%Y-%m-%d"),
    })
    out["ports"] = out.l2_ports + out.dc_ports
    out = out.dropna(subset=["lat", "lon"]).reset_index(drop=True)
    log(f"AFDC: {n0} rows read, {len(out)} open public EV stations kept")
    log(f"AFDC: {int((out.dc_ports > 0).sum())} stations with DC fast ({int(out.dc_ports.sum())} ports), "
        f"{int((out.l2_ports > 0).sum())} with Level 2 ({int(out.l2_ports.sum())} ports)")
    log(f"AFDC: {int(out.open_date.isna().sum())} stations without an open date")
    return out


# ----------------------------------------------------------------------------- IDOT
def build_traffic(path, step_m=150):
    import geopandas as gpd
    g = gpd.read_file(path)
    g = g[g.geometry.notna() & ~g.geometry.is_empty].copy()
    g["AADT"] = pd.to_numeric(g["AADT"], errors="coerce")
    g = g[g["AADT"] > 0].to_crs(UTM)
    rows = []
    for geom, aadt, yr, road in zip(g.geometry, g["AADT"], g.get("AADT_YR", np.nan), g.get("ROAD_NAME", "")):
        n = max(1, int(geom.length // step_m))
        for d in np.linspace(0, geom.length, n + 1):
            p = geom.interpolate(d)
            rows.append((p.x, p.y, aadt, yr, road))
    pts = gpd.GeoDataFrame(rows, columns=["x", "y", "aadt", "aadt_yr", "road"],
                           geometry=gpd.points_from_xy([r[0] for r in rows], [r[1] for r in rows]), crs=UTM)
    pts = pts.to_crs("EPSG:4326")
    out = pd.DataFrame({"lat": pts.geometry.y.round(6), "lon": pts.geometry.x.round(6),
                        "aadt": pts.aadt.astype(int), "aadt_yr": pts.aadt_yr, "road": pts.road})
    log(f"IDOT: {len(g)} segments with a count, sampled into {len(out)} points every {step_m} m")
    log(f"IDOT: median segment AADT {g['AADT'].median():,.0f}, max {g['AADT'].max():,.0f}")
    return out


# ----------------------------------------------------------------------------- Census
MULTI_UNIT = ["B25032_007E", "B25032_008E", "B25032_009E", "B25032_010E",   # owner-occupied, 5+ units
              "B25032_018E", "B25032_019E", "B25032_020E", "B25032_021E"]   # renter-occupied, 5+ units


def acs(year, variables, county, key):
    import requests
    r = requests.get(f"https://api.census.gov/data/{year}/acs/acs5",
                     params={"get": ",".join(variables), "for": "tract:*",
                             "in": f"state:17 county:{county}", "key": key}, timeout=120)
    if r.status_code != 200 or not r.text.strip().startswith("["):
        raise SystemExit(f"Census API refused the request ({r.status_code}): {r.text[:300]}\n"
                         "Check CENSUS_KEY. Free key: https://api.census.gov/data/key_signup.html")
    rows = r.json()
    return pd.DataFrame(rows[1:], columns=rows[0])


def build_tracts(key, acs_year=2024, tiger_year=2023):
    import geopandas as gpd
    from pygris import tracts, places
    tr = tracts(state="IL", county=["031", "043"], year=tiger_year)       # Cook + DuPage
    city = places(state="IL", year=tiger_year)
    city = city[city["NAME"] == "Chicago"].to_crs("EPSG:4326")
    outline = city.geometry.union_all()
    tr = tr.to_crs("EPSG:4326")
    tr = tr[tr.representative_point().within(outline)].copy()
    tr["GEOID"] = tr["GEOID"].astype(str)
    tr["area_mi2"] = tr["ALAND"] / 2_589_988
    rp = tr.representative_point()
    tr["lat"], tr["lon"] = rp.y.round(6), rp.x.round(6)
    log(f"Census: {len(tr)} tracts with their centre inside Chicago")

    vars_ = ["B01003_001E", "B19013_001E", "B25032_001E"] + MULTI_UNIT
    parts = [acs(acs_year, vars_, c, key) for c in ("031", "043")]
    a = pd.concat(parts, ignore_index=True)
    a["GEOID"] = a["state"] + a["county"] + a["tract"]
    a[vars_] = a[vars_].apply(pd.to_numeric, errors="coerce")
    a.loc[a["B19013_001E"] < 0, "B19013_001E"] = np.nan                 # negative = suppressed
    a["multi_unit"] = a[MULTI_UNIT].sum(axis=1) / a["B25032_001E"].replace(0, np.nan)
    a = a.rename(columns={"B01003_001E": "population", "B19013_001E": "median_income",
                          "B25032_001E": "households"})[["GEOID", "population", "median_income",
                                                         "households", "multi_unit"]]

    jobs = None
    for y in (2023, 2022, 2021):
        try:
            w = pd.read_csv(f"https://lehd.ces.census.gov/data/lodes/LODES8/il/wac/il_wac_S000_JT00_{y}.csv.gz",
                            usecols=["w_geocode", "C000"], dtype={"w_geocode": str})
            w["GEOID"] = w["w_geocode"].str[:11]
            jobs = w.groupby("GEOID", as_index=False)["C000"].sum().rename(columns={"C000": "jobs"})
            log(f"LEHD: jobs from {y}")
            break
        except Exception as e:  # noqa: BLE001
            print("LEHD", y, "not available:", e)
    if jobs is None:
        raise SystemExit("Could not download LEHD job counts.")

    t = (tr[["GEOID", "lat", "lon", "area_mi2"]].merge(a, on="GEOID", how="left")
         .merge(jobs, on="GEOID", how="left"))
    t["jobs"] = t["jobs"].fillna(0)
    t = t[t["area_mi2"] > 0.01]
    t["pop_density"] = (t["population"] / t["area_mi2"]).round(0)
    t["jobs_density"] = (t["jobs"] / t["area_mi2"]).round(0)
    t["multi_unit"] = t["multi_unit"].round(3)
    # Tracts with no residents (parks, airport) keep jobs but get no housing values
    log(f"Census: population {int(t.population.sum()):,}; missing median income in "
        f"{int(t.median_income.isna().sum())} tracts; missing housing share in {int(t.multi_unit.isna().sum())}")
    log(f"Census: median tract density {t.pop_density.median():,.0f} people/mi2, "
        f"median multi-unit share {t.multi_unit.median():.0%}")
    boundary = gpd.GeoSeries([outline.simplify(0.0005)], crs="EPSG:4326")
    return t.reset_index(drop=True), boundary


# ----------------------------------------------------------------------------- community areas
AREA_SOURCES = [  # City of Chicago "Boundaries - Community Areas", drawn along the shoreline (no lake water)
    "https://data.cityofchicago.org/api/geospatial/cauq-8yn6?method=export&format=GeoJSON",
    "https://raw.githubusercontent.com/thisisdaryn/data/master/geo/chicago/Comm_Areas.geojson",  # mirror
]


def build_areas():
    """77 community areas + the city outline on land. Replaces the Census place outline, which follows
    the legal city limits and therefore includes part of Lake Michigan."""
    import geopandas as gpd
    for url in AREA_SOURCES:
        try:
            g = gpd.read_file(url)
            break
        except Exception as e:  # noqa: BLE001
            print("Community areas not available from", url, e)
    else:
        raise SystemExit("Could not download Chicago community areas.")
    g = g.to_crs("EPSG:4326")
    g["name"] = g["community"].str.title().str.replace("Ohare", "O'Hare").str.replace("Mckinley", "McKinley")
    g["number"] = g.get("area_numbe", g.get("area_num_1"))
    g["geometry"] = g.geometry.buffer(0).simplify(0.00015, preserve_topology=True)
    g[["name", "number", "geometry"]].to_file(f"{OUT}/community_areas.geojson", driver="GeoJSON")
    gpd.GeoDataFrame(geometry=[g.union_all().buffer(0)], crs="EPSG:4326").to_file(
        f"{OUT}/chicago_boundary.geojson", driver="GeoJSON")
    log(f"Community areas: {len(g)} written; city outline follows the shoreline")


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--afdc", default="afdc_chicago.csv")
    ap.add_argument("--idot", default="idot_aadt_chicago_2025.geojson")
    ap.add_argument("--skip-census", action="store_true", help="only rebuild AFDC and IDOT")
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    build_chargers(args.afdc).to_csv(f"{OUT}/chargers.csv", index=False)
    build_traffic(args.idot).to_csv(f"{OUT}/traffic_points.csv", index=False)

    if not args.skip_census:
        key = os.environ.get("CENSUS_KEY", "").strip()
        if not key:
            sys.exit("Set CENSUS_KEY first (free: https://api.census.gov/data/key_signup.html)")
        t, boundary = build_tracts(key)
        t.to_csv(f"{OUT}/tracts.csv", index=False)
    build_areas()   # also writes chicago_boundary.geojson (land only)

    with open(f"{OUT}/build_log.txt", "w") as f:
        f.write("\n".join(LOG) + "\n")
    print("Done. Files written to", OUT)


if __name__ == "__main__":
    main()
