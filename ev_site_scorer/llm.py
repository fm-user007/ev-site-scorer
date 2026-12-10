"""
LLM layers around the scoring model: interpret a request, draft a memo, verify the memo.

The LLM never ranks sites. It turns words into settings, and the results table into words.
Every LLM call has a rule-based fallback, so the app still works without an API key.

Set ANTHROPIC_API_KEY (environment variable or Streamlit secret) to turn the LLM on.
Optional: CLAUDE_MODEL (default claude-sonnet-5-5).
"""
import json
import os
import re

from scoring import CHARGER_TYPES, LOOP, PARKING_TYPES, ROLE_WEIGHTS

MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")


def _api_key():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        try:
            import streamlit as st
            key = st.secrets.get("ANTHROPIC_API_KEY")
        except Exception:
            key = None
    return key


def llm_available():
    return llm_status()[0]


def llm_status():
    """(usable, reason). Says exactly why Claude is off, so the app can show it."""
    key = _api_key()
    if not key:
        return False, ("No ANTHROPIC_API_KEY found. On Streamlit Cloud: Manage app > Settings > Secrets, "
                       'add the line ANTHROPIC_API_KEY = "sk-ant-..." and save.')
    key = str(key).strip()
    if not key.startswith("sk-ant-"):
        return False, ("ANTHROPIC_API_KEY does not look like an Anthropic key (they start with sk-ant-). "
                       "Check you did not paste the Census key.")
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False, "The anthropic package is not installed. Add 'anthropic' to requirements.txt."
    return True, f"Claude is on ({MODEL})."


def test_connection():
    """One tiny call. Returns (ok, message)."""
    try:
        _call("Reply with the single word OK.", "ping", 5)
        return True, f"Connected to {MODEL}."
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {str(e)[:250]}"


def _call(system, user, max_tokens=600):
    import anthropic
    client = anthropic.Anthropic(api_key=str(_api_key()).strip(), timeout=30)
    msg = client.messages.create(model=MODEL, max_tokens=max_tokens,
                                 system=system, messages=[{"role": "user", "content": user}])
    return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()


def _json(text):
    """First JSON object in the reply. raw_decode stops at the end of that object, so any text Claude
    adds after it (the cause of 'Extra data' errors) is ignored."""
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in the reply")
    # strict=False accepts raw line breaks or tabs inside strings (e.g. a multi-line note), which strict
    # JSON forbids and which caused "Invalid control character" errors
    obj, _ = json.JSONDecoder(strict=False).raw_decode(text[start:])
    return obj


# ----------------------------------------------------------------------------- 1. interpret
INTERPRET_SYSTEM = """You turn a request about EV charger sites in Chicago into settings for a scoring tool.
Return ONLY a JSON object with these keys:
"is_request": true if the text asks where to put EV chargers or gives at least one usable setting
        (place, role, number of sites, charger or parking type); false for greetings, thanks, unrelated
        questions, gibberish, or text too vague to act on,
"clarification": when is_request is false, one short friendly sentence in the user's language saying what
        the tool needs (who they are, where in Chicago, how many sites); otherwise null,
"role": one of {roles} or null,
"n": number of sites wanted (integer 1-20) or null,
"near": the Chicago place or address the user wants sites near, as written (e.g. "Hyde Park",
        "the Loop", "O'Hare", "5700 S Cottage Grove Ave", "the South Side") or null,
"near_is_street_address": true if "near" is a street address with a house number, else false,
"near_lat", "near_lon": approximate centre of that place in decimal degrees (inside the City of
        Chicago, latitude 41.64-42.03, longitude -87.95 to -87.52), or null if no place is given,
"community_area": if the place is in or is one of Chicago's community areas listed below, the exact name
        from that list (map informal names: Wicker Park -> West Town, Streeterville -> Near North Side,
        Pilsen -> Lower West Side, South Loop -> Near South Side, Chinatown -> Armour Square,
        Bronzeville -> Grand Boulevard, Wrigleyville -> Lake View, Andersonville -> Edgewater);
        null for a street address, a landmark, or a whole side of the city,
"radius_mi": how far around that centre to search, in miles: about 1 for a landmark or address,
        1.5-2 for a neighbourhood or community area, 3-6 for a whole side of the city; null if no place,
"parking": one of {parkings} or null,
"charger": one of {chargers} or null,
"notes": list of short strings for anything the tool cannot do (e.g. budget, a specific lot owner,
         areas outside Chicago) or that you had to guess.
Use null when the request does not say. Do not invent preferences. Delivery vans, trucks and
ride-hail fleets are "Fleet operator". Equity, residents without home charging or a city program
are "City / municipality". Someone with their own lot or building is "Property owner".
If the place is outside the City of Chicago, set near to null and explain in notes.
Return the JSON object only, with no text before or after it.
Community areas: {areas}"""


def interpret_system(area_names=()):
    return INTERPRET_SYSTEM.format(roles=json.dumps(list(ROLE_WEIGHTS)), parkings=json.dumps(list(PARKING_TYPES)),
                                   chargers=json.dumps(list(CHARGER_TYPES)),
                                   areas=", ".join(area_names) or "(not loaded)")


ALIASES = {"wicker park": "West Town", "ukrainian village": "West Town", "streeterville": "Near North Side",
           "river north": "Near North Side", "gold coast": "Near North Side", "pilsen": "Lower West Side",
           "south loop": "Near South Side", "chinatown": "Armour Square", "bronzeville": "Grand Boulevard",
           "wrigleyville": "Lake View", "boystown": "Lake View", "andersonville": "Edgewater",
           "bucktown": "Logan Square", "west loop": "Near West Side", "little village": "South Lawndale"}


CLARIFY = ("I could not find a charger-site request in that. Tell me who you are (fleet, city or property "
           "owner), where in Chicago, and how many sites, e.g. \"5 DC fast sites in Hyde Park for a delivery fleet\".")


def rule_interpret(text, area_names=()):
    """v2 rule-based interpreter, kept as the fallback and as the baseline in evaluate.py."""
    t = text.lower()
    out = {"role": None, "n": None, "near": None, "parking": None, "charger": None, "notes": []}
    if any(w in t for w in ["fleet", "delivery", "van", "truck"]):
        out["role"] = "Fleet operator"
    elif any(w in t for w in ["equity", "underserved", "city", "municipal", "public", "residents"]):
        out["role"] = "City / municipality"
    elif any(w in t for w in ["my lot", "property", "parking lot", "building"]):
        out["role"] = "Property owner"
    m = re.search(r"\b(\d{1,2})\s+(?:sites?|locations?|spots?)", t)
    if m:
        out["n"] = int(m.group(1))
    out.update({"near_latlon": None, "radius_mi": None, "near_is_street_address": False, "community_area": None})
    tt = " " + re.sub(r"[^a-z' ]", " ", t.replace("’", "'")) + " "
    for alias, name in ALIASES.items():
        if f" {alias} " in tt and name in area_names:
            out["near"], out["community_area"] = alias.title(), name
            break
    else:
        for name in sorted(area_names, key=len, reverse=True):
            if f" {name.lower()} " in tt:
                out["near"], out["community_area"] = name, name
                break
    if not out["near"] and ("loop" in t or "downtown" in t):
        out["near"] = "the Loop"
    topical = any(w in t for w in ["charg", " ev", "ev ", "electric", "site", "station", "location", "spot",
                                   "plug", "parking", "garage", "fleet"])
    out["is_request"] = topical or any(out[k] for k in ("role", "n", "near", "parking", "charger"))
    out["clarification"] = None
    if "underground" in t or "heated" in t:
        out["parking"] = "Underground or heated garage"
    elif "garage" in t or "covered" in t:
        out["parking"] = "Covered garage (unheated)"
    elif "canopy" in t:
        out["parking"] = "Canopy (partly covered)"
    if "overnight" in t:
        out["charger"] = "Level 2, overnight"
    elif "fast" in t or "dc" in t:
        out["charger"] = "DC fast"
    elif "level 2" in t:
        out["charger"] = "Level 2, daytime"
    return out


def _clean(out, area_names=()):
    """Never trust the LLM output blindly: keep only allowed values."""
    clean = {"role": out.get("role") if out.get("role") in ROLE_WEIGHTS else None,
             "parking": out.get("parking") if out.get("parking") in PARKING_TYPES else None,
             "charger": out.get("charger") if out.get("charger") in CHARGER_TYPES else None,
             "near": out.get("near") if isinstance(out.get("near"), str) and out.get("near").strip() else None,
             "notes": [str(n) for n in out.get("notes") or []][:5],
             "near_is_street_address": bool(out.get("near_is_street_address")),
             "is_request": out.get("is_request") is not False,
             "clarification": str(out["clarification"]) if out.get("clarification") else None,
             "community_area": out.get("community_area") if out.get("community_area") in area_names else None}
    try:
        lat, lon = float(out.get("near_lat")), float(out.get("near_lon"))
        ok = 41.64 <= lat <= 42.03 and -87.95 <= lon <= -87.52
        clean["near_latlon"] = (lat, lon) if ok else None
    except (TypeError, ValueError):
        clean["near_latlon"] = None
    try:
        r = float(out.get("radius_mi"))
        clean["radius_mi"] = min(max(r, 0.25), 6.0)
    except (TypeError, ValueError):
        clean["radius_mi"] = None
    try:
        n = int(out.get("n")) if out.get("n") is not None else None
        clean["n"] = n if n and 1 <= n <= 20 else None
    except (TypeError, ValueError):
        clean["n"] = None
    return clean


def interpret(text, use_llm=True, area_names=()):
    """Returns (settings, source). `near` is a place name; resolve_near() turns it into coordinates."""
    if use_llm and llm_available() and text.strip():
        try:
            out = _clean(_json(_call(interpret_system(area_names), text, 400)), area_names)
            if not out["community_area"]:   # Claude missed an exact name that is in the text: catch it
                out["community_area"] = rule_interpret(text, area_names)["community_area"]
            return out, "LLM"
        except Exception as e:  # noqa: BLE001
            out = rule_interpret(text, area_names)
            out["notes"].append(f"Claude call failed ({type(e).__name__}: {str(e)[:150]}); "
                                "used the rule-based reader.")
            return out, "rules"
    return rule_interpret(text, area_names), "rules"


PLACES = {"the loop": LOOP, "loop": LOOP, "downtown": LOOP,
          "o'hare": (41.9786, -87.9048), "ohare": (41.9786, -87.9048), "midway": (41.7868, -87.7522)}


def resolve_near(out, geocode_fn, data=None):
    """Returns (lat_lon, name, how, community_area). Order: street address -> Census geocoder;
    community area -> its official outline; other place -> Claude's coordinates; then landmarks."""
    near = out.get("near")
    area = data.area(out.get("community_area")) if data is not None and out.get("community_area") else None
    if area and not out.get("near_is_street_address"):
        return area["center"], area["name"], "official community-area boundary", area["name"]
    if not near:
        return None, None, None, None
    if out.get("near_is_street_address") or re.match(r"^\s*\d+\s", near):
        res = geocode_fn(near)
        if res:
            return (res[0], res[1]), near, "Census geocoder", None
    if out.get("near_latlon"):
        return out["near_latlon"], near, "approximate centre from Claude", None
    key = near.lower().strip().replace("’", "'")
    for name, pt in PLACES.items():
        if name in key:
            return pt, near, "built-in landmark", None
    res = geocode_fn(near)
    return ((res[0], res[1]), near, "Census geocoder", None) if res else (None, None, None, None)


# ----------------------------------------------------------------------------- 2. memo
def facts_for(row, k=None, stab=None):
    """The only numbers the memo may use, already formatted the way they must appear."""
    f = {
        "location": str(row.label), "score": f"{row.score:.1f}", "strongest_factors": row.why,
        "traffic_vehicles_per_day": f"{row.traffic:,.0f}", "busiest_street_nearby": str(row.get("busiest_road", "")),
        "nearest_expressway_ramp_miles": f"{row.expressway_mi:.1f}" if row.get("expressway_mi") == row.get("expressway_mi") else "n/a",
        "charger_sites_within_1_mile": f"{int(row.chargers_1mi)}",
        "dc_fast_sites_within_1_mile": f"{int(row.dc_1mi)}",
        "nearest_charger_miles": f"{row.nearest_charger_mi:.1f}",
        "nearest_dc_fast_miles": f"{row.nearest_dc_mi:.1f}" if row.nearest_dc_mi == row.nearest_dc_mi else "n/a",
        "median_household_income_usd": f"{row.ev_proxy:,.0f}" if row.ev_proxy == row.ev_proxy else "n/a",
        "share_homes_in_5plus_unit_buildings_pct": f"{row.multi_unit * 100:.0f}" if row.multi_unit == row.multi_unit else "n/a",
        "jobs_per_square_mile": f"{row.jobs_density:,.0f}",
        "people_per_square_mile": f"{row.pop_density:,.0f}",
        "parking_assumed": row.parking, "charger_assumed": row.charger,
        "climate_resilience_0_to_1": f"{row.climate:.2f}",
    }
    if stab is not None and k is not None:
        f["top_group_size"], f["pct_of_weight_variations_staying_in_top_group"] = f"{k}", f"{stab:.0f}"
    return f


MEMO_SYSTEM = """You write short decision memos about candidate EV charging locations in Chicago.
Rules:
- Use ONLY the facts in the JSON you are given. Copy every number exactly as written there.
- Do not compute new numbers (no sums, differences, ratios or percentages of your own).
- About 120 words, plain prose, no headings, no bullet points.
- Say why the location ranks where it does, then the main risk.
- Always end with: this is an area score; lot ownership, free spaces and utility capacity at the
  exact address are not checked; grid and flood data are not yet included.
- Median income is a proxy for EV ownership, not a count of EVs. Say so if you use it."""


def template_memo(row, role, k=None, stab=None):
    f = facts_for(row, k, stab)
    text = (f"{f['location']} scores {f['score']} out of 100 for a {role.lower()}. It scores well on "
            f"{f['strongest_factors']}. The busiest counted street within a quarter mile carries about "
            f"{f['traffic_vehicles_per_day']} vehicles per day. There are {f['charger_sites_within_1_mile']} public "
            f"charger sites within one mile, {f['dc_fast_sites_within_1_mile']} of them with DC fast; the nearest "
            f"charger is {f['nearest_charger_miles']} miles away. About {f['share_homes_in_5plus_unit_buildings_pct']}% "
            f"of homes are in buildings with five or more units, where home charging is less likely, and the area "
            f"has about {f['jobs_per_square_mile']} jobs per square mile. Assumed setup: {row.parking.lower()} with "
            f"{row.charger}. ")
    if "top_group_size" in f:
        text += (f"It stays in the top {f['top_group_size']} in "
                 f"{f['pct_of_weight_variations_staying_in_top_group']}% of the weight variations tested. ")
    text += ("Risks: this is an area score; lot ownership, free spaces and utility capacity at the exact address "
             "are not checked, and grid and flood data are not yet included.")
    return text


def memo(row, role, k=None, stab=None, use_llm=True):
    if use_llm and llm_available():
        try:
            user = f"Reader: a {role.lower()}.\nFacts:\n{json.dumps(facts_for(row, k, stab), indent=1)}"
            return _call(MEMO_SYSTEM, user, 500), "LLM"
        except Exception:  # noqa: BLE001
            pass
    return template_memo(row, role, k, stab), "template"


# ----------------------------------------------------------------------------- 3. verify
NUM = r"\d[\d,]*\.?\d*"


def number_check(text, row, k=None, stab=None):
    """Deterministic check: every number in the memo must appear in the facts."""
    f = facts_for(row, k, stab)
    allowed = {"100", "0", "1", "5", "2"}  # "out of 100", "0 to 1", "five or more", "quarter" etc.
    for v in f.values():
        allowed |= {n.replace(",", "").rstrip(".") for n in re.findall(NUM, str(v))}
    nums = [n.replace(",", "").rstrip(".") for n in re.findall(NUM, text)]
    bad = [n for n in nums if n not in allowed]
    return len(nums) - len(bad), len(nums), bad


VERIFY_SYSTEM = """You check a memo against the facts it was written from.
List every claim in the memo that the facts do not support: wrong numbers, numbers that were computed,
causal claims stated as certain, or anything not in the facts. Ignore style.
Return ONLY JSON: {"unsupported": ["short quote of the claim — why", ...]}. Use an empty list if all is supported."""


def verify(text, row, k=None, stab=None, use_llm=True):
    """Two checks. Returns dict(ok, total, bad_numbers, unsupported, source)."""
    ok, total, bad = number_check(text, row, k, stab)
    out = {"ok": ok, "total": total, "bad_numbers": bad, "unsupported": [], "source": "number check"}
    if use_llm and llm_available():
        try:
            user = f"Facts:\n{json.dumps(facts_for(row, k, stab), indent=1)}\n\nMemo:\n{text}"
            out["unsupported"] = [str(x) for x in _json(_call(VERIFY_SYSTEM, user, 400)).get("unsupported", [])]
            out["source"] = "number check + LLM claim check"
        except Exception:  # noqa: BLE001
            pass
    return out
