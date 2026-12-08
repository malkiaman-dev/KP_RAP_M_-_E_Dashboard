"""
D.I. Khan Household + Girls surveys: checks for possible data fabrication.

Looks at forms the server received in a date window (default: last three weeks)
and lists every form that shows something a genuine face-to-face interview
cannot produce, or a strong sign that the interview did not happen as recorded.

Checks
  1  Tablet date/time changed      start/end after the server received the form,
                                   end before start, or active time longer than start->end
  2  Too fast                      complete interview under the project floor
  3  Many speed warnings           SurveyCTO "too fast" warnings far above normal
  4  GPS moved during interview    first and last GPS of the same form >= 2 km apart
  5  Not at the girl's home        far from the village's other interviews, or far
                                   from the girl's listed home
  6  Many homes at one spot        several households interviewed at the same point
                                   although their homes are elsewhere
  7  HH and Girls forms far apart  forms for the same girl recorded >= 1 km apart
  8  Impossible travel             next interview started too soon for the distance
  9  Two tablets at the same time  same enumerator, two tablets, overlapping forms
 10  Another enumerator's tablet   form filed on a tablet that mainly belongs to someone else
 12  Same phone for different households
 13  Reading test marked without being given
 14  Same girl interviewed twice   (same respondent)
 15  Night interview

Run from DQA_Script/:
    python scripts/build_dikhan_fabrication_checks.py --start 2026-11-10
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "DQA_Script"))
from checks.high_frequency import _drop_single_drift, _geo_point_pairs, _row_geo_points  # noqa: E402

SURVEYS = ROOT / "Surveys"
DISTRICT_CODE = 1  # D.I. Khan
TFMT = "%b %d, %Y %I:%M:%S %p"

# Thresholds (minutes / metres)
HH_FLOOR = {"1": 15.0, "2": 25.0, "3": 15.0}  # father / mother / caregiver (project DQA config)
GIRLS_FLOOR = 20.0
SHORT_SCREEN_MIN = 8.0  # complete form with under 8 min on screen, even if typed times are longer
IMPOSSIBLE_SHARE = 0.6  # both timings under the floor AND screen time under 60% of the floor
CLOCK_BIG_SHIFT_H = 6.0  # tablet ahead by more than this = date/time set by hand
LISTING_MAX_M = 100_000  # a listed home this far from the village is a listing typo; ignore it
SPEED_WARN = {"HH": 120, "Girls": 75}
GPS_JUMP_M = 2000
DRIFT_M = 200
GPS_ACC_MAX_M = 50  # ignore weak fixes (network/tower locations can be km off)
ALT_MIN_M, ALT_MAX_M = -100, 1500  # D.I. Khan sits ~170 m; outside this the fix is bad
VILLAGE_FAR_M = 2000
HOME_FAR_M = 1500
VILLAGE_LISTING_GAP_M = 1000
SPOT_RADIUS_M = 30
SPOT_MIN_HOUSEHOLDS = 4
SPOT_MIN_FROM_HOME_M = 400
PAIR_FAR_M = 1000
TRAVEL_MIN_KM = 3.0
TRAVEL_MAX_KMH = 60.0
OVERLAP_MIN = 5.0
NIGHT_HOURS = {21, 22, 23, 0, 1, 2, 3, 4}
TYPED_MAX_MIN = 180  # a typed interview longer than this is an entry error (e.g. AM/PM), not a real length
# Check 1 forms taken out after review (5 Dec 2026): the typed time is only 2-8 min longer than the SurveyCTO time
# and barely reaches the minimum (Irum Ikram, Jhoke Karloo 25 Nov and Khana Shareef 26 Nov).
A1_REVIEWED_OUT = {
    "uuid:82aad115-7149-4ba5-81d6-6987ea8fad7a",
    "uuid:d4f42458-e607-4d57-8605-d35c0a1b14dd",
    "uuid:98e96bdf-8d22-4147-8064-957040ffd9d6",
}

IMPOSSIBLE = "Impossible"
RED = "Red flag"

RESP_LABEL = {"1": "Father", "2": "Mother", "3": "Caregiver"}


def hav(lat1, lon1, lat2, lon2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def code(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    try:
        return str(int(float(v)))
    except Exception:
        return str(v).strip()


def norm_name(v) -> str:
    s = "" if pd.isna(v) else str(v).lower()
    s = re.sub(r"\b(muhammad|mohammad|muhammed|mohd|m)\b\.?", " ", s)
    return re.sub(r"[^a-z]", "", s)


def similar_names(a: str, b: str) -> bool:
    """Same father written two ways ("Qasir" / "Qasir Abbas", "Asmat Ullah" / "Asmutllah")."""
    from difflib import SequenceMatcher

    if not a or not b:
        return False
    if a == b or (len(a) >= 4 and a in b) or (len(b) >= 4 and b in a):
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.8


def clean_enum(v) -> str:
    """One spelling per enumerator: 'aisha.aman' -> 'Aisha Aman', 'Shafaq.zahra' -> 'Shafaq Zahra'."""
    s = re.sub(r"\(.*?\)", " ", str(v or ""))  # drop notes such as "(duplicate name received ...)"
    s = re.sub(r"[._]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return " ".join(w.capitalize() for w in s.split(" ")) if s else s


def fmt_dt(dt) -> str:
    return "" if dt is None or pd.isna(dt) else pd.Timestamp(dt).strftime("%d-%b %H:%M")


def km(m: float) -> str:
    return f"{m / 1000:.1f} km" if m >= 999.5 else f"{m:.0f} m"  # 999.6 m is "1.0 km", not "1000 m"


def norm_phone(v) -> str:
    s = re.sub(r"\D", "", "" if pd.isna(v) else str(v).split(".")[0])
    if s.startswith("92"):
        s = "0" + s[2:]
    if len(s) == 10 and s.startswith("3"):
        s = "0" + s
    return s


# ---------------------------------------------------------------- loading

def load(name: str, survey: str) -> pd.DataFrame:
    df = pd.read_csv(SURVEYS / name, low_memory=False)
    df = df[pd.to_numeric(df["district"], errors="coerce") == DISTRICT_CODE].copy()
    df["survey"] = survey
    for c in ("SubmissionDate", "starttime", "endtime"):
        df[c + "_dt"] = pd.to_datetime(df[c], format=TFMT, errors="coerce")
    df["active_min"] = pd.to_numeric(df["duration"], errors="coerce") / 60.0
    # Start/end times the enumerator types into the form (starttime1 / Endtime1)
    m0 = pd.to_datetime(df.get("starttime1"), format=TFMT, errors="coerce")
    m1 = pd.to_datetime(df.get("Endtime1"), format=TFMT, errors="coerce")
    manual = (m1 - m0).dt.total_seconds() / 60.0
    df["manual_min"] = manual.where(manual > 0)
    df["typed_start"], df["typed_end"] = m0, m1
    df["enum"] = df["enumerator_name"].map(clean_enum)
    df["girl"] = df["girl"].astype(str).str.strip()
    df["vcode"] = df["village"].map(code)
    df["resp"] = df["respondent"].map(code) if "respondent" in df.columns else ""

    pairs = _geo_point_pairs(df)
    geo_cols = sorted({c for p in pairs for c in p if c})
    alt_cols = {lat_c: lat_c.replace("Latitude", "Altitude") for lat_c, _, _ in pairs}
    geo_cols = sorted(set(geo_cols) | {c for c in alt_cols.values() if c in df.columns})

    def good_points(row):
        """GPS fixes we trust: accuracy <= GPS_ACC_MAX_M and a plausible altitude (bad network fixes
        show e.g. 3,242 m or -191 m in D.I. Khan). Then one stray capture is dropped as before."""
        out = []
        for p in _row_geo_points(row, pairs):
            if p["acc"] is not None and p["acc"] > GPS_ACC_MAX_M:
                continue
            alt = pd.to_numeric(row.get(alt_cols.get(p["lat_col"], "")), errors="coerce")
            if pd.notna(alt) and not (ALT_MIN_M <= alt <= ALT_MAX_M):
                continue
            out.append(p)
        return _drop_single_drift(out, DRIFT_M)

    first, last, n_pts = [], [], []
    for _, row in df[geo_cols].iterrows():
        pts = good_points(row)
        first.append((pts[0]["lat"], pts[0]["lon"]) if pts else (np.nan, np.nan))
        last.append((pts[-1]["lat"], pts[-1]["lon"]) if pts else (np.nan, np.nan))
        n_pts.append(len(pts))
    df["lat"], df["lon"] = [p[0] for p in first], [p[1] for p in first]
    df["lat_end"], df["lon_end"] = [p[0] for p in last], [p[1] for p in last]
    df["n_gps"] = n_pts

    if survey == "HH":
        def complete(r):
            col = {"1": "agree_consent_father", "2": "agree_consent_mother", "3": "agree_consent_caregiver"}.get(r["resp"])
            return bool(col) and code(r.get(col)) == "1"
    else:
        def complete(r):
            return (code(r.get("girl_available")) == "1" and code(r.get("parental_consent_agree")) == "1"
                    and code(r.get("child_consent_agree")) == "1")
    df["complete"] = df.apply(complete, axis=1)
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2026-11-10", help="first server submission date to include")
    ap.add_argument("--end", default=None, help="last server submission date to include (default: all)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    hh = load("Household_Survey.csv", "HH")
    gl = load("Girls_Survey.csv", "Girls")

    # Listed home GPS and father name per girl (from the HH preload)
    home: dict[str, tuple[float, float]] = {}
    father: dict[str, str] = {}
    for _, r in hh.iterrows():
        g = r["girl"]
        ll = str(r.get("latlon_label") or "").split()
        if g not in home and len(ll) >= 2:
            try:
                home[g] = (float(ll[0]), float(ll[1]))
            except ValueError:
                pass
        if g not in father and pd.notna(r.get("fathername_label")):
            father[g] = str(r["fathername_label"]).strip()

    # Primary phones per girl (to recognise sisters from one household)
    phones: dict[str, set[str]] = defaultdict(set)
    for _, r in hh.iterrows():
        for c in ("phonenumber", "phonenumber1"):
            p = norm_phone(r.get(c))
            if len(p) == 11 and p.startswith("03") and len(set(p[4:])) > 2:
                phones[r["girl"]].add(p)

    def same_household(g1: str, g2: str) -> bool:
        if g1 == g2:
            return True
        if similar_names(norm_name(father.get(g1)), norm_name(father.get(g2))):
            return True
        return bool(phones.get(g1, set()) & phones.get(g2, set()))

    cols_needed = ["survey", "KEY", "SubmissionDate_dt", "starttime_dt", "endtime_dt", "active_min", "manual_min",
                   "typed_start", "typed_end", "enum",
                   "enumerator_id", "deviceid", "vcode", "village_label", "girl", "girlname_label", "resp",
                   "complete", "lat", "lon", "lat_end", "lon_end", "n_gps", "violation_count", "text_audit"]
    allf = pd.concat([hh[cols_needed], gl[cols_needed]], ignore_index=True)
    allf["father"] = allf["girl"].map(father).fillna("")
    allf["home_lat"] = allf["girl"].map(lambda g: home.get(g, (np.nan, np.nan))[0])
    allf["home_lon"] = allf["girl"].map(lambda g: home.get(g, (np.nan, np.nan))[1])

    start = pd.Timestamp(args.start)
    end = pd.Timestamp(args.end) + pd.Timedelta(days=1) if args.end else pd.Timestamp.max
    allf["in_window"] = (allf["SubmissionDate_dt"] >= start) & (allf["SubmissionDate_dt"] < end)

    # Distance helpers
    def dist_home(r) -> float:
        if pd.isna(r["lat"]) or pd.isna(r["home_lat"]):
            return np.nan
        return hav(r["lat"], r["lon"], r["home_lat"], r["home_lon"])

    # Village reference points: median of every D.I. Khan interview in that village (all dates)
    vil_med = allf.dropna(subset=["lat"]).groupby("vcode")[["lat", "lon"]].median()

    # Drop listed homes that are obviously mistyped (e.g. longitude 24 instead of 70)
    def home_ok(r) -> bool:
        if pd.isna(r["home_lat"]) or r["vcode"] not in vil_med.index:
            return pd.notna(r["home_lat"])
        return hav(r["home_lat"], r["home_lon"], vil_med.at[r["vcode"], "lat"], vil_med.at[r["vcode"], "lon"]) <= LISTING_MAX_M

    bad_home = ~allf.apply(home_ok, axis=1)
    allf.loc[bad_home, ["home_lat", "home_lon"]] = np.nan
    allf["d_home"] = allf.apply(dist_home, axis=1)
    home_med = allf.dropna(subset=["home_lat"]).drop_duplicates("girl").groupby("vcode")[["home_lat", "home_lon"]].median()
    vil_gap = {}
    for v in vil_med.index:
        if v in home_med.index:
            vil_gap[v] = hav(vil_med.at[v, "lat"], vil_med.at[v, "lon"], home_med.at[v, "home_lat"], home_med.at[v, "home_lon"])

    def dist_village(r) -> float:
        if pd.isna(r["lat"]) or r["vcode"] not in vil_med.index:
            return np.nan
        n_v = (allf["vcode"] == r["vcode"]).sum()
        if n_v < 4:
            return np.nan
        return hav(r["lat"], r["lon"], vil_med.at[r["vcode"], "lat"], vil_med.at[r["vcode"], "lon"])

    allf["d_village"] = allf.apply(dist_village, axis=1)

    # Clock validity
    sub, st, et, act = allf["SubmissionDate_dt"], allf["starttime_dt"], allf["endtime_dt"], allf["active_min"]
    wall = (et - st).dt.total_seconds() / 60
    allf["wall_min"] = wall
    allf["clk_start_after_sub"] = st > sub + pd.Timedelta(minutes=2)
    allf["clk_end_after_sub"] = (et > sub + pd.Timedelta(minutes=5)) & ~allf["clk_start_after_sub"]
    allf["clk_end_before_start"] = wall < -1
    allf["clk_active_gt_wall"] = (act > wall + 5) & (wall >= -1)
    allf["clock_ok"] = ~(allf["clk_start_after_sub"] | allf["clk_end_after_sub"]
                         | allf["clk_end_before_start"] | allf["clk_active_gt_wall"])

    W = allf[allf["in_window"]].copy()

    # Main user of each tablet: most forms in the window (falls back to all dates)
    dev_owner = allf.groupby("deviceid")["enum"].agg(lambda s: s.value_counts().index[0]).to_dict()
    dev_owner.update(W.groupby("deviceid")["enum"].agg(lambda s: s.value_counts().index[0]).to_dict())
    cases: list[dict] = []

    def add(i, no: int, check: str, strength: str, evidence: str) -> None:
        r = allf.loc[i]
        cases.append({
            "Check #": no,
            "Check": check,
            "Strength": strength,
            "Survey": r["survey"],
            "Server date": fmt_dt(r["SubmissionDate_dt"])[:6],
            "Tablet start": fmt_dt(r["starttime_dt"]),
            "Typed start": fmt_dt(r["typed_start"]),
            "Typed end": fmt_dt(r["typed_end"]),
            "Enumerator": r["enum"],
            "Village": r["village_label"],
            "Girl ID": r["girl"],
            "Girl name": r["girlname_label"],
            "Father name": r["father"],
            "Respondent": RESP_LABEL.get(r["resp"], "Girl" if r["survey"] == "Girls" else ""),
            "Complete?": "Yes" if r["complete"] else "No",
            "Active min": None if pd.isna(r["active_min"]) else round(r["active_min"], 1),
            "Evidence": evidence,
            "Tablet ID": r["deviceid"],
            "KEY": r["KEY"],
            "Text audit": r["text_audit"],
            "_idx": i,
        })

    def floor_of(r) -> float:
        return GIRLS_FLOOR if r["survey"] == "Girls" else HH_FLOOR.get(r["resp"], 15.0)

    # 1 Tablet date/time changed AND the interview made to look longer: on a tablet whose clock was
    # changed by hand, SurveyCTO counted less than the minimum but the typed interview time reaches it.
    big_clock = defaultdict(set)  # tablet -> days with a large clock change (used by checks 15 and 16)
    for i, r in W.iterrows():
        bits = []
        big = False
        if r["clk_start_after_sub"]:
            gap_h = (r["starttime_dt"] - r["SubmissionDate_dt"]).total_seconds() / 3600
            big |= gap_h >= CLOCK_BIG_SHIFT_H
            bits.append(f"Tablet says the form started {fmt_dt(r['starttime_dt'])}, but the server received it "
                        f"{fmt_dt(r['SubmissionDate_dt'])}, {gap_h:.0f} hours earlier.")
        if r["clk_end_after_sub"]:
            gap_h = (r["endtime_dt"] - r["SubmissionDate_dt"]).total_seconds() / 3600
            big |= gap_h >= CLOCK_BIG_SHIFT_H
            bits.append(f"Tablet says the form was finished {fmt_dt(r['endtime_dt'])}, {gap_h:.1f} hours after the "
                        f"server already had it ({fmt_dt(r['SubmissionDate_dt'])}).")
        if r["clk_end_before_start"]:
            big = True
            bits.append(f"Form ends {fmt_dt(r['endtime_dt'])}, before it started {fmt_dt(r['starttime_dt'])}.")
        if r["clk_active_gt_wall"]:
            big = True
            bits.append(f"Form was open {r['active_min']:.0f} min, but start to end on the tablet is only "
                        f"{max(r['wall_min'], 0):.0f} min.")
        if not bits:
            continue
        if big:
            big_clock[r["deviceid"]].add(r["SubmissionDate_dt"].normalize())
        m, man = r["active_min"], r["manual_min"]
        if not r["complete"] or pd.isna(m) or pd.isna(man):
            continue
        floor = floor_of(r)
        if m < floor and floor <= man <= TYPED_MAX_MIN and r["KEY"] not in A1_REVIEWED_OUT:
            add(i, 1, "Tablet time changed, interview made to look longer", IMPOSSIBLE,
                "The tablet date or time was changed: " + " ".join(bits) + f" SurveyCTO counted only {m:.0f} min, "
                f"below the {floor:.0f}-minute minimum, but the typed interview time says {man:.0f} min.")

    # 2 Too fast: both the SurveyCTO time and the typed start/end are under the minimum.
    for i, r in W[W["complete"]].iterrows():
        m, man = r["active_min"], r["manual_min"]
        if pd.isna(m):
            continue
        floor = floor_of(r)
        who = (f"{RESP_LABEL.get(r['resp'], 'household').lower()} household" if r["survey"] == "HH"
               else "girls (with reading test)")
        if m < floor and pd.notna(man) and man < floor:
            add(i, 2, "Too fast", IMPOSSIBLE,
                f"Complete {who} interview: SurveyCTO counted {m:.1f} min and the typed start/end gives {man:.0f} min. "
                f"Both are below the {floor:.0f}-minute minimum.")
        elif m < floor and pd.isna(man):
            add(i, 2, "Too fast", RED,
                f"Complete {who} interview: SurveyCTO counted {m:.1f} min and there is no typed start/end. "
                f"Minimum is {floor:.0f} min.")
        elif m < SHORT_SCREEN_MIN:
            add(i, 2, "Too fast", RED,
                f"Complete {who} interview had only {m:.1f} min on screen, but the typed start/end gives {man:.0f} min.")

    # 3 Speed warnings
    for i, r in W.iterrows():
        vc = pd.to_numeric(r["violation_count"], errors="coerce")
        thr = SPEED_WARN[r["survey"]]
        if pd.notna(vc) and vc >= thr:
            med = W[W["survey"] == r["survey"]]["violation_count"].median()
            add(i, 3, "Many speed warnings", RED,
                f"{int(vc)} SurveyCTO speed warnings (team median {med:.0f}). Many questions were on screen for "
                "under about two seconds.")

    # 4 GPS moved during interview
    for i, r in W.iterrows():
        if r["n_gps"] < 2 or pd.isna(r["lat"]) or pd.isna(r["lat_end"]):
            continue
        d = hav(r["lat"], r["lon"], r["lat_end"], r["lon_end"])
        if d >= GPS_JUMP_M:
            add(i, 4, "GPS moved during interview", RED,
                f"First GPS of the form and last GPS are {km(d)} apart. Part of the form was filled away from "
                "the respondent.")

    # 5 Not at the girl's home
    for i, r in W.iterrows():
        dv, dh = r["d_village"], r["d_home"]
        gap = vil_gap.get(r["vcode"], np.nan)
        far_v = pd.notna(dv) and dv >= VILLAGE_FAR_M
        far_h = pd.notna(dh) and dh >= HOME_FAR_M and (pd.isna(gap) or gap < VILLAGE_LISTING_GAP_M)
        if not (far_v or far_h):
            continue
        parts = []
        if pd.notna(dv):
            parts.append(f"{km(dv)} from the middle of all other interviews in {r['village_label']}")
        if pd.notna(dh):
            parts.append(f"{km(dh)} from the girl's listed home")
        strength = RED  # a form can be filled later elsewhere, or the respondent met away from home
        add(i, 5, "Not at the girl's home", strength, "Interview GPS is " + " and ".join(parts) + ".")

    # 6 Interviewed away from home, at one spot (all dates in window, any enumerator).
    # Simplified on 6 Dec 2026 at the user's request. Take every form recorded SPOT_MIN_FROM_HOME_M+ from the
    # girl's listed home; forms within SPOT_RADIUS_M of each other form one spot. A spot counts when it has
    # SPOT_MIN_HOUSEHOLDS+ different households (sisters are one household); every form there is flagged.
    # Villages whose whole listing is off are reported separately; listed homes there can't be used.
    pts = W.dropna(subset=["lat", "home_lat"])
    pts = pts[pts["vcode"].map(lambda v: vil_gap.get(v, 0) < VILLAGE_LISTING_GAP_M)]
    farp = pts[pts["d_home"] >= SPOT_MIN_FROM_HOME_M]
    fidx = list(farp.index)
    flat, flon, fgirl = farp["lat"].to_numpy(), farp["lon"].to_numpy(), farp["girl"].to_numpy()
    parent = list(range(len(fidx)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i in range(len(fidx)):
        for j in range(i + 1, len(fidx)):
            if hav(flat[i], flon[i], flat[j], flon[j]) <= SPOT_RADIUS_M:
                parent[find(i)] = find(j)
    members: dict[int, list[int]] = defaultdict(list)
    for i in range(len(fidx)):
        members[find(i)].append(i)
    spot_rows, spot_of = [], {}
    for c, mem in members.items():
        households: list[str] = []
        for g in dict.fromkeys(fgirl[i] for i in mem):
            if not any(same_household(g, h) for h in households):
                households.append(g)
        if len(households) < SPOT_MIN_HOUSEHOLDS:
            continue
        n_girls = len(set(fgirl[i] for i in mem))
        for i in mem:
            add(fidx[i], 6, "Away from home, at one spot", RED,
                f"One of {n_girls} girls interviewed at this spot, each {SPOT_MIN_FROM_HOME_M} m+ from her own "
                f"home. This girl's listed home is {km(allf.at[fidx[i], 'd_home'])} from where the interview "
                "was recorded.")
            spot_rows.append(fidx[i])
            spot_of[fidx[i]] = c

    # 7 HH and Girls forms for the same girl far apart
    seen_pairs = set()
    have = allf.dropna(subset=["lat"])
    for g, grp in have.groupby("girl"):
        if not grp["in_window"].any() or len(grp) < 2:
            continue
        rows = list(grp.index)
        for x in range(len(rows)):
            for y in range(x + 1, len(rows)):
                a, b = allf.loc[rows[x]], allf.loc[rows[y]]
                if a["survey"] == b["survey"] and a["resp"] == b["resp"]:
                    continue  # duplicates handled in check 14
                d = hav(a["lat"], a["lon"], b["lat"], b["lon"])
                if d < PAIR_FAR_M:
                    continue
                key = tuple(sorted((rows[x], rows[y])))
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                # attach to the form that is farther from home / village (the likely "away" form)
                def away(r):
                    return r["d_home"] if pd.notna(r["d_home"]) else (r["d_village"] if pd.notna(r["d_village"]) else 0)
                tgt, oth = (rows[x], rows[y]) if away(a) >= away(b) else (rows[y], rows[x])
                if not allf.at[tgt, "in_window"]:
                    tgt, oth = oth, tgt
                o = allf.loc[oth]
                olabel = "Girls form" if o["survey"] == "Girls" else f"{RESP_LABEL.get(o['resp'], 'HH')} HH form"
                add(tgt, 7, "HH and Girls forms far apart", RED,
                    f"This form was recorded {km(d)} from the {olabel} for the same girl "
                    f"(by {o['enum']}, {fmt_dt(o['starttime_dt'])}). Both should be at the same home.")

    # 8 Impossible travel and 9 two tablets at once (valid clocks only)
    ok = W[W["clock_ok"] & W["starttime_dt"].notna()].sort_values("starttime_dt")
    for en, grp in ok.groupby("enum"):
        rows = list(grp.index)
        for x in range(1, len(rows)):
            a, b = allf.loc[rows[x - 1]], allf.loc[rows[x]]
            if a["starttime_dt"].date() != b["starttime_dt"].date():
                continue
            if pd.isna(a["lat"]) or pd.isna(b["lat"]):
                continue
            d = hav(a["lat"], a["lon"], b["lat"], b["lon"])
            mins = (b["starttime_dt"] - a["starttime_dt"]).total_seconds() / 60
            if d / 1000 >= TRAVEL_MIN_KM:
                speed = (d / 1000) / max(mins / 60, 1 / 60)
                if speed > TRAVEL_MAX_KMH:
                    add(rows[x], 8, "Impossible travel", IMPOSSIBLE,
                        f"Previous form ({a['village_label']}, started {fmt_dt(a['starttime_dt'])}) was {km(d)} away; "
                        f"this one started {mins:.0f} min later. That needs {speed:.0f} km/h.")
        for x in range(len(rows)):
            for y in range(x + 1, len(rows)):
                a, b = allf.loc[rows[x]], allf.loc[rows[y]]
                if a["deviceid"] == b["deviceid"]:
                    continue
                a0, a1 = a["starttime_dt"], a["starttime_dt"] + pd.Timedelta(minutes=a["active_min"] or 0)
                b0, b1 = b["starttime_dt"], b["starttime_dt"] + pd.Timedelta(minutes=b["active_min"] or 0)
                ov = (min(a1, b1) - max(a0, b0)).total_seconds() / 60
                if ov >= OVERLAP_MIN:
                    add(rows[y], 9, "Two tablets at the same time", IMPOSSIBLE,
                        f"{en} had another form open on a different tablet ({a['deviceid']}, {a['village_label']}, "
                        f"{fmt_dt(a0)} for {a['active_min']:.0f} min). The two overlap by {ov:.0f} min. "
                        "One person cannot run two interviews at once.")

    # 10 Another enumerator's tablet. Narrowed on 6 Dec 2026 at the user's request: only days when the named
    # enumerator sent no form from her own tablet(s), and the tablet's owner also sent her own forms from that
    # tablet the same day (server date).
    own_devs: dict[str, set] = defaultdict(set)
    for dv, ow in dev_owner.items():
        own_devs[ow].add(dv)
    w_day = W["SubmissionDate_dt"].dt.date
    for i, r in W.iterrows():
        owner = dev_owner.get(r["deviceid"])
        if not owner or owner == r["enum"]:
            continue
        day = r["SubmissionDate_dt"].date()
        own_used = ((W["enum"] == r["enum"]) & W["deviceid"].isin(own_devs.get(r["enum"], set())) & (w_day == day)).sum()
        same_day = ((W["deviceid"] == r["deviceid"]) & (W["enum"] == owner) & (w_day == day)).sum()
        if own_used or not same_day:
            continue
        add(i, 10, "Another enumerator's tablet", RED,
            f"Filed under {r['enum']} on tablet {r['deviceid']}, which is mainly used by {owner}. {r['enum']} sent no "
            f"form from her own tablet that day. The same tablet also sent {same_day} of {owner}'s own forms that day.")

    # 12 Same primary phone for different households
    ph_rows = []
    for i, r in hh.iterrows():
        for c in ("phonenumber", "phonenumber1"):
            p = norm_phone(r.get(c))
            if len(p) == 11 and p.startswith("03") and len(set(p[4:])) > 2:
                ph_rows.append((p, i, r["girl"], norm_name(r.get("fathername_label"))))
    ph = pd.DataFrame(ph_rows, columns=["ph", "i", "girl", "father"]).drop_duplicates(["ph", "i"])
    hh_key_to_all = dict(zip(allf.loc[allf["survey"] == "HH", "KEY"], allf.index[allf["survey"] == "HH"]))
    for p, grp in ph.groupby("ph"):
        if grp["girl"].nunique() < 2:
            continue
        for _, row in grp.iterrows():
            ai = hh_key_to_all.get(hh.at[row["i"], "KEY"])
            if ai is None or not allf.at[ai, "in_window"]:
                continue
            others = grp[~grp["father"].map(lambda f: similar_names(f, row["father"]))]
            if others.empty:
                continue
            names = sorted({father.get(g, "?") + f" ({allf.loc[allf['girl'] == g, 'village_label'].iloc[0]})"
                            for g in others["girl"]})
            add(ai, 12, "Same phone for different households", RED,
                f"Primary phone {p} is also the primary phone of {len(names)} other household(s): {', '.join(names)}.")

    # 13 Reading test marked without being given (Girls)
    wcols = [f"word{k}" for k in range(1, 73) if f"word{k}" in gl.columns]
    if wcols and "last_word" in gl.columns:
        gkey_to_all = dict(zip(allf.loc[allf["survey"] == "Girls", "KEY"], allf.index[allf["survey"] == "Girls"]))
        for i, r in gl.iterrows():
            ai = gkey_to_all.get(r["KEY"])
            if ai is None or not allf.at[ai, "in_window"]:
                continue
            marks = [pd.to_numeric(r.get(c), errors="coerce") for c in wcols]
            marks = [None if pd.isna(m) else int(m) for m in marks]
            if all(m is None for m in marks):
                continue
            lw = pd.to_numeric(r.get("last_word"), errors="coerce")
            inc = pd.to_numeric(r.get("incorrect"), errors="coerce")
            n_bad = sum(1 for m in marks if m in (2, 3))
            n_corr = sum(1 for m in marks if m == 1)
            att = [k for k, m in enumerate(marks, 1) if m in (1, 2)]
            prob = []
            if pd.notna(lw) and 1 <= lw <= 72:
                after = [k for k in att if k > lw]
                if len(after) >= 5:
                    prob.append(f"girl stopped at word {int(lw)} but {len(after)} later words are marked")
            if pd.notna(lw) and lw <= 0 and (n_corr + n_bad) > 0:
                prob.append(f"last word is {int(lw)} but {n_corr + n_bad} words are marked")
            if pd.notna(inc) and abs(int(inc) - n_bad) >= 5:
                prob.append(f"'incorrect' total is {int(inc)} but {n_bad} words are marked incorrect/no attempt")
            if prob:
                add(ai, 13, "Reading test record contradicts itself", RED,
                    "Reading test contradicts itself: " + "; ".join(prob) + ".")

    # 14 Same girl interviewed twice (same respondent)
    comp = allf[allf["complete"]]
    for (g, s, rp), grp in comp.groupby(["girl", "survey", "resp"]):
        if len(grp) < 2 or not grp["in_window"].any():
            continue
        grp = grp.sort_values("starttime_dt")
        for i, r in grp.iterrows():
            if not r["in_window"]:
                continue
            others = grp.drop(index=i)
            desc = "; ".join(f"{o['enum']} {fmt_dt(o['SubmissionDate_dt'])}" for _, o in others.iterrows())
            add(i, 14, "Same girl interviewed twice", RED,
                f"{len(grp)} complete {s} forms for this girl"
                + (f" with the same respondent ({RESP_LABEL.get(rp, rp)})" if s == "HH" else "")
                + f". Other form(s): {desc}.")

    # 15 Night interview (only where the tablet clock looks right). A tablet whose clock was
    # changed by hand within a day can still be 12 hours off (AM/PM), so those go to check 1.
    for i, r in W[W["clock_ok"]].iterrows():
        if pd.isna(r["starttime_dt"]) or r["starttime_dt"].hour not in NIGHT_HOURS:
            continue
        day = r["SubmissionDate_dt"].normalize()
        if any(abs((day - d).days) <= 1 for d in big_clock.get(r["deviceid"], ())):
            continue  # tablet clock changed by hand that day: the night time is not reliable
        add(i, 15, "Night interview", RED, f"Interview started at {r['starttime_dt'].strftime('%H:%M')}.")

    # 16 Typed interview time made up. The enumerator types the interview start/end
    # (starttime1/Endtime1). On a tablet whose clock is right, the typed end cannot be
    # before the form was opened, after the form was finished, or deep into the time the
    # next household's form was already open on the same tablet.
    bad_day = {(r["deviceid"], r["SubmissionDate_dt"].date()) for _, r in W[~W["clock_ok"]].iterrows()}
    for dev, days in big_clock.items():
        for d0 in days:
            for k in (-1, 0, 1):
                bad_day.add((dev, (d0 + pd.Timedelta(days=k)).date()))
    good = W[[(dv, sd.date()) not in bad_day for dv, sd in zip(W["deviceid"], W["SubmissionDate_dt"])]]
    good = good.sort_values("starttime_dt")
    next_form = {}
    for dev, grp in good.groupby("deviceid"):
        rows_ = list(grp.index)
        for x, ix in enumerate(rows_):
            for iy in rows_[x + 1:]:
                if allf.at[iy, "girl"] != allf.at[ix, "girl"] and \
                        allf.at[iy, "starttime_dt"].date() == allf.at[ix, "starttime_dt"].date():
                    next_form[ix] = iy
                    break
    typed_rows = []
    for i, r in good[good["complete"]].iterrows():
        t0, t1 = r["typed_start"], r["typed_end"]
        if pd.isna(t0) or pd.isna(t1) or t1 <= t0:
            continue
        # Typed AM for a daytime interview: an AM/PM slip, not a made-up time. The real time is then a guess,
        # so it is not compared with the next household's form (user's decision, 6 Dec 2026).
        am_slip = t0.hour < 6
        # A form first opened at night was saved and finished later in the day, so its opening time is not the
        # interview time (Shafaq Zahra, Aiman, 24 Nov; user's decision, 6 Dec 2026).
        opened_at_night = r["starttime_dt"].hour in NIGHT_HOURS
        hm = lambda t: t.strftime("%H:%M")
        soft = []
        nx = next_form.get(i)
        if nx is not None and not am_slip and not opened_at_night:
            n = allf.loc[nx]
            over = (t1 - n["starttime_dt"]).total_seconds() / 60
            if over > 10:
                soft.append(f"Typed interview {hm(t0)}–{hm(t1)}, but the next household's form "
                            f"({n['girlname_label']}) was already open on this tablet from {hm(n['starttime_dt'])}, "
                            f"{over:.0f} min before the typed end.")
        typed_rows.append((r["enum"], bool(soft), r["manual_min"], r["active_min"], r["survey"], r["resp"]))
        if soft:
            add(i, 16, "Typed time runs into the next household", RED,
                " ".join(soft) + f" The form was open on screen for {r['active_min']:.0f} min; "
                f"the typed time says {r['manual_min']:.0f} min.")

    # Enumerator-level pattern: typed interview time against SurveyCTO time
    pat = []
    typed_df = pd.DataFrame(typed_rows, columns=["enum", "bad", "typed", "screen", "survey", "resp"])
    for en in sorted(W["enum"].unique()):
        t_ = typed_df[typed_df["enum"] == en]
        floor_ = np.where(t_["survey"] == "Girls", GIRLS_FLOOR, np.where(t_["resp"] == "2", HH_FLOOR["2"], HH_FLOOR["1"]))
        pat.append({
            "Enumerator": en,
            "Complete forms with typed times (tablet clock OK)": len(t_),
            "Typed time runs into next household": int(t_["bad"].sum()),
            "% typed time runs into next household": round(100 * t_["bad"].mean(), 0) if len(t_) else None,
            "Median typed minutes": round(t_["typed"].median(), 1) if len(t_) else None,
            "Median SurveyCTO minutes": round(t_["screen"].median(), 1) if len(t_) else None,
            "Under the minimum on SurveyCTO time": int((t_["screen"] < floor_).sum()) if len(t_) else 0,
        })
    patterns_df = pd.DataFrame(pat)

    key_to_all = dict(zip(allf["KEY"], allf.index))
    in_win = lambda d_: (d_["SubmissionDate_dt"] >= start) & (d_["SubmissionDate_dt"] < end)

    # 18 Dead or absent parent recorded as present (or interviewed)
    REASON = {3: "lives in another city", 4: "lives in another country", 5: "has passed away"}
    hh_pres = [c for c in hh.columns if c.endswith("_presence")]
    gl_pres = [c for c in gl.columns if c.endswith("_presence")]
    has_code = lambda v, cde: cde in str(v).split()
    stmts = defaultdict(list)  # girl -> [(parent, reason code, raw hh index, enum, server time)]
    for ih, r in hh.iterrows():
        for parent, col in (("father", "father_unavailable1"), ("mother", "mother_unavailable1")):
            rc = pd.to_numeric(r.get(col), errors="coerce")
            if pd.notna(rc) and int(rc) in REASON:
                stmts[r["girl"]].append((parent, int(rc), ih, r["enum"], r["SubmissionDate_dt"]))
    for raw, survey, pres, codes in ((hh, "HH", hh_pres, {"father": "3", "mother": "4"}),
                                     (gl, "Girls", gl_pres, {"father": "2", "mother": "3"})):
        for i2, r in raw[in_win(raw)].iterrows():
            for parent, rc, ih, en_s, when in stmts.get(r["girl"], []):
                same_form = survey == "HH" and ih == i2
                days = abs((r["SubmissionDate_dt"] - when).days)
                fields = [c for c in pres if has_code(r.get(c), codes[parent])]
                as_resp = survey == "HH" and not same_form and r["complete"] and r["resp"] == ("1" if parent == "father" else "2")
                if not fields and not as_resp:
                    continue
                if rc == 5:
                    strength = IMPOSSIBLE
                elif (rc == 4 and days <= 3) or (rc == 3 and days == 0):
                    strength = RED
                else:
                    continue
                src = ("this same form" if same_form else
                       f"the {RESP_LABEL.get(hh.at[ih, 'resp'], 'HH')} HH form by {en_s} ({fmt_dt(when)})")
                what = (f"was interviewed as the respondent" if as_resp and not fields else
                        f"is recorded as present in the room ({', '.join(fields[:3])})")
                ai = key_to_all.get(r["KEY"])
                if ai is not None:
                    add(ai, 18, "Dead or absent parent recorded as present", strength,
                        f"In {src}, the girl's {parent} {REASON[rc]}. Yet in this form the {parent} {what}.")

    # ---------------------------------------------------------------- outputs
    cases_df = pd.DataFrame(cases)
    if cases_df.empty:
        print("No cases found.")
        return
    cases_df["_s"] = cases_df["Strength"].map({IMPOSSIBLE: 0, RED: 1})
    cases_df = cases_df.sort_values(["_s", "Check #", "Enumerator", "Server date"]).drop(columns="_s")

    # By form
    by_form = []
    for idx, grp in cases_df.groupby("_idx"):
        r = allf.loc[idx]
        n_imp = (grp["Strength"] == IMPOSSIBLE).sum()
        checks = sorted(set(zip(grp["Check #"], grp["Check"])))
        by_form.append({
            "Survey": r["survey"],
            "Server date": fmt_dt(r["SubmissionDate_dt"])[:6],
            "Enumerator": r["enum"],
            "Village": r["village_label"],
            "Girl ID": r["girl"],
            "Girl name": r["girlname_label"],
            "Father name": r["father"],
            "Respondent": RESP_LABEL.get(r["resp"], "Girl" if r["survey"] == "Girls" else ""),
            "Complete?": "Yes" if r["complete"] else "No",
            "Impossible signs": int(n_imp),
            "Red flags": int(len(checks) - len({c for c in grp.loc[grp['Strength'] == IMPOSSIBLE, 'Check']})),
            "Total signs": len(checks),
            "Checks": "; ".join(f"{n}. {c}" for n, c in checks),
            "KEY": r["KEY"],
            "Text audit": r["text_audit"],
        })
    by_form_df = pd.DataFrame(by_form).sort_values(["Impossible signs", "Total signs"], ascending=False)

    # Enumerator summary
    forms_win = W.groupby("enum").size()
    enum_rows = []
    for en, n in forms_win.items():
        sub_c = cases_df[cases_df["Enumerator"] == en]
        flagged = by_form_df[by_form_df["Enumerator"] == en]
        row = {"Enumerator": en, "Forms in window": int(n),
               "Forms with an impossible sign": int((flagged["Impossible signs"] > 0).sum()),
               "Forms with any sign": int(len(flagged))}
        row["% forms with impossible sign"] = round(100 * row["Forms with an impossible sign"] / n, 1)
        for k in range(1, 21):
            row[str(k)] = int((sub_c["Check #"] == k).sum())
        enum_rows.append(row)
    enum_df = pd.DataFrame(enum_rows).sort_values("Forms with an impossible sign", ascending=False)
    check_names = dict(zip(cases_df["Check #"], cases_df["Check"]))
    enum_df = enum_df.rename(columns={str(k): f"{k}. {check_names.get(k, '')}".strip() for k in range(1, 21)})
    enum_df = enum_df.loc[:, (enum_df != 0).any(axis=0) | enum_df.columns.isin(["Enumerator"])]

    # Village-level listing mismatch
    vrows = []
    for v, gap in sorted(vil_gap.items(), key=lambda t: -t[1]):
        if gap < VILLAGE_LISTING_GAP_M:
            continue
        vw = W[W["vcode"] == v]
        if vw.empty:
            continue
        vrows.append({"Village": vw["village_label"].mode().iloc[0], "Forms in window": len(vw),
                      "Girls": vw["girl"].nunique(), "Enumerators": ", ".join(sorted(vw["enum"].unique())),
                      "Distance between interviews and listed homes": km(gap),
                      "Reading": "All enumerators interviewed in one place far from where the girls were listed. "
                                 "Either the listing GPS is wrong or the team worked in the wrong place. "
                                 "Back-check a sample of these girls by phone."})
    village_df = pd.DataFrame(vrows)

    # One-spot summary (spots from check 6)
    spot_df, spot_forms_df = pd.DataFrame(), pd.DataFrame()
    if spot_rows:
        s = allf.loc[spot_rows].assign(spot=[spot_of[i] for i in spot_rows])
        rows, labels = [], {}
        for c, g in sorted(s.groupby("spot"), key=lambda t: -len(t[1])):
            vil = " / ".join(sorted(set(g["village_label"])))
            n = sum(1 for v in labels.values() if v.split(" (spot")[0] == vil)
            labels[c] = vil if n == 0 else f"{vil} (spot {n + 1})"
            rows.append({"Spot": labels[c], "Girls": g["girl"].nunique(), "Forms": len(g),
                         "Enumerators": ", ".join(sorted(set(g["enum"]))),
                         "First": g["SubmissionDate_dt"].min().strftime("%d-%b"),
                         "Last": g["SubmissionDate_dt"].max().strftime("%d-%b"),
                         "Nearest home (m)": round(g["d_home"].min()), "Farthest home (m)": round(g["d_home"].max())})
        spot_df = pd.DataFrame(rows)
        spot_forms_df = pd.DataFrame({"KEY": s["KEY"], "Spot": s["spot"].map(labels)})

    # Tablet clock summary
    clk = W[~W["clock_ok"]].copy()
    clk_df = pd.DataFrame()
    if not clk.empty:
        clk["Server date"] = clk["SubmissionDate_dt"].dt.strftime("%d-%b")
        clk["off_h"] = (clk["starttime_dt"] - clk["SubmissionDate_dt"]).dt.total_seconds() / 3600
        clk_df = (clk.groupby(["deviceid", "Server date"])
                  .agg(Owner=("deviceid", lambda x: dev_owner.get(x.iloc[0], "")),
                       Enumerators=("enum", lambda x: ", ".join(sorted(set(x)))),
                       Forms=("KEY", "size"),
                       **{"Max hours tablet start is after server receipt": ("off_h", "max")})
                  .reset_index().rename(columns={"deviceid": "Tablet ID"}))
        clk_df.iloc[:, -1] = clk_df.iloc[:, -1].clip(lower=0).round(1)

    # Check definitions
    defs = [
        (1, "Tablet time changed, interview made to look longer", IMPOSSIBLE, f"The tablet date or time was changed by hand (a form started or finished after the server already had it, ended before it started, or was open longer than start-to-end), AND SurveyCTO counted less than the minimum while the typed interview time reaches it (up to {TYPED_MAX_MIN:.0f} min; longer typed times are entry errors)."),
        (2, "Too fast", f"{IMPOSSIBLE} / {RED}", f"Impossible: complete interview where both the SurveyCTO time and the typed start/end are below the minimum (father/caregiver {HH_FLOOR['1']:.0f} min, mother {HH_FLOOR['2']:.0f} min, girls {GIRLS_FLOOR:.0f} min). Red flag: below the minimum with no typed time, or under {SHORT_SCREEN_MIN:.0f} min on screen although the typed time is longer."),
        (3, "Many speed warnings", RED, f"SurveyCTO speed warnings at or above {SPEED_WARN['HH']} (HH) / {SPEED_WARN['Girls']} (Girls)."),
        (4, "GPS moved during interview", RED, f"First and last precise GPS of the same form are {GPS_JUMP_M / 1000:.0f} km or more apart (one stray reading ignored)."),
        (5, "Not at the girl's home", RED, f"Precise interview GPS {VILLAGE_FAR_M / 1000:.0f} km+ from the middle of the village's other interviews, or {HOME_FAR_M / 1000:.0f} km+ from the girl's listed home (where the rest of the village matches the listing)."),
        (6, "Away from home, at one spot", RED, f"Girls from {SPOT_MIN_HOUSEHOLDS}+ households interviewed at one spot (forms within {SPOT_RADIUS_M} m of each other), each {SPOT_MIN_FROM_HOME_M} m+ from her own listed home. Households were called to one place, or forms were filled sitting in one place."),
        (7, "HH and Girls forms far apart", RED, f"Two forms for the same girl (father, mother, girl) recorded {PAIR_FAR_M / 1000:.0f} km+ apart."),
        (8, "Impossible travel", IMPOSSIBLE, f"Next interview by the same enumerator started too soon for the distance ({TRAVEL_MIN_KM:.0f} km+ at over {TRAVEL_MAX_KMH:.0f} km/h). Only forms with correct tablet time."),
        (9, "Two tablets at the same time", IMPOSSIBLE, f"Same enumerator has forms open on two tablets at the same time ({OVERLAP_MIN:.0f}+ min overlap)."),
        (10, "Another enumerator's tablet", RED, "Form sent from a tablet mainly used by another enumerator, on a day when the named enumerator sent no form from her own tablet and the tablet's owner also sent her own forms from it."),
        (12, "Same phone for different households", RED, "The same primary phone number is recorded for households with different fathers."),
        (13, "Reading test record contradicts itself", RED, "The 72 word marks, the last word read and the 'incorrect' total disagree by 5+ words. Some enumerators misuse the last-word and incorrect fields, so this is not proof on its own."),
        (14, "Same girl interviewed twice", RED, "Two or more complete forms for the same girl and the same respondent."),
        (15, "Night interview", RED, "Started between 21:00 and 05:00 on a tablet with correct time."),
        (16, "Typed time runs into the next household", RED, "The typed interview end runs 10+ min into the time the next household's form was already open on the same tablet. Only tablets with correct time; a typed time between 00:00 and 05:59 (AM/PM slip) and a form first opened at night are not used."),
        (18, "Dead or absent parent recorded as present", f"{IMPOSSIBLE} / {RED}", "A form says the girl's father or mother has passed away, lives in another country or lives in another city, yet a form for the same girl records that parent as present in the room or as the respondent. Impossible for a parent who has passed away; Red flag for one living abroad (within 3 days) or in another city (same day)."),
    ]
    counts = cases_df.groupby("Check #").agg(Cases=("KEY", "size"), Forms=("KEY", "nunique"),
                                             Enumerators=("Enumerator", "nunique"))
    defs_df = pd.DataFrame(defs, columns=["Check #", "Check", "Strength", "What it means"])
    defs_df = defs_df.merge(counts, left_on="Check #", right_index=True, how="left").fillna({"Cases": 0, "Forms": 0, "Enumerators": 0})
    for c in ("Cases", "Forms", "Enumerators"):
        defs_df[c] = defs_df[c].astype(int)

    lo = W["SubmissionDate_dt"].min().strftime("%d %b %Y")
    hi = W["SubmissionDate_dt"].max().strftime("%d %b %Y")
    head = pd.DataFrame({
        "": [f"D.I. Khan Household + Girls surveys, forms received {lo} to {hi}",
             f"Forms checked: {len(W)} ({(W['survey'] == 'HH').sum()} HH, {(W['survey'] == 'Girls').sum()} Girls)",
             f"Forms with at least one impossible sign: {(by_form_df['Impossible signs'] > 0).sum()}",
             f"Forms with any sign: {len(by_form_df)}",
             "Impossible = cannot happen in a genuine interview. Red flag = strong sign; verify with text audit, "
             "GPS map or a back-check call before action."]})

    out = Path(args.out) if args.out else ROOT / "District Reports" / f"DI_Khan_Fabrication_Checks_{datetime.now():%d-%b-%Y}.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    cases_out = cases_df.drop(columns="_idx")
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        head.to_excel(xw, "Summary", index=False, header=False)
        defs_df.to_excel(xw, "Summary", index=False, startrow=len(head) + 1)
        enum_df.to_excel(xw, "Enumerators", index=False)
        if not patterns_df.empty:
            patterns_df.to_excel(xw, "Enumerator patterns", index=False)
        by_form_df.to_excel(xw, "Forms to verify", index=False)
        cases_out.to_excel(xw, "All cases", index=False)
        if not village_df.empty:
            village_df.to_excel(xw, "Village GPS mismatch", index=False)
        if not spot_df.empty:
            spot_df.to_excel(xw, "One-spot villages", index=False)
        if not spot_forms_df.empty:
            spot_forms_df.to_excel(xw, sheet_name="One-spot forms", index=False)

    style(out)
    print(f"Wrote {out}")
    print(head.to_string(index=False, header=False))
    print(defs_df[["Check #", "Check", "Cases", "Forms", "Enumerators"]].to_string(index=False))
    print(enum_df.iloc[:, :5].to_string(index=False))


def style(path: Path) -> None:
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = load_workbook(path)
    hdr_fill = PatternFill("solid", fgColor="1F3864")
    imp_fill = PatternFill("solid", fgColor="F8CBAD")
    red_fill = PatternFill("solid", fgColor="FFF2CC")
    wide = {"Evidence": 90, "What it means": 90, "Checks": 60, "Reading": 70, "Text audit": 30, "KEY": 22,
            "Enumerators": 35}
    for ws in wb.worksheets:
        start_row = 1
        if ws.title == "Summary":
            for r in range(1, 6):
                ws.cell(r, 1).font = Font(bold=(r == 1), size=12 if r == 1 else 11)
            start_row = 7
        hdr = {c.value: c.column for c in ws[start_row] if c.value}
        for c in ws[start_row]:
            if c.value:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = hdr_fill
                c.alignment = Alignment(wrap_text=True, vertical="center")
        for name, col in hdr.items():
            letter = ws.cell(start_row, col).column_letter
            ws.column_dimensions[letter].width = wide.get(name, min(max(len(str(name)) + 2, 12), 28))
        if ws.title == "Summary":
            ws.column_dimensions["A"].width = 9
        strength_col = hdr.get("Strength")
        for row in ws.iter_rows(min_row=start_row + 1):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
            if strength_col:
                v = str(row[strength_col - 1].value or "")
                fill = imp_fill if v.startswith(IMPOSSIBLE) else (red_fill if v else None)
                if fill:
                    row[strength_col - 1].fill = fill
        if ws.title == "Forms to verify":
            col = hdr.get("Impossible signs")
            for row in ws.iter_rows(min_row=2):
                if col and (row[col - 1].value or 0) > 0:
                    row[col - 1].fill = imp_fill
        ws.freeze_panes = ws.cell(start_row + 1, 1)
    wb.save(path)


if __name__ == "__main__":
    main()
