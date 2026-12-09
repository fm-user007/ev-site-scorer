"""
Evaluation for the final report. Run after build_data.py:

    python evaluate.py            # scoring checks only
    ANTHROPIC_API_KEY=... python evaluate.py   # also tests the LLM layers

Writes evaluation_results.md (tables ready to paste into the report) and evaluation_top_sites.csv.

Checks, numbered as in the mid-quarter plan:
 (1) features match the source data           -> data summary + spot check of 6 known addresses
 (2) rankings sensible                         -> top 10 per role, with the busiest road and charger counts
 (3) top picks stable when weights change      -> stability of the top 10
 (4) ranking vs naive rules on a proxy         -> backtest: rank with chargers open before 2024,
                                                  then count where new public stations opened 2024 or later
 (5) summaries match the results table         -> number check + LLM claim check on top 5 per role
 (6) faster than manual screening              -> seconds per shortlist (compare with your own timing)
"""
import os
import time

import numpy as np
import pandas as pd

import llm
from scoring import (Data, ROLE_WEIGHTS, FACTORS, OFFLINE_GAZETTEER, candidate_points, miles_between,
                     score_pool, spread_out, stability)

OUT = []
CUTOFF = "2024-01-01"
NEW_RADIUS_MI = 0.5


def md(s=""):
    print(s)
    OUT.append(s)


def table(df):
    md(df.to_markdown(index=False))
    md()


def rank_areas(data, role, charger="DC fast"):
    w = ROLE_WEIGHTS[role]
    passed, _ = score_pool(data, candidate_points(data), w, {}, default_charger=charger)
    return passed, w


def main():
    t_load = time.time()
    data = Data()
    t_load = time.time() - t_load
    md("# Evaluation results\n")
    md(f"Data is {'REAL' if data.is_real else 'FAKE (data/ missing)'}. Generated {time.strftime('%Y-%m-%d %H:%M')}.\n")

    # (1) data summary + spot check -------------------------------------------------------------
    md("## 1. Data and features\n")
    if os.path.exists("data/build_log.txt"):
        md("Build log:\n\n```\n" + open("data/build_log.txt").read().strip() + "\n```\n")
    c = data.candidates
    md(f"{len(c)} candidate tracts. Traffic scaled between {data.ranges['traffic'][0]:,.0f} and "
       f"{data.ranges['traffic'][1]:,.0f} vehicles/day (5th-95th percentile).\n")
    spot = []
    for addr, (lat, lon) in OFFLINE_GAZETTEER.items():
        f = data.point_features(lat, lon)
        spot.append({"address": addr.title(), "tract": f["tract"], "busiest street ¼ mi": f["busiest_road"],
                     "ramp mi": f"{f['expressway_mi']:.2f}",
                     "AADT": f"{f['traffic']:,.0f}", "chargers 1 mi": f["chargers_1mi"], "DC 1 mi": f["dc_1mi"],
                     "nearest DC mi": f"{f['nearest_dc_mi']:.2f}",
                     "5+ unit homes": f"{f['multi_unit']:.0%}" if f["multi_unit"] == f["multi_unit"] else "n/a",
                     "jobs/mi²": f"{f['jobs_density']:,.0f}"})
    md("Spot check (compare by hand with Google Maps / the AFDC station locator):\n")
    table(pd.DataFrame(spot))

    # (2)+(3)+(6) top 10 per role -----------------------------------------------------------------
    md("## 2-3. Top 10 areas per role (DC fast, open lot, at least 0.5 mi apart) and stability\n")
    timing, tops = {}, []
    for role in ROLE_WEIGHTS:
        t0 = time.time()
        passed, w = rank_areas(data, role)
        stab = stability(passed, w, 10)
        timing[role] = time.time() - t0
        passed["stable"] = stab
        top = spread_out(passed, 10, 0.5)   # same shortlist rule as the app
        tops.append(top.assign(role=role))
        md(f"### {role}\n")
        table(top[["rank", "label", "score", "why", "busiest_road", "traffic", "chargers_1mi", "stable"]]
              .rename(columns={"stable": "stays in top 10 (%)", "traffic": "AADT"}))
        st10 = list(top.stable)
        md(f"Median stability of the shortlist: {np.median(st10):.0f}%. "
           f"Sites that stay in the top 10 in at least 70% of runs: {sum(s >= 70 for s in st10)}.\n")
    a, b, cc = [set(t.label) for t in tops]
    md(f"Overlap of top 10 lists: fleet vs city {len(a & b)}, fleet vs property {len(a & cc)}, "
       f"city vs property {len(b & cc)}. Different users get different answers, as intended.\n")
    pd.concat(tops).drop(columns=["_contrib", "_parts", "fails"]).to_csv("evaluation_top_sites.csv", index=False)

    # (4) backtest -----------------------------------------------------------------------------
    md(f"## 4. Backtest against a proxy: where new public stations opened from {CUTOFF}\n")
    od = pd.to_datetime(data.chargers.open_date, errors="coerce")
    new = data.chargers[od >= pd.Timestamp(CUTOFF)]
    md(f"{len(new)} of {len(data.chargers)} current stations opened on or after {CUTOFF} "
       f"({int(od.isna().sum())} have no open date and are left out).\n")
    if len(new) >= 10:
        past = Data(charger_cutoff=CUTOFF)
        cand = past.candidates
        d_new = miles_between(cand.lat.values[:, None], cand.lon.values[:, None],
                              new.lat.values[None, :], new.lon.values[None, :])
        hit = dict(zip([p["label"] for p in candidate_points(past)], (d_new <= NEW_RADIUS_MI).any(axis=1)))
        base = np.mean(list(hit.values()))
        rows = []
        for k in (20, 50):
            for role in ROLE_WEIGHTS:
                passed, _ = rank_areas(past, role, charger="Level 2, daytime")
                rows.append({"ranking": f"Model: {role}", "k": k,
                             "hit rate": np.mean([hit[l] for l in passed.label.head(k)])})
            pts = pd.DataFrame(candidate_points(past))
            f = pd.DataFrame(list(pts["_f"]))
            naive = {"Naive: highest traffic": f.traffic.values, "Naive: fewest chargers": -f.chargers_1mi.values,
                     "Naive: most jobs": f.jobs_density.values, "Naive: densest housing": f.pop_density.values}
            for name, v in naive.items():
                order = np.argsort(-v, kind="stable")[:k]
                rows.append({"ranking": name, "k": k, "hit rate": np.mean([hit[pts.label[i]] for i in order])})
            rows.append({"ranking": "Random (base rate)", "k": k, "hit rate": base})
        res = pd.DataFrame(rows)
        res["hit rate"] = (res["hit rate"] * 100).round(0).astype(int).astype(str) + "%"
        md(f"Hit = a new station opened within {NEW_RADIUS_MI} mile of the tract centre. Rankings use only "
           f"chargers open before {CUTOFF}.\n")
        table(res.pivot(index="ranking", columns="k", values="hit rate").reset_index())
        md("Read with care: this proxy shows where the market built next, not whether those stations are used. "
           "A ranking that rewards few competing chargers is designed to point at gaps, so it can score lower "
           "here and still be right for a city filling gaps.\n")
    else:
        md("Too few dated new stations for a backtest.\n")

    # (5) LLM layers ---------------------------------------------------------------------------
    md("## 5. Language layers\n")
    tests = [
        ("3 sites near the Loop for delivery vans, underground garage, DC fast",
         {"role": "Fleet operator", "n": 3, "parking": "Underground or heated garage", "charger": "DC fast"}),
        ("We are the city and want overnight charging for residents without driveways, 10 locations",
         {"role": "City / municipality", "n": 10, "charger": "Level 2, overnight"}),
        ("I own a covered parking structure in Hyde Park, is it a good spot for daytime level 2?",
         {"role": "Property owner", "parking": "Covered garage (unheated)", "charger": "Level 2, daytime"}),
        ("Where should our ride-hail fleet put fast chargers near O'Hare? Top 5 please",
         {"role": "Fleet operator", "n": 5, "charger": "DC fast"}),
        ("Equity-focused program on the South Side, 8 spots, canopy",
         {"role": "City / municipality", "n": 8, "parking": "Canopy (partly covered)"}),
        ("my building's lot, open air, chargers for tenants overnight",
         {"role": "Property owner", "parking": "Open surface lot", "charger": "Level 2, overnight"}),
        ("Ten quick-charge locations for our taxi company downtown",
         {"role": "Fleet operator", "n": 10, "charger": "DC fast"}),
        ("public chargers for apartment renters in Rogers Park, six sites",
         {"role": "City / municipality", "n": 6}),
    ]

    def score_interp(fn):
        right = total = 0
        for text, exp in tests:
            out = fn(text)
            for key, val in exp.items():
                total += 1
                right += out.get(key) == val
        return right, total

    names = data.area_names
    r, t = score_interp(lambda s: llm.rule_interpret(s, names))
    rows = [{"interpreter": "v2 rules", "fields correct": f"{r}/{t}"}]
    if llm.llm_available():
        r2, t2 = score_interp(lambda s: llm.interpret(s, area_names=names)[0])
        rows.append({"interpreter": f"Claude ({llm.MODEL})", "fields correct": f"{r2}/{t2}"})
    md("Request interpretation on 8 test requests (expected values set by hand):\n")
    table(pd.DataFrame(rows))

    mrows = []
    for top in tops:
        role = top.role.iloc[0]
        for _, row in top.head(5).iterrows():
            for use in ([False, True] if llm.llm_available() else [False]):
                text, src = llm.memo(row, role, use_llm=use)
                v = llm.verify(text, row, use_llm=use)
                mrows.append({"role": role, "writer": src, "numbers ok": v["ok"], "numbers": v["total"],
                              "flagged numbers": len(v["bad_numbers"]), "unsupported claims": len(v["unsupported"]),
                              "words": len(text.split())})
    m = pd.DataFrame(mrows)
    md("Summaries for the top 5 of each role:\n")
    table(m.groupby("writer").agg(memos=("role", "size"), numbers=("numbers", "sum"),
                                  numbers_ok=("numbers ok", "sum"), flagged=("flagged numbers", "sum"),
                                  unsupported_claims=("unsupported claims", "sum"),
                                  mean_words=("words", "mean")).round(0).reset_index())
    if not llm.llm_available():
        md("Set ANTHROPIC_API_KEY to add the Claude rows.\n")

    # (6) speed ---------------------------------------------------------------------------------
    md("## 6. Speed\n")
    md(f"Loading the data and computing features for every tract: {t_load:.1f}s.\n")
    md("Seconds for the tool to rank every Chicago tract and run 300 stability variations: " +
       ", ".join(f"{k}: {v:.1f}s" for k, v in timing.items()) +
       ". Compare with your own timed manual shortlist (spreadsheet + map) for one role.\n")

    with open("evaluation_results.md", "w") as f:
        f.write("\n".join(OUT))
    print("\nWritten: evaluation_results.md, evaluation_top_sites.csv")


if __name__ == "__main__":
    main()
