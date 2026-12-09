# EV charging site scorer for Chicago (v3, real data)

Ranks Chicago census tracts, or any address you give it, as places for a new public EV charger.
A transparent weighted score decides the ranking. Claude only interprets the request, writes the
summary, and checks that summary against the results table.

## What changed from v2
| Part | v2 | v3 |
|---|---|---|
| Chargers | Fake points | AFDC open public stations (DC fast and Level 2 counted separately) |
| Traffic | Fake counts | IDOT AADT 2025: busiest counted *street* within ¼ mile. Expressways are excluded (no access without an exit); for DC fast, distance to the nearest expressway ramp adds a bonus |
| EV ownership | Fake | Median household income (Census ACS), labelled as a proxy |
| Need for public charging | Fake | Share of homes in 5+ unit buildings + density (Census ACS) |
| Daytime activity | Fake | Jobs per square mile (Census LEHD) |
| Candidate areas | Grid cells | ~780 Chicago census tracts |
| Service area | Box + rough lake line | City of Chicago land outline from the 77 official community areas (no sites in the lake) |
| Neighbourhood requests | Loop only | Any of the 77 community areas, plus common names (Pilsen, Wicker Park, South Loop…): sites are searched inside the official outline |
| Address search | Address scored alone | Address scored against alternatives inside a radius you choose (0.25–5 mi), shown on the map |
| Shortlist | Top n | Top n, spaced at least 0.5 mi apart city-wide (¼ of the radius around an address) |
| Scaling | Min-max | 5th–95th percentile (expressways no longer flatten every street) |
| Competition | All chargers | DC fast: 60% other DC fast sites + 40% all sites. Level 2: all sites |
| Interpret / summary / verify | Rules and templates | Claude, with the rules and templates as automatic fallback |
| Grid, heat, flood | Fake | Not loaded: neutral value, no effect on the ranking, flagged in the app |

## 1. Build the data (Colab, ~5 min)
1. Get a free Census key: https://api.census.gov/data/key_signup.html
2. Put `ev_site_scorer_v3.zip` in your Drive folder *AI Essentials Project*.
3. Open `run_in_colab.ipynb` in Colab and run all cells.
   It writes `data/` and `evaluation_results.md` and saves them to `AI Essentials Project/v3_outputs/`.

Locally instead: `pip install -r requirements-build.txt`, then
`CENSUS_KEY=... python build_data.py --afdc afdc_chicago.csv --idot idot_aadt_chicago_2025.geojson`

## 2. Run the app
    pip install -r requirements.txt
    export ANTHROPIC_API_KEY=...      # optional; without it the app uses the rules and templates
    streamlit run app.py

## 3. Publish (Streamlit Community Cloud, free)
Push this folder, including `data/`, to a GitHub repo. On share.streamlit.io choose the repo and `app.py`,
and add `ANTHROPIC_API_KEY` under Settings > Secrets. Do not commit your keys.

## 4. Evaluation
`python evaluate.py` writes `evaluation_results.md`: data checks, a spot check of six known addresses,
top 10 per role with stability, a backtest against where new stations opened from 2024, tests of the
interpreter and of the summaries, and timing.

## Files
- `app.py` Streamlit interface
- `scoring.py` features, scoring, requirements, stability, geocoding
- `llm.py` Claude calls for interpret / summary / verify, with fallbacks
- `build_data.py` AFDC + IDOT + Census ACS + LEHD into `data/`
- `evaluate.py` checks for the report
- `fake_data.py` fallback sample data (used only if `data/` is missing)
- `run_in_colab.ipynb` one-click data build and evaluation

## Known limits
- Area score: no lot ownership, free spaces or utility capacity at the address.
- Median income is a proxy for EV ownership; tract-level EV registrations are not public.
- No grid capacity (ComEd's map cannot be exported) and no heat or flood layers yet.
- Climate resilience numbers are placeholder assumptions.
- No public utilization data, so the backtest uses "where new stations opened", which shows where the
  market built, not whether those stations are used.
- The weights are judgement calls. Report the stability results next to any recommendation.
