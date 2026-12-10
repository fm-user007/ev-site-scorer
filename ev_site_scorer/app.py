"""
EV charging site scorer for Chicago, v3 (real AFDC, IDOT and Census data; Claude for the language layers).
Run: pip install -r requirements.txt, then streamlit run app.py
"""
import pandas as pd
import streamlit as st
import folium

from scoring import (Data, ROLE_WEIGHTS, FACTORS, LABELS, GROUPS, HELP, PARKING_TYPES, CHARGER_TYPES,
                     DEFAULT_PARKING, DEFAULT_CHARGER, score_pool, stability, candidate_points,
                     local_candidates, spread_out, geocode, inside_service_area)
import llm

try:
    from streamlit_folium import st_folium
    HAS_MAP = True
except ImportError:
    HAS_MAP = False

st.set_page_config(page_title="EV charging site scorer: Chicago", layout="wide")


@st.cache_resource
def get_data():
    return Data()


data = get_data()
ss = st.session_state
for k, v in {"role": "Fleet operator", "points": [], "n": 5, "near": None, "near_name": None, "anchor": None, "area": None, "clarify": None,
             "radius": 1.0, "last_click": None, "messages": [], "parking": DEFAULT_PARKING,
             "charger": DEFAULT_CHARGER}.items():
    ss.setdefault(k, v)


# ---------------------------------------------------------------- actions (callbacks)
def do_interpret():
    ss.messages = []
    out, src = llm.interpret(ss.get("request_text", ""), use_llm=ss.get("use_llm", True), area_names=data.area_names)
    if not out.get("is_request", True):
        # Not a usable request: show nothing ranked, ask the user to clarify instead
        ss.clarify = out.get("clarification") or llm.CLARIFY
        return
    ss.clarify = None
    for key in ("role", "parking", "charger"):
        if out[key]:
            ss[key] = out[key]
    if out["n"]:
        ss.n = out["n"]
    near, name, how, area = llm.resolve_near(out, lambda a: geocode(a, ss.get("use_census", True)), data)
    ss.area = area
    if near and not inside_service_area(near[0], near[1], data):
        ss.messages.append(("warning", f"“{name}” is outside the City of Chicago; showing all of Chicago."))
        near = None
    elif out["near"] and not near:
        ss.messages.append(("warning", f"Could not place “{out['near']}”; showing all of Chicago."))
    ss.near, ss.near_name, ss.points = near, name if near else None, []
    ss.anchor = ({"label": f"📍 {name}", "lat": near[0], "lon": near[1], "dist_mi": 0.0}
                 if near and out.get("near_is_street_address") else None)
    if area:
        ss.radius = min(5.0, round(data.area(area)["extent_mi"] * 4) / 4 + 0.25)
    elif near:
        ss.radius = float(out["radius_mi"] or (1.0 if ss.anchor else 2.0 if src == "LLM" else 3.0))
    area = (f"inside the {area} community area (official city boundary)" if area else
            f"within {ss.radius:g} mi of {name} (located by {how})" if near else "all of Chicago")
    ss.messages.append(("info", f"Request read by {'Claude' if src == 'LLM' else 'the rule-based reader'}. "
                                f"Role: {ss.role}. Sites to show: {ss.n}. Area: {area}. "
                                f"Parking: {ss.parking}. Charger: {ss.charger}."))
    for note in out["notes"]:
        ss.messages.append(("warning", note))


def do_address():
    ss.messages = []
    ss.clarify = None
    addr = ss.get("address_text", "").strip()
    if not addr:
        ss.messages.append(("warning", "Type an address first."))
        return
    res = geocode(addr, use_census=ss.get("use_census", True))
    if not res:
        ss.messages.append(("error", "Address not found. Check the spelling, or click the point on the map instead."))
        return
    lat, lon, src = res
    if not inside_service_area(lat, lon, data):
        ss.messages.append(("error", "That address is outside the City of Chicago, which this tool covers."))
        return
    ss.points, ss.near, ss.near_name, ss.area = [], (lat, lon), addr, None
    ss.anchor = {"label": f"📍 {addr}", "lat": lat, "lon": lon, "dist_mi": 0.0}
    ss.messages.append(("info", f"Located with: {src}. Your address is scored against alternative sites within "
                                "the search radius you set below."))


def do_csv():
    ss.messages = []
    ss.clarify = None
    f = ss.get("csv_file")
    if f is None:
        ss.messages.append(("warning", "Upload a CSV with an 'address' column first."))
        return
    df = pd.read_csv(f)
    if "address" not in df.columns:
        ss.messages.append(("error", "The CSV needs a column named 'address'. Optional columns: parking, charger."))
        return
    pts, failed = [], []
    for _, r in df.head(25).iterrows():
        a = r.get("address")
        if pd.isna(a):
            continue
        res = geocode(str(a), use_census=ss.get("use_census", True))
        if res and inside_service_area(res[0], res[1], data):
            p = {"label": str(a), "lat": res[0], "lon": res[1]}
            if "parking" in df.columns and str(r.get("parking")) in PARKING_TYPES:
                p["parking"] = str(r["parking"])
            if "charger" in df.columns and str(r.get("charger")) in CHARGER_TYPES:
                p["charger"] = str(r["charger"])
            pts.append(p)
        else:
            failed.append(str(a))
    ss.points = pts
    ss.messages.append(("info", f"Scored {len(pts)} addresses (first 25 rows read). "
                                "Rows without parking or charger values use the Site details settings."))
    if failed:
        ss.messages.append(("warning", "Could not place: " + "; ".join(failed)))


def do_reset():
    ss.clarify = None
    ss.messages, ss.points, ss.near, ss.near_name, ss.anchor, ss.last_click = [], [], None, None, None, None
    ss.area = None


def do_test_llm():
    ok, msg = llm.test_connection()
    ss.messages = [("success" if ok else "error", f"Claude connection test: {msg}")]


# ---------------------------------------------------------------- sidebar
with st.sidebar:
    st.header("Inputs")
    st.radio("Who are you?", list(ROLE_WEIGHTS), key="role")

    st.text_area("Describe what you need (optional)", key="request_text", height=80,
                 placeholder="5 sites near the Loop for delivery vans, DC fast, underground garage")
    st.button("Interpret request", on_click=do_interpret)

    st.text_input("Enter an address", key="address_text", placeholder="233 S Wacker Dr, Chicago")
    st.button("Score address", on_click=do_address, type="primary")
    st.caption("Or click a point on the map.")
    st.slider("Search radius around the address or place (miles)", 0.25, 5.0, step=0.25, key="radius",
              help="Alternative sites are only proposed inside this circle.")

    st.file_uploader("Or upload a CSV of addresses", type="csv", key="csv_file")
    st.button("Score addresses from file", on_click=do_csv)
    st.button("Show best areas instead", on_click=do_reset)

    st.subheader("Site details")
    st.caption("An address can't tell us these, so you choose. They drive the climate resilience score.")
    st.selectbox("Parking type", list(PARKING_TYPES), key="parking")
    st.selectbox("Charger use", list(CHARGER_TYPES), key="charger")

    st.subheader("Requirements")
    st.caption("Locations that fail any of these are removed before ranking.")
    req = {
        "min_traffic": st.slider("Minimum traffic (vehicles per day)", 0, 60000, 0, step=5000),
        "max_chargers": (lambda v: v if v < 150 else 10 ** 6)(
            st.slider("Max charger sites within 1 mile (150 = no limit)", 0, 150, 150, step=5,
                      help="Downtown has up to ~140 public charger sites within a mile.")),
        "min_grid": st.slider("Minimum grid capacity", 0.0, 1.0, 0.0, step=0.05,
                              disabled=not data.available["grid_capacity"],
                              help=None if data.available["grid_capacity"] else "Grid data not loaded yet."),
        "exclude_flood": st.checkbox("Exclude high flood-risk areas", disabled=not data.available["flood_risk"],
                                     help=None if data.available["flood_risk"] else "Flood data not loaded yet."),
    }

    st.subheader("Priorities")
    st.caption("Preset for your role. Move the sliders to change what matters.")
    weights = {}
    for group, keys in GROUPS:
        st.markdown(f"**{group}**")
        for k in keys:
            weights[k] = st.slider(LABELS[k].capitalize(), 0, 100, ROLE_WEIGHTS[ss.role][k],
                                   key=f"w_{ss.role}_{k}", help=HELP.get(k))

    st.subheader("Settings")
    llm_ok, llm_reason = llm.llm_status()
    (st.success if llm_ok else st.warning)(llm_reason)
    if llm_ok:
        st.button("Test Claude connection", on_click=do_test_llm)
    st.checkbox("Use the Census geocoder (needs internet)", value=True, key="use_census")
    st.checkbox("Use Claude for the request, summary and check", value=True, key="use_llm",
                disabled=not llm_ok,
                help=None if llm_ok else "Rules and templates are used until Claude is on.")

# ---------------------------------------------------------------- scoring
st.title("EV charging site scorer: Chicago")
if data.is_real:
    st.caption(f"{len(data.chargers)} public charger sites (AFDC), {len(data.candidates)} census tracts, "
               "IDOT traffic counts. Grid capacity and flood/heat layers are not included yet; "
               "their weights do not change the ranking. Climate numbers are placeholder assumptions.")
else:
    st.warning("data/ folder not found: showing FAKE sample data. Run build_data.py first.")
for kind, text in ss.messages:
    getattr(st, kind)(text)

if ss.clarify:
    st.warning(f"**Please clarify your request.** {ss.clarify}")
    st.markdown("Examples you can paste in the request box:\n"
                "- `5 DC fast sites in Hyde Park for a delivery fleet`\n"
                "- `Overnight Level 2 chargers for renters in Rogers Park, 4 sites, city program`\n"
                "- `I own a covered garage near 1901 W Madison St, is it a good spot?`\n\n"
                "Or enter an address, click the map, or press **Show best areas instead**.")
    st.stop()

area_view = not ss.points
if ss.points:
    pool = ss.points
elif ss.near:
    pool = local_candidates(data, ss.near, ss.radius, within_area=ss.area) + ([dict(ss.anchor)] if ss.anchor else [])
else:
    pool = candidate_points(data)
passed, excluded = score_pool(data, pool, weights, req, ss.parking, ss.charger)

if ss.anchor is not None and not excluded.empty:
    miss = excluded[excluded.label == ss.anchor["label"]]
    if not miss.empty:
        st.warning(f"Your address is not ranked because it fails: **{'; '.join(miss.iloc[0]['fails'])}**. "
                   "Loosen that requirement in the sidebar to score it.")

if passed.empty:
    st.error("No location passes your requirements. Loosen one in the sidebar.")
    if not excluded.empty:
        st.dataframe(excluded[["label", "fails"]].assign(fails=excluded.fails.apply("; ".join)), hide_index=True)
    st.stop()

if area_view:
    k = ss.n if ss.n < len(passed) else None
else:
    k = max(1, len(passed) // 2) if len(passed) >= 2 else None
stab = stability(passed, weights, k) if k else None
if stab:
    passed["stable"] = stab
if area_view and ss.near:
    min_sep = max(0.15, ss.radius / 4)
    results = spread_out(passed[passed.label != (ss.anchor or {}).get("label")], ss.n, min_sep)
elif area_view:
    results = spread_out(passed, ss.n, 0.5)   # city-wide: shortlist areas at least half a mile apart
else:
    results = passed
anchor_row = None
if ss.anchor is not None:
    hit = passed[passed.label == ss.anchor["label"]]
    if not hit.empty:
        anchor_row = hit.iloc[0]
        results = pd.concat([results, hit])
if area_view and ss.area:
    view = f"Best {len(results)} sites in {ss.area}"
elif area_view and ss.near:
    view = f"Best {len(results) - (anchor_row is not None)} sites within {ss.radius:g} mi of {ss.near_name}"
elif area_view:
    view = f"Best {len(results)} areas in Chicago (at least 0.5 mi apart)"
else:
    view = f"Scored {len(passed)} location(s) you provided"
st.subheader(view)
if anchor_row is not None:
    st.info(f"Your address ranks #{int(anchor_row['rank'])} of {len(passed)} sites within {ss.radius:g} mi, "
            f"with a score of {anchor_row['score']:.1f}. Best nearby: {passed.iloc[0]['score']:.1f}. "
            f"Proposed sites are at least {min_sep:.2g} mi apart.")

cap = f"Assumed site: {ss.parking.lower()}, {ss.charger}."
st.caption(cap + (f" {len(excluded)} location(s) removed by your requirements." if len(excluded) else ""))

left, right = st.columns([3, 2], gap="large")

with left:
    center = [results.lat.mean(), results.lon.mean()]
    if ss.near:
        center = list(ss.near)
    zoom = (15 if ss.radius <= 0.5 else 14 if ss.radius <= 1 else 13 if ss.radius <= 2 else 12) if ss.near else \
        (12 if ss.points else 11)
    m = folium.Map(location=center, zoom_start=zoom, tiles="OpenStreetMap")
    if ss.area:
        folium.GeoJson(data.area(ss.area)["geojson"], tooltip=ss.area,
                       style_function=lambda _: {"color": "#1e6f4f", "weight": 2, "fillOpacity": 0.05}).add_to(m)
    elif ss.near:
        folium.Circle(list(ss.near), radius=ss.radius * 1609.34, color="#1e6f4f", weight=2, fill=True,
                      fill_opacity=0.04, tooltip=f"Search radius: {ss.radius:g} mi").add_to(m)
    if ss.anchor:
        folium.Marker([ss.anchor["lat"], ss.anchor["lon"]], tooltip=ss.anchor["label"],
                      icon=folium.Icon(color="red", icon="star")).add_to(m)
    for r in data.chargers.itertuples():
        dc = r.dc_ports > 0
        folium.CircleMarker([r.lat, r.lon], radius=4 if dc else 3, color="#c0392b" if dc else "#7f8c8d",
                            fill=True, fill_opacity=0.8, weight=0,
                            tooltip=f"{getattr(r, 'name', 'Charger')}: {r.l2_ports} Level 2, {r.dc_ports} DC fast"
                            ).add_to(m)
    for r in results.itertuples():
        if ss.anchor and r.label == ss.anchor["label"]:
            continue
        icon = folium.DivIcon(
            icon_size=(26, 26), icon_anchor=(13, 13),
            html=(f'<div style="background:#1e6f4f;color:white;border-radius:50%;width:26px;height:26px;'
                  f'text-align:center;line-height:26px;font-weight:700;border:2px solid white">{r.rank}</div>'))
        folium.Marker([r.lat, r.lon], icon=icon, tooltip=f"#{r.rank}: {r.label} (score {r.score})").add_to(m)
    if HAS_MAP:
        mapdata = st_folium(m, height=520, use_container_width=True, returned_objects=["last_clicked"], key="map")
        click = mapdata.get("last_clicked") if mapdata else None
        if click and (click["lat"], click["lng"]) != ss.last_click:
            ss.last_click = (click["lat"], click["lng"])
            if inside_service_area(click["lat"], click["lng"], data):
                lbl = f"Map point {click['lat']:.4f}, {click['lng']:.4f}"
                ss.points, ss.near, ss.near_name, ss.area = [], (click["lat"], click["lng"]), lbl, None
                ss.anchor = {"label": f"📍 {lbl}", "lat": click["lat"], "lon": click["lng"], "dist_mi": 0.0}
                ss.messages, ss.clarify = [], None
            else:
                ss.messages = [("error", "That point is outside the City of Chicago, which this tool covers.")]
            st.rerun()
        st.caption("Grey dots: Level 2 charger sites. Red dots: sites with DC fast. Green numbers: ranked sites. "
                   "Red star: your address. Outline: search area.")
    else:
        st.info("Install streamlit-folium to enable the clickable map: pip install streamlit-folium")
        st.map(results.rename(columns={"lon": "longitude", "lat": "latitude"})[["latitude", "longitude"]])

with right:
    cols = ["rank", "label", "score"] + (["dist_mi"] if ss.near and not ss.area and "dist_mi" in results else []) + ["why"] + \
        (["stable"] if stab else [])
    show = results[cols].rename(columns={"rank": "Rank", "label": "Location", "score": "Score", "dist_mi": "Miles away",
                                         "why": "Strongest factors", "stable": f"Stays in top {k} (%)"})
    cfg = {"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f")}
    if stab:
        cfg[f"Stays in top {k} (%)"] = st.column_config.ProgressColumn(
            f"Stays in top {k} (%)", min_value=0, max_value=100, format="%.0f",
            help="Share of 300 random weight variations (each weight scaled 0.5x to 1.5x) in which this location stays in the top group.")
    st.dataframe(show, hide_index=True, width="stretch", column_config=cfg)
    st.download_button("Download results (CSV)",
                       results.drop(columns=["_contrib", "_parts", "fails"]).to_csv(index=False), "results.csv", "text/csv")
    if not excluded.empty:
        with st.expander(f"Removed by your requirements ({len(excluded)})"):
            ex = excluded[["label", "fails"]].assign(fails=excluded.fails.apply("; ".join))
            st.dataframe(ex.rename(columns={"label": "Location", "fails": "Why removed"}), hide_index=True)

# ---------------------------------------------------------------- memo + verification
st.divider()
st.subheader("Summary for one location")
choice = st.selectbox("Choose a location", results["label"].tolist())
row = results[results["label"] == choice].iloc[0]
stab_val = float(row["stable"]) if stab else None
use_llm = ss.get("use_llm", True) and llm.llm_available()


@st.cache_data(show_spinner="Writing the summary...")
def cached_memo(_row, key, role, k, stab_val, use_llm):
    return llm.memo(_row, role, k, stab_val, use_llm)


@st.cache_data(show_spinner="Checking the summary against the table...")
def cached_verify(text, _row, key, k, stab_val, use_llm):
    return llm.verify(text, _row, k, stab_val, use_llm)


key = (row.label, row.score, row.parking, row.charger)
c1, c2 = st.columns([3, 2], gap="large")
with c1:
    text, src = cached_memo(row, key, ss.role, k, stab_val, use_llm)
    st.write(text)
    v = cached_verify(text, row, key, k, stab_val, use_llm)
    if v["bad_numbers"]:
        st.warning(f"{v['ok']} of {v['total']} numbers match the results table. Check: {', '.join(v['bad_numbers'])}")
    else:
        st.success(f"{v['ok']} of {v['total']} numbers in this summary match the results table.")
    for u in v["unsupported"]:
        st.warning(f"Claim check: {u}")
    st.caption(f"Written by: {'Claude (' + llm.MODEL + ')' if src == 'LLM' else 'template (Claude is off)'}. "
               f"Checked by: {v['source']}. The model only explains; the ranking comes from the scoring table.")
with c2:
    contrib = pd.Series(row["_contrib"]).rename(index=LABELS)
    st.caption("Points each factor adds to the score")
    st.bar_chart(contrib.round(1))

with st.expander("How the score works, and what it cannot tell you"):
    st.markdown(
        "- **Requirements first.** Locations that fail a requirement are removed. Everything left is scored.\n"
        "- **Seven factors, each scaled 0 to 1** between the 5th and 95th percentile across Chicago tracts: "
        "busiest counted road within a quarter mile (IDOT), median household income as a proxy for EV ownership "
        "(Census ACS), need for public charging (share of homes in 5+ unit buildings and density, Census ACS), "
        "jobs per square mile (Census LEHD), few competing public chargers within a mile (AFDC), grid capacity "
        "(not loaded yet, neutral), and climate resilience.\n"
        "- **The score is a weighted average** using the sidebar weights. No machine learning is used, so you "
        "can see exactly why one site beats another.\n"
        "- **Climate resilience** depends on the parking and charger type you pick. Cold hurts DC fast charging "
        "much more than overnight Level 2. The exact numbers are placeholders to be calibrated.\n"
        "- **Stability** shows whether a location stays near the top when the weights are changed.\n"
        "- **It is an area score.** It does not know who owns the lot, how many spaces are free, or what the "
        "utility can connect at that address.")

st.caption("Data: U.S. DOE Alternative Fuels Data Center (chargers), Illinois DOT AADT 2025 (traffic), "
           "U.S. Census Bureau ACS 5-year and LEHD LODES (housing, income, jobs), Census geocoder. "
           "Map © OpenStreetMap contributors.")
