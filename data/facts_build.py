#!/usr/bin/env python3
"""Facts: every number a page states, recounted from the CSVs without the generator or the model. Writes facts.json."""
import csv, datetime as dt, json, os, statistics as st
H = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(H, "out")
rd = lambda n: list(csv.DictReader(open(os.path.join(O, n), encoding="utf-8")))
P = lambda s: dt.datetime.strptime(s, "%Y-%m-%d %H:%M") if s else None; D = dt.date.fromisoformat
ASOF = D("2026-12-26"); N, F, B, K, C, HT = map(rd, ("room_nights.csv", "faults.csv", "blocks.csv", "on_the_books.csv", "calendar.csv", "hotels.csv"))
for x in N:
    x["d"] = D(x["StayDate"]); x["own"], x["ooo"], x["sold"], x["away"] = (int(x[c]) for c in ("RoomsOwned", "RoomsOutOfOrder", "RoomsSold", "GuestsTurnedAway")); x["rev"] = float(x["RoomRevenue"])
    x["lost"] = min(x["ooo"], x["away"]) * x["rev"] / x["sold"]
for f in F:
    for c in ("ReportedAt", "AcceptedAt", "FixedAt", "ReleasedAt"): f[c] = P(f[c])
S = lambda r, c: sum(x[c] for x in r); facts = []
def scoped(dax, ctx):
    """answer_check.py runs `dax` as written, so the filter goes inside it."""
    if not ctx: return dax
    c = []
    for k, v in ctx.items():
        col = "'Last Year Basis'[Basis]" if k == "Last Year Basis" else "'" + k.split("[")[0] + "'[" + k.split("[")[1]
        q = lambda x: str(x) if isinstance(x, int) else f'"{x}"'
        c.append(f"{col} IN {{ {', '.join(map(q, v))} }}" if isinstance(v, list) else f"{col} = {q(v)}")
    return f"CALCULATE ( {dax}, {', '.join(c)} )"
def add(i, dax, v, src, tol=None, ctx=None): facts.append(dict(id=i, dax=scoped(dax, ctx), value=v, tol=(0 if isinstance(v, int) else 0.0001 if abs(v) < 5 else 0.5) if tol is None else tol, source=src, **({"filter": ctx} if ctx else {})))
Y = lambda y: [x for x in N if x["d"].year == y]; hot = lambda r, h: [x for x in r if x["Hotel"] == h]
add("rooms", "[Rooms]", sum(int(h["Rooms"]) for h in HT), "hotels.csv"); add("nights", "COUNTROWS ( 'Room Night' )", len(N), "room_nights.csv rows")
exp = sum(x["ooo"] for x in N) * S(N, "rev") / S(N, "own"); most = sum(x["ooo"] for x in N) * S(N, "rev") / S(N, "sold")
add("lost", "[Lost Sales]", S(N, "lost"), "min(out of order, turned away) x that night's average rate, all nights"); add("lost_nights", "[Nights With Lost Sales]", sum(x["lost"] > 0 for x in N), "hotel nights where that is above 0")
nl = lambda r: sum(sum(x["ooo"] for x in g) * S(g, "rev") / S(g, "own") for g in [r] if g)
add("expected", "[Expected Loss]", sum(x["ooo"] * x["rev"] / x["own"] for x in N), "out-of-order room nights x RevPAR, night by night"); add("most", "[Highest Loss]", sum(x["ooo"] * x["rev"] / x["sold"] for x in N), "out-of-order room nights x average rate, night by night")
add("ooo_nights", "[Out-of-order Nights]", S(N, "ooo"), "room_nights.csv"); add("ooo_share", "[Out-of-order Share]", S(N, "ooo") / S(N, "own"), "of rooms owned"); add("full_nights", "[Full Nights]", sum(x["away"] > 0 for x in N), "hotel nights with guests turned away")
for y in (2025, 2026):
    r = Y(y); c = {"Date[Year]": y}
    add(f"occ_{y}", "[Occupancy]", S(r, "sold") / S(r, "own"), "sold / owned", ctx=c); add(f"adr_{y}", "[Average Rate]", S(r, "rev") / S(r, "sold"), "revenue / sold", .005, c); add(f"revpar_{y}", "[RevPAR]", S(r, "rev") / S(r, "own"), "revenue / owned", .005, c); add(f"lost_{y}", "[Lost Sales]", S(r, "lost"), "as lost", ctx=c)
add("lost_2025_to_date", "CALCULATE ( [Lost Sales], 'Date'[Date] >= DATE ( 2025, 1, 1 ) && 'Date'[Date] <= DATE ( 2025, 12, 25 ) )", S([x for x in Y(2025) if x["d"] <= dt.date(2025, 12, 25)], "lost"), "as lost, 2025 to 25 December")
for h in ("KL", "GT", "LK", "ML"): add(f"lost_{h}", "[Lost Sales]", S(hot(N, h), "lost"), "as lost", ctx={"Hotel[Hotel]": h}); add(f"ooo_{h}", "[Out-of-order Nights]", S(hot(N, h), "ooo"), "as ooo_nights", ctx={"Hotel[Hotel]": h})
# speed
add("faults", "[Faults]", len(F), "faults.csv rows"); add("open_faults", "[Open Faults]", sum(not f["ReleasedAt"] for f in F), "not released at the as-of time")
R = [f for f in F if f["ReleasedAt"] and f["Priority"] != "Planned"]; hr = lambda a, b, r: [(f[b] - f[a]).total_seconds() / 3600 for f in r]
def med(k, name, r, ctx=None): 
    for s, a, b in (("total", "ReportedAt", "ReleasedAt"), ("accept", "ReportedAt", "AcceptedAt"), ("fix", "AcceptedAt", "FixedAt"), ("inspect", "FixedAt", "ReleasedAt")): add(f"{k}{s}", {"total": "[Report To Ready Hours]", "accept": "[Hours To Accept]", "fix": "[Hours To Fix]", "inspect": "[Hours To Inspect]"}[s], st.median(hr(a, b, r)), f"median, released, not planned{name}", .005, ctx)
med("med_", "", R)
U = [f for f in R if f["Priority"] == "Urgent"]; med("urgent_", ", urgent", U, {"Fault[Priority]": "Urgent"})
for h in ("KL", "GT", "LK", "ML"): med(f"urgent_{h}_", ", urgent", [f for f in U if f["Hotel"] == h], {"Fault[Priority]": "Urgent", "Hotel[Hotel]": h})
FX = [f for f in F if f["FixedAt"] and f["Priority"] != "Planned"]; m = lambda a, b, f: (f[b] - f[a]).total_seconds() / 60
ok = {"Urgent": lambda f: m("ReportedAt", "AcceptedAt", f) <= 15 and m("ReportedAt", "FixedAt", f) <= 120, "Tonight": lambda f: f["FixedAt"].date() <= f["ReportedAt"].date() + dt.timedelta(days=f["ReportedAt"].hour >= 22), "Minor": lambda f: m("ReportedAt", "FixedAt", f) <= 4320}
for p in ok: r = [f for f in FX if f["Priority"] == p]; add(f"target_{p}", "[On Target]", sum(ok[p](f) for f in r) / len(r), "fixed faults that met the target", ctx={"Fault[Priority]": p})
# repeats
key = {}
for f in F: 
    if f["Priority"] != "Planned": key.setdefault((f["Room"], f["FaultGroup"]), []).append(f)
W30 = dt.timedelta(days=30); rep, ft, base = set(), 0, 0
for g in key.values():
    g.sort(key=lambda f: f["ReportedAt"])
    for f in g:
        if any(e["ReleasedAt"] and e is not f and dt.timedelta(0) < f["ReportedAt"] - e["ReleasedAt"] <= W30 for e in g): rep.add(f["FaultID"])
        if f["ReleasedAt"] and f["ReleasedAt"].date() + W30 <= ASOF:
            base += 1; ft += f["SentBack"] == "0" and not any(e is not f and dt.timedelta(0) < e["ReportedAt"] - f["ReleasedAt"] <= W30 for e in g)
np = [f for f in F if f["Priority"] != "Planned"]
add("repeats", "[Repeat Faults]", len(rep), "same room and fault group within 30 days of release, planned left out"); add("repeat_share", "[Repeat Share]", len(rep) / len(np), "of faults, planned left out"); add("first_time", "[Fixed First Time]", ft / base, "not sent back, not repeated in 30 days; released at least 30 days ago"); add("first_time_base", "[Judged Faults]", base, "denominator of first_time")
ac = [f for f in np if f["FaultGroup"] == "Air conditioning"]; add("repeat_ac", "[Repeat Share]", sum(f["FaultID"] in rep for f in ac) / len(ac), "air conditioning", ctx={"Fault[FaultGroup]": "Air conditioning"})
fl = [f for f in ac if f["Room"].split("-")[1][:-2] in ("7", "8", "9") and f["Hotel"] == "KL"]; add("repeat_kl789", "[Repeat Share]", sum(f["FaultID"] in rep for f in fl) / len(fl), "air conditioning, Kuala Lumpur floors 7 to 9", ctx={"Fault[FaultGroup]": "Air conditioning", "Hotel[Hotel]": "KL", "Room[Floor]": [7, 8, 9]})
# last year, fair match
g = {h["Hotel"]: h["SchoolGroup"] for h in HT}; link = {(c["Date"], c["SchoolGroup"]): c["LastYearNight"] for c in C}; ix = {(x["Hotel"], x["StayDate"]): x for x in N}
def pair(mode):
    a, b = [], []
    for x in Y(2026):
        ly = {"event": link[x["StayDate"], g[x["Hotel"]]], "weekday": str(x["d"] - dt.timedelta(364)), "date": str(x["d"].replace(year=2025))}[mode]
        if (x["Hotel"], ly) in ix: a.append(x); b.append(ix[x["Hotel"], ly])
    return a, b
for md, nm in (("event", "Same event"), ("weekday", "Same weekday"), ("date", "Same date")):
    a, b = pair(md); add(f"ly_{md}_nights", "[Matched Nights]", len(a), f"2026 nights with a match, {nm}", ctx={"Date[Year]": 2026, "Last Year Basis": nm}); add(f"ly_{md}_distinct", "[Different Last Year Nights]", len({(x["Hotel"], x["StayDate"]) for x in b}), f"different 2025 nights behind the matches, {nm}", ctx={"Date[Year]": 2026, "Last Year Basis": nm}); add(f"ly_{md}_ty_revpar", "[RevPAR Matched]", S(a, "rev") / S(a, "own"), f"2026, matched nights only, {nm}", .005, {"Date[Year]": 2026, "Last Year Basis": nm}); add(f"ly_{md}_revpar", "[RevPAR Last Year]", S(b, "rev") / S(b, "own"), nm, .005, {"Date[Year]": 2026, "Last Year Basis": nm}); add(f"ly_{md}_change", "[RevPAR Change]", (S(a, "rev") / S(a, "own")) / (S(b, "rev") / S(b, "own")) - 1, nm, ctx={"Date[Year]": 2026, "Last Year Basis": nm})
mar = {md: [(x, y) for x, y in zip(*pair(md)) if x["d"].month == 3] for md in ("event", "weekday", "date")}
for md in mar: a, b = zip(*mar[md]); add(f"ly_mar_{md}", "[RevPAR Change]", (S(a, "rev") / S(a, "own")) / (S(b, "rev") / S(b, "own")) - 1, f"March 2026, {md}", ctx={"Date[Month No]": 202603, "Last Year Basis": dict(event="Same event", weekday="Same weekday", date="Same date")[md]})
# ahead
OP = [b for b in B if b["BlockType"] == "Out of order" and not b["ReturnedAt"]]; bk = {(k["SnapshotDate"], k["Hotel"], k["StayDate"]): int(k["RoomsBooked"]) for k in K}; cap = {h["Hotel"]: int(h["Rooms"]) for h in HT}; ahead = []
for i in range(0, 37):
    d = ASOF + dt.timedelta(i)
    for h in cap:
        o = sum(b["Hotel"] == h and (D(b["ReturnDate"]) > d or D(b["ReturnDate"]) <= ASOF) for b in OP); can = cap[h] - o; now = bk[str(ASOF), h, str(d)]; wk = bk.get((str(ASOF - dt.timedelta(7)), h, str(d)))
        ly = link[str(d), g[h]]; lb = bk.get((str(D(ly) - dt.timedelta(i)), h, ly)) if ly else None; fin = ix[h, ly]["sold"] if (h, ly) in ix else None
        e = None if lb is None or fin is None else min(can, now + max(0, fin - lb)); y = [x for x in hot(N, h) if x["d"] >= dt.date(2025, 12, 26)]; lim = S(y, "sold") / (S(y, "own") - S(y, "ooo")) - .10
        ahead.append(dict(h=h, d=d, can=can, now=now, wk=wk, lb=lb, fin=fin, e=e, lim=lim))
add("ahead_booked", "[Rooms Booked]", sum(a["now"] for a in ahead), "snapshot 26 Dec 2026, nights 26 Dec 2026 to 31 Jan 2027"); add("ahead_pickup", "[Pickup 7 Days]", sum(a["now"] - a["wk"] for a in ahead if a["wk"] is not None), "against snapshot 19 Dec 2026"); add("ahead_can", "[Rooms We Can Sell]", sum(a["can"] for a in ahead), "owned minus open out-of-order blocks")
j = [a for a in ahead if a["e"] is not None]; add("ahead_pace", "[Pace]", sum(a["now"] - a["lb"] for a in j), "booked now minus booked at the same distance last year, matched nights"); add("ahead_expected_occ", "[Expected Occupancy]", sum(a["e"] for a in j) / sum(a["can"] for a in j), "booked plus last year's later bookings, capped"); add("quiet", "[Quiet Nights]", sum(a["e"] / a["can"] <= a["lim"] for a in j), "expected occupancy at least 10 points under the hotel's own average of the last 12 months, both on rooms that can be sold"); add("ahead_nomatch", "[Nights Without A Match]", len(ahead) - len(j), "no last-year booking record")
add("open_blocks", "[Rooms Blocked Now]", sum(not b["ReturnedAt"] for b in B), "blocks.csv not returned"); add("open_ooo", "[Out Of Order Now]", len(OP), "of which out of order"); add("late_blocks", "[Blocks Past Return Date]", sum(not b["ReturnedAt"] and D(b["ReturnDate"]) <= ASOF for b in B), "return date today or earlier")
chk = {}
for b in B:
    if b["BlockType"] == "Out of order":
        d, e = D(b["FromDate"]), (P(b["ReturnedAt"]).date() if b["ReturnedAt"] else ASOF)
        while d < e and d < ASOF: chk.setdefault((b["Hotel"], str(d)), set()).add(b["Room"]); d += dt.timedelta(1)
bad = [(x["Hotel"], x["StayDate"]) for x in N if len(chk.get((x["Hotel"], x["StayDate"]), ())) != x["ooo"]]
json.dump(dict(about="Facts, recounted from data/out by facts_build.py. Synthetic data. answer_check.py compares the model with them.", anchor=str(ASOF), facts=facts), open(os.path.join(H, "facts.json"), "w"), indent=1)
print(len(facts), "facts; hotel nights where blocks.csv and room_nights.csv disagree on out-of-order rooms:", len(bad), "of", len(N)); json.dump([{k: str(v) for k, v in a.items()} for a in ahead], open(os.path.join(H, "_ahead.json"), "w"))
for f in facts: print(f["id"], round(f["value"], 4), end=" | ")
