#!/usr/bin/env python3
"""Room Ready sample data. Synthetic: Tujuh Serai Hotels is a fictional company. Standard library only, fixed seed.
Writes data/out/*.csv. Holiday and school dates: the BKPP and KPM lists, checked 2026-12-26.
Usage: python3 gen_data.py [out dir]"""
import csv, datetime as dt, math, os, random, sys
R = random.Random(4545); D = dt.date; TD = dt.timedelta; DT = dt.datetime
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
START, ASOF, END = D(2025, 1, 1), D(2026, 12, 26), D(2027, 1, 31)
days = lambda a, b: [a + TD(i) for i in range((b - a).days + 1)]
HOTELS = {  # code: name, state, rooms, floors, first floor, school group, base demand, rate, booking curve days, weekday shape Mon..Sun
 "KL": ("Tujuh Serai Kuala Lumpur", "Kuala Lumpur", 210, 14, 5, "B", .665, 246, 9, (1.12, 1.18, 1.18, 1.08, .88, .84, .74)),
 "GT": ("Tujuh Serai George Town", "Penang", 160, 10, 3, "B", .525, 219, 14, (.84, .84, .86, .92, 1.18, 1.42, .92)),
 "LK": ("Tujuh Serai Langkawi", "Kedah", 140, 7, 1, "A", .462, 238, 21, (.88, .88, .92, 1.08, 1.22, 1.16, .90)),
 "ML": ("Tujuh Serai Melaka", "Melaka", 130, 10, 2, "B", .392, 176, 12, (.80, .80, .82, .90, 1.22, 1.72, .94))}
# ---------------------------------------------------------------- calendar
EV = {  # event: (first day per year, offsets that count as the event window)
 "Chinese New Year": ({2025: D(2025, 1, 29), 2026: D(2026, 2, 17)}, -1, 4),
 "Hari Raya Aidilfitri": ({2025: D(2025, 3, 31), 2026: D(2026, 3, 21)}, -2, 5),
 "Hari Raya Haji": ({2025: D(2025, 6, 7), 2026: D(2026, 5, 27)}, -1, 2),
 "Wesak Day": ({2025: D(2025, 5, 12), 2026: D(2026, 5, 31)}, -2, 0),
 "Awal Muharram": ({2025: D(2025, 6, 27), 2026: D(2026, 6, 17)}, 0, 0),
 "Prophet Muhammad's Birthday": ({2025: D(2025, 9, 5), 2026: D(2026, 8, 25)}, 0, 0),
 "Deepavali": ({2025: D(2025, 10, 20), 2026: D(2026, 11, 8)}, -2, 0),
 "Merdeka Day": ({2025: D(2025, 8, 31), 2026: D(2026, 8, 31)}, -1, 0),
 "Malaysia Day": ({2025: D(2025, 9, 16), 2026: D(2026, 9, 16)}, -1, 0),
 "Christmas and New Year": ({2024: D(2024, 12, 25), 2025: D(2025, 12, 25), 2026: D(2026, 12, 25)}, -1, 7)}
RAMADAN = {2025: (D(2025, 3, 2), D(2025, 3, 28)), 2026: (D(2026, 2, 19), D(2026, 3, 18))}
SCHOOL = {"A": {"Early-year break": {2025: (D(2025, 1, 17), D(2025, 2, 15))}, "March break": {2026: (D(2026, 3, 20), D(2026, 3, 28))},
  "Mid-year break": {2025: (D(2025, 5, 29), D(2025, 6, 9)), 2026: (D(2026, 5, 22), D(2026, 6, 6))},
  "September break": {2025: (D(2025, 9, 12), D(2025, 9, 20)), 2026: (D(2026, 8, 28), D(2026, 9, 5))},
  "Year-end break": {2025: (D(2025, 12, 19), D(2026, 1, 10)), 2026: (D(2026, 12, 4), D(2027, 1, 2))}},
 "B": {"Early-year break": {2025: (D(2025, 1, 18), D(2025, 2, 16))}, "March break": {2026: (D(2026, 3, 21), D(2026, 3, 29))},
  "Mid-year break": {2025: (D(2025, 5, 29), D(2025, 6, 9)), 2026: (D(2026, 5, 23), D(2026, 6, 7))},
  "September break": {2025: (D(2025, 9, 13), D(2025, 9, 21)), 2026: (D(2026, 8, 29), D(2026, 9, 6))},
  "Year-end break": {2025: (D(2025, 12, 20), D(2026, 1, 11)), 2026: (D(2026, 12, 5), D(2027, 1, 3))}}}
def event(d):
    for n, (f, a, b) in EV.items():
        for y, s in f.items():
            if s + TD(a) <= d <= s + TD(b): return n, y, (d - s).days
    return None
def ramadan(d): return next((y for y, (a, b) in RAMADAN.items() if a <= d <= b), None)
def school(g, d):
    for n, ys in SCHOOL[g].items():
        for y, (a, b) in ys.items():
            if a <= d <= b: return n, y
    return None
def special(g, d): return bool(event(d) or ramadan(d) or school(g, d))
def last_year(g, d):
    """Fair last-year night and why. Festival: same day of the festival. Ramadan or school break: same weekday, same week of it.
    Other nights: same weekday 364 days back, moved by whole weeks when that night was special last year.
    A special night with nothing like it in the calendar year before has no match."""
    e = event(d)
    if e and e[1] - 1 in EV[e[0]][0]: return EV[e[0]][0][e[1] - 1] + TD(e[2]), "Same festival day"
    for lab, cur, prev in ([("Same week of Ramadan", RAMADAN[ramadan(d)], RAMADAN.get(ramadan(d) - 1))] if ramadan(d) else []) + \
            ([("Same week of school break", SCHOOL[g][school(g, d)[0]][school(g, d)[1]], SCHOOL[g][school(g, d)[0]].get(school(g, d)[1] - 1))] if school(g, d) else []):
        if prev:
            x = prev[0] + TD((d - cur[0]).days // 7 * 7); x += TD((d.weekday() - x.weekday()) % 7)
            while x > prev[1]: x -= TD(7)
            if x >= prev[0] and x.year == d.year - 1 and not (event(x) and not event(d)): return x, lab
    if special(g, d): return None, "No fair match"   # special this year, nothing like it on record last year: left out of both sides
    for k in (0, -7, 7, -14, 14, -21, 21, -28, 28):
        x = d - TD(364) + TD(k)
        if not special(g, x): return x, "Same weekday" if k == 0 else "Same weekday, moved"
    return None, "No fair match"
FEST = {"Chinese New Year": (.72, 1.75, 1.7, 1.75), "Hari Raya Aidilfitri": (.60, 1.60, 1.85, 1.75), "Hari Raya Haji": (.82, 1.35, 1.5, 1.4),
 "Wesak Day": (.92, 1.3, 1.3, 1.35), "Awal Muharram": (.9, 1.15, 1.2, 1.2), "Prophet Muhammad's Birthday": (.9, 1.15, 1.2, 1.2),
 "Deepavali": (.9, 1.35, 1.35, 1.35), "Merdeka Day": (1.05, 1.3, 1.3, 1.35), "Malaysia Day": (.95, 1.25, 1.3, 1.3), "Christmas and New Year": (1.02, 1.55, 1.85, 1.6)}
BUSY = {}   # invented busy spells (a conference, a run, a show): start night, nights, lift
for _h, _n, _wd, _len, _up in (("KL", 26, (0, 1, 2), (2, 3), 1.27), ("GT", 15, (4, 5), (2, 2), 1.24), ("LK", 14, (3, 4), (2, 3), 1.32), ("ML", 13, (4, 5), (2, 2), 1.20)):
    for _ in range(_n):
        a = START + TD(R.randrange((END - START).days)); a += TD((R.choice(_wd) - a.weekday()) % 7)
        if ramadan(a): continue
        for k in range(R.choice(_len)): BUSY[_h, a + TD(k)] = _up
def demand(i, h, d):
    n, st, rooms, fl, f0, g, base, rate, tau, wd = HOTELS[h]
    e, s = event(d), school(g, d); w = wd[d.weekday()]; m = 1.0
    if e: m = FEST[e[0]][i]; w = 1 + (w - 1) * (.35 if m > 1.4 else .8)
    if s and h != "KL": m = max(m, (1, 1.2, 1.42, 1.25)[i] + (.15 if s[0] == "Year-end break" else 0))
    if ramadan(d) and not e: m *= (.84, .74, .60, .70)[i]
    m *= 1 + .05 * math.sin((d.timetuple().tm_yday - 120) / 365 * 2 * math.pi); m *= 1.03 if d.year >= 2026 else 1; m *= BUSY.get((h, d), 1)
    return rooms * base * w * m * math.exp(R.gauss(0, .11))
# ---------------------------------------------------------------- rooms
rooms = []
for h, (n, st, cnt, fl, f0, *_ ) in HOTELS.items():
    per = math.ceil(cnt / fl)
    for k in range(cnt):
        f = f0 + k // per; no = f"{f}{k % per + 1:02d}"
        rooms.append(dict(Room=f"{h}-{no}", Hotel=h, Floor=f, RoomType="Suite" if k % per == per - 1 else "Deluxe" if k % 3 == 0 else "Standard",
                          RenovatedYear={"KL": 2012 if f in (7, 8, 9) else 2021, "GT": 2014 if f < 7 else 2022, "LK": 2015 if f < 4 else 2023, "ML": 2018}[h]))
byroom = {r["Room"]: r for r in rooms}
# ---------------------------------------------------------------- faults
F = {  # group: (weight, [(item, weight, P urgent, tonight, minor)])
 "Air conditioning": (31, [("Not cold", 60, .34, .46, .20), ("Water dripping", 25, .45, .40, .15), ("Noisy", 15, .05, .35, .60)]),
 "Plumbing": (21, [("Toilet not flushing", 30, .60, .35, .05), ("Water leak", 25, .62, .30, .08), ("Slow drain", 30, .08, .47, .45), ("No hot water", 15, .40, .50, .10)]),
 "Electrical": (13, [("Light not working", 65, .04, .36, .60), ("Socket not working", 35, .10, .40, .50)]),
 "Door and lock": (12, [("Key card not read", 60, .55, .40, .05), ("Door does not close", 40, .45, .45, .10)]),
 "TV and Wi-Fi": (12, [("No TV picture", 55, .04, .56, .40), ("Weak Wi-Fi", 45, .03, .42, .55)]),
 "Furniture and fittings": (11, [("Broken fitting", 60, .03, .27, .70), ("Curtain rail loose", 40, .02, .23, .75)])}
STAFF = {h: dict(att=[f"{h} Attendant {i}" for i in range(1, 9)], tech=[f"{h} Technician {i}" for i in range(1, 5)], sup=[f"{h} Supervisor {i}" for i in range(1, 3)], mgr=[f"{h} Duty Manager {i}" for i in range(1, 3)]) for h in HOTELS}
def pick(pairs): return R.choices([p[0] for p in pairs], [p[1] for p in pairs])[0]
def ln(med, s): return med * math.exp(R.gauss(0, s))
MN = lambda x: TD(minutes=round(x))
def work(t, start=8, stop=22):
    """Move a time into working hours."""
    if t.hour >= stop: return DT.combine(t.date() + TD(1), dt.time(start)) + MN(R.uniform(5, 60))
    return DT.combine(t.date(), dt.time(start)) + MN(R.uniform(5, 60)) if t.hour < start else t
def inspect(t, h):
    """Supervisors inspect between 10:00 and 17:00, in rounds; George Town and Melaka have one round a day."""
    rounds = {"KL": (10, 12, 14, 16), "GT": (15,), "LK": (11, 15), "ML": (14,)}[h]
    for k in range(3):
        for r in rounds:
            x = DT.combine(t.date() + TD(k), dt.time(r)) + MN(R.uniform(0, 70))
            if x > t + MN(8): return x
NOW = DT.combine(ASOF, dt.time(14, 30)); faults, blocks = [], []
def add_fault(rm, when, grp=None, depth=0):
    h = rm["Hotel"]; old = rm["RenovatedYear"] < 2016
    if grp is None:
        w = [(g, v[0] * (1.9 if g == "Air conditioning" and old else 1)) for g, v in F.items()]; grp = pick(w)
    it = pick([(x, x[1]) for x in F[grp][1]]); pr = R.choices(["Urgent", "Tonight", "Minor"], it[2:5])[0]
    if depth == 0 and R.random() < .05: pr = "Planned"
    hr = R.choice([9, 10, 10, 11, 11, 11, 12, 12, 13, 14, 15]) if R.random() < .84 else R.choice([7, 18, 19, 20, 21, 22, 23]); t0 = DT.combine(when, dt.time(hr, R.randrange(60)))
    if t0 > NOW: return
    med = {"KL": .9, "GT": 1.25, "LK": 1.1, "ML": 1.0}[h]
    acc = work(t0 + MN(ln({"Urgent": 8, "Tonight": 26, "Minor": 190, "Planned": 900}[pr] * med, .62)), 7, 23)
    parts = R.random() < {"Air conditioning": .17, "Door and lock": .10, "Electrical": .05}.get(grp, .04)
    fx = work(acc + MN(ln({"Urgent": 58, "Tonight": 75, "Minor": 900, "Planned": 2600}[pr], .55)) + (TD(days=ln(6.4, .55)) if parts else TD(0)), 8, 22)
    back = 0; rel = inspect(fx, h)
    while R.random() < .055 and back < 2: back += 1; fx = work(rel + MN(ln(95, .5)), 8, 22); rel = inspect(fx, h)
    f = dict(FaultID="", Room=rm["Room"], Hotel=h, FaultGroup=grp, FaultItem=it[0], Priority=pr, ReportedAt=t0, AcceptedAt=acc, FixedAt=fx, ReleasedAt=rel, SentBack=back,
             WaitingParts="Yes" if parts else "No", ReportedBy=R.choice(STAFF[h]["att"]), Technician=R.choice(STAFF[h]["tech"]), ReleasedBy=R.choice(STAFF[h]["sup"]), _pr=pr)
    faults.append(f)
    if rel.date() > t0.date() and (pr == "Urgent" or parts):   # overnight: a manager may block the room
        if R.random() < .90:
            kind = "Out of order" if R.random() < (.84 if pr == "Urgent" else .66) else "Out of service"
            plan = t0.date() + TD(days=max(1, round((rel.date() - t0.date()).days * R.uniform(.55, 1.15))))
            blocks.append(dict(Room=rm["Room"], Hotel=h, BlockType=kind, Reason=grp, Fault=f, FromDate=t0.date(), ReturnDate=plan, _end=rel, SetBy=R.choice(STAFF[h]["mgr"])))
    p = .30 if (h == "KL" and rm["Floor"] in (7, 8, 9) and grp == "Air conditioning") else .165 if grp == "Air conditioning" else .07
    if depth < 3 and R.random() < p: add_fault(rm, rel.date() + TD(days=R.randint(2, 28)), grp, depth + 1)
for d in days(START, ASOF):
    for rm in rooms:
        if R.random() < (1 / 178) * (1.45 if rm["RenovatedYear"] < 2016 else .85): add_fault(rm, d)
# the last days, so that the app and the "right now" page have open work
for h, grp, back, n in (("KL", "Air conditioning", 0, 3), ("KL", "Plumbing", 0, 1), ("GT", "Plumbing", 1, 2), ("GT", "Door and lock", 0, 2), ("LK", "Air conditioning", 2, 3), ("LK", "Electrical", 0, 1), ("ML", "TV and Wi-Fi", 0, 1), ("ML", "Air conditioning", 1, 2)):
    for rm in R.sample([r for r in rooms if r["Hotel"] == h], n): add_fault(rm, ASOF - TD(back), grp, 3)
# planned work: whole-floor jobs with a planned and a real return date
JOBS = [("ML", (6,), 11, D(2025, 3, 3), D(2025, 3, 26), D(2025, 3, 25), "Carpet and paint"), ("KL", (12,), 12, D(2025, 5, 5), D(2025, 5, 30), D(2025, 6, 6), "Bathroom renewal"),
        ("GT", (4,), 14, D(2025, 8, 18), D(2025, 9, 11), D(2025, 9, 22), "Air conditioning renewal"), ("LK", (1,), 18, D(2025, 11, 10), D(2025, 12, 17), D(2025, 12, 31), "Bathroom renewal"),
        ("LK", (5,), 2, D(2026, 12, 12), D(2026, 12, 20), D(2027, 1, 6), "Plumbing"), ("GT", (7,), 1, D(2026, 12, 17), D(2026, 12, 23), D(2026, 12, 31), "Air conditioning"),
        ("KL", (9,), 12, D(2026, 12, 7), D(2027, 1, 8), D(2027, 1, 8), "Air conditioning renewal"), ("GT", (5,), 14, D(2026, 2, 23), D(2026, 3, 18), D(2026, 3, 17), "Carpet and paint"),
        ("ML", (4,), 11, D(2026, 5, 25), D(2026, 6, 12), D(2026, 6, 15), "Air conditioning renewal"), ("KL", (8,), 12, D(2026, 9, 7), D(2026, 9, 25), D(2026, 10, 2), "Air conditioning renewal")]
for h, fl, n, a, plan, end, why in JOBS:
    for rm in [r for r in rooms if r["Hotel"] == h and r["Floor"] in fl][:n]:
        blocks.append(dict(Room=rm["Room"], Hotel=h, BlockType="Out of order", Reason=why, Fault=None, FromDate=a, ReturnDate=plan, _end=DT.combine(end, dt.time(15)), SetBy=STAFF[h]["mgr"][0]))
faults.sort(key=lambda f: (f["ReportedAt"], f["Room"])); blocks.sort(key=lambda b: (b["FromDate"], b["Room"]))
for i, f in enumerate(faults, 1): f["FaultID"] = f"F-{i:05d}"
for f in faults:   # what is known at the as-of time
    f["Status"] = "Released"
    for c, s in (("ReleasedAt", "Fixed"), ("FixedAt", "Accepted"), ("AcceptedAt", "Reported")):
        if f[c] > NOW: f[c] = ""; f["Status"] = s
    if f["Status"] == "Accepted" and f["WaitingParts"] == "Yes": f["Status"] = "Waiting for parts"
    if not f["ReleasedAt"]: f["ReleasedBy"] = ""
for i, b in enumerate(blocks, 1):
    b["BlockID"] = f"B-{i:04d}"; b["FaultID"] = b["Fault"]["FaultID"] if b["Fault"] else ""; b["ReturnedAt"] = b["_end"] if b["_end"] <= NOW else ""
blk = {}
for b in blocks:   # a room is lost for the night of d when it is blocked at the end of d
    if b["BlockType"] == "Out of order":
        for d in days(b["FromDate"], min(b["_end"].date() - TD(1), END)): blk.setdefault((b["Hotel"], d), set()).add(b["Room"])
# ---------------------------------------------------------------- nights and bookings
nights, books, FIN = [], [], {}
for d in days(START - TD(60), END):
    for i, h in enumerate(HOTELS):
        n, st, cnt, fl, f0, g, base, rate, tau, wd = HOTELS[h]; ooo = len(blk.get((h, d), ())); dem = demand(i, h, d); can = cnt - ooo
        sold = min(round(dem), can); away = max(0, round(dem) - can); occ = sold / cnt
        FIN[h, d] = (sold, tau * math.exp(R.gauss(0, .14)))
        if START <= d < ASOF:   # the last closed night is the night before the as-of day
            adr = rate * (1 + .42 * (occ - .58)) * (1.12 if event(d) and occ > .7 else 1) * math.exp(R.gauss(0, .025)); ly, why = last_year(g, d)
            nights.append(dict(Hotel=h, StayDate=d, RoomsOwned=cnt, RoomsOutOfOrder=ooo, RoomsSold=sold, RoomRevenue=round(sold * adr, 2), GuestsTurnedAway=away))
def held(h, stay, snap):
    s, tau = FIN[h, stay]; L = (stay - snap).days + .4; return round(s * math.exp(-L / tau))
for snap in days(D(2025, 11, 15), D(2026, 1, 31)) + days(D(2026, 12, 1), ASOF):
    for stay in days(snap, min(snap + TD(45), END)):
        for h in HOTELS: books.append(dict(SnapshotDate=snap, Hotel=h, StayDate=stay, RoomsBooked=held(h, stay, snap)))
cal = []
for d in days(START, END):
    e = event(d)
    for g in "AB":
        s = school(g, d); ly, why = last_year(g, d)
        cal.append(dict(Date=d, SchoolGroup=g, Festival=e[0] if e else "", Ramadan="Yes" if ramadan(d) else "No", SchoolBreak=s[0] if s else "", LastYearNight=ly if ly and ly >= START else "", LastYearRule="No last year" if d.year == 2025 else why if ly and ly >= START else "No fair match"))
def W(name, rows, cols):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(cols)
        for r in rows: w.writerow([x.strftime("%Y-%m-%d %H:%M") if isinstance(x, DT) else x for x in (r[c] for c in cols)])
    print(f"{name}: {len(rows)} rows")
W("hotels.csv", [dict(Hotel=h, HotelName=v[0], State=v[1], Rooms=v[2], SchoolGroup=v[5]) for h, v in HOTELS.items()], ["Hotel", "HotelName", "State", "Rooms", "SchoolGroup"])
W("rooms.csv", rooms, ["Room", "Hotel", "Floor", "RoomType", "RenovatedYear"])
W("faults.csv", faults, ["FaultID", "Room", "Hotel", "FaultGroup", "FaultItem", "Priority", "Status", "ReportedAt", "AcceptedAt", "FixedAt", "ReleasedAt", "SentBack", "WaitingParts", "ReportedBy", "Technician", "ReleasedBy"])
W("blocks.csv", blocks, ["BlockID", "Room", "Hotel", "BlockType", "Reason", "FaultID", "FromDate", "ReturnDate", "ReturnedAt", "SetBy"])
W("room_nights.csv", nights, ["Hotel", "StayDate", "RoomsOwned", "RoomsOutOfOrder", "RoomsSold", "RoomRevenue", "GuestsTurnedAway"])
W("on_the_books.csv", books, ["SnapshotDate", "Hotel", "StayDate", "RoomsBooked"])
W("calendar.csv", cal, ["Date", "SchoolGroup", "Festival", "Ramadan", "SchoolBreak", "LastYearNight", "LastYearRule"])
