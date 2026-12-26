#!/usr/bin/env python3
"""Room Ready, phone app: .pa.yaml from the kit. Edit this file, never the YAML. Words: words_ms.csv + words_app.csv.
Data: SharePoint lists RR_Hotels, RR_Rooms, RR_Faults, RR_Blocks, RR_Staff, RR_Settings (sharepoint/schema.json). Flow: RR Save photo.
Rooms of one hotel (210 at most) are read once; open faults and open blocks are short lists read for all hotels; everything else is a filtered query.
Usage: python3 gen_app.py <out dir> [--no-flow]"""
import csv, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(H, "..", "kit"))
from pa_yaml import app, button, container, ctl, date_picker, dropdown, gallery, screen, text, text_input, timer, write_app  # noqa: E402
OUT = sys.argv[1]; FLOW = "--no-flow" not in sys.argv
q = lambda s: '"' + s.replace('"', '""') + '"'
W = {}
for f in (os.path.join(H, "words_ms.csv"), os.path.join(H, "words_app.csv")):
    for r in csv.DictReader(open(f, encoding="utf-8-sig")):
        k = r["Key"] if f.endswith("app.csv") or r["Group"] == "Buttons and titles" else r["English"]
        assert k not in W, k
        W[k] = (r["English"], r["Malay"])
W["Furniture"] = ("Furniture", "Perabot"); W.pop("Furniture (short name on the tile)")
W["OOS"], W["OOO"] = ("OOS", "OOS"), ("OOO", "OOO")
USED = set()
def w(k):
    """A fixed word: picked in the app by the language switch."""
    e, m = W[k]; USED.add(k); return f"If(gblMs, {q(m)}, {q(e)})"
def wv(x): return f"rrWord({x})"            # a value from the lists, in the chosen language
# fault items: kind, item, usual priority (the most likely one in the sample data, gen_data.py)
ITEMS = [("Air conditioning", "Not cold", "Tonight"), ("Air conditioning", "Water dripping", "Urgent"), ("Air conditioning", "Noisy", "Minor"), ("Plumbing", "Toilet not flushing", "Urgent"), ("Plumbing", "Water leak", "Urgent"),
         ("Plumbing", "Slow drain", "Tonight"), ("Plumbing", "No hot water", "Tonight"), ("Electrical", "Light not working", "Minor"), ("Electrical", "Socket not working", "Minor"), ("Door and lock", "Key card not read", "Urgent"),
         ("Door and lock", "Door does not close", "Urgent"), ("TV and Wi-Fi", "No TV picture", "Tonight"), ("TV and Wi-Fi", "Weak Wi-Fi", "Minor"), ("Furniture and fittings", "Broken fitting", "Minor"), ("Furniture and fittings", "Curtain rail loose", "Minor")]
KINDS = ["Air conditioning", "Plumbing", "Electrical", "Door and lock", "TV and Wi-Fi", "Furniture and fittings"]
REASONS = KINDS + ["Air conditioning renewal", "Bathroom renewal", "Carpet and paint"]
vals = KINDS + REASONS[6:] + [i[1] for i in ITEMS] + ["Urgent", "Tonight", "Minor"]
theme = open(os.path.join(H, "theme", "PowerBI_Theme_Korea_Obangsaek.AppFormulas.fx"), encoding="utf-8").read()
rules = "\n// ---- Room Ready rules ----\nrrWords = Table(\n    " + ",\n    ".join(f"{{ E: {q(W[v][0])}, M: {q(W[v][1])} }}" for v in dict.fromkeys(vals)) + f""",
    {{ E: "Planned", M: {q(W['planned'][1])} }},
    {{ E: "Reported", M: {q(W['reported'][1])} }},
    {{ E: "Accepted", M: {q(W['accepted'][1])} }},
    {{ E: "Fixed", M: {q(W['fixed'][1])} }},
    {{ E: "Waiting for parts", M: {q(W['parts'][1])} }}
);
rrItems = Table(
    """ + ",\n    ".join(f"{{ Kind: {q(a)}, Item: {q(b)}, Priority: {q(c)} }}" for a, b, c in ITEMS) + f"""
);
rrKinds = [{', '.join(map(q, KINDS))}];
rrReasons = [{', '.join(map(q, REASONS))}];
rrWord(x: Text): Text = If(gblMs, Coalesce(LookUp(rrWords, E = x).M, x), x);
rrDay(d: DateTime): Text = Text(d, If(gblMs, "[$-ms-MY]d mmm", "[$-en-GB]d mmm"));
rrTime(d: DateTime): Text = Text(d, "[$-en-GB]hh:mm");
rrSet(k: Text): Number = LookUp(colSettings, Title = k).SettingValue;
rrHotel(h: Text): Text = Substitute(LookUp(colHotels, Title = h).HotelName, "Tujuh Serai ", "");
rrRank(p: Text): Number = Switch(p, "Urgent", 1, "Tonight", 2, "Minor", 3, 4);
rrDueAt(p: Text, rep: DateTime): DateTime = Switch(p, "Urgent", DateAdd(rep, rrSet("UrgentFixMinutes"), TimeUnit.Minutes), "Tonight", DateAdd(DateValue(Text(rep, "yyyy-mm-dd")), If(Hour(rep) >= rrSet("TonightCutoffHour"), 48, 24) * 60 - 1, TimeUnit.Minutes), DateAdd(rep, rrSet("MinorFixHours"), TimeUnit.Hours));
rrLate(p: Text, s: Text, rep: DateTime): Boolean = p <> "Planned" && s <> "Fixed" && (rrDueAt(p, rep) < Now() || (p = "Urgent" && s = "Reported" && DateDiff(rep, Now(), TimeUnit.Minutes) > rrSet("UrgentAcceptMinutes")));
rrDue(p: Text, s: Text, rep: DateTime): Text = If(
    s = "Waiting for parts", {w('parts')},
    s = "Fixed", {w('inspect')},
    p = "Planned", {w('reported')} & " " & rrDay(rep),
    p = "Urgent" && s = "Reported" && DateDiff(rep, Now(), TimeUnit.Minutes) <= rrSet("UrgentAcceptMinutes"), {w('accept_in')} & " " & (rrSet("UrgentAcceptMinutes") - DateDiff(rep, Now(), TimeUnit.Minutes)) & " min",
    p = "Urgent" && s = "Reported", {w('accept_late')},
    rrDueAt(p, rep) < Now(), {w('late_due')} & " " & If(DateDiff(rrDueAt(p, rep), Now()) = 0, rrTime(rrDueAt(p, rep)), rrDay(rrDueAt(p, rep))),
    p = "Urgent", {w('fix_by')} & " " & rrTime(rrDueAt(p, rep)),
    p = "Tonight" && DateDiff(Now(), rrDueAt(p, rep)) = 0, {w('fix_today')},
    {w('fix_by')} & " " & rrDay(rrDueAt(p, rep)));
rrState(r: Text): Text = With({{ b: LookUp(colBlocks, Room = r), f: LookUp(colOpen, Room = r) }}, If(!IsBlank(b.Room), If(b.BlockType = "Out of order", "OOO", "OOS"), IsBlank(f.Room), "Ready", f.FaultStatus = "Fixed", "Inspect", "Fault"));
rrStateWord(s: Text): Text = Switch(s, "OOO", "✕ OOO", "OOS", "– OOS", "Ready", "✓ " & {w('ready')}, "Inspect", "◉ " & {w('inspect')}, "! " & {w('fault_open')});
rrStateFill(s: Text): Color = Switch(s, "OOO", nfColor.DangerFill, "OOS", nfColor.NeutralFill, "Ready", nfColor.SuccessFill, "Inspect", nfColor.InfoFill, nfColor.WarnFill);
rrStateText(s: Text): Color = Switch(s, "OOO", nfColor.DangerText, "OOS", nfColor.NeutralText, "Ready", nfColor.SuccessText, "Inspect", nfColor.InfoText, nfColor.WarnText);
rrRoomLine(r: Text): Text = With({{ b: LookUp(colBlocks, Room = r), f: LookUp(colOpen, Room = r) }}, If(!IsBlank(b.Room), rrWord(b.Reason) & ", " & {w('back_on')} & " " & rrDay(b.ReturnDate), IsBlank(f.Room), {w('no_open')}, rrWord(f.FaultItem)));
rrIsManager = gblAs.StaffRole = "Duty Manager" || gblAs.StaffRole = "Chief Engineer";
"""
S = "AlignInContainer.Stretch"; T44 = "nfSize.Touch"
RAD = lambda r="nfRadius.MdLg": dict(RadiusTopLeft=r, RadiusTopRight=r, RadiusBottomLeft=r, RadiusBottomRight=r)
def tx(n, v, h=20, size="nfType.Body", **kw):
    return text(n, v, size=size, AccessibleLabel=v, Height=h, LayoutMinHeight=h, PaddingTop=0, PaddingBottom=0, PaddingLeft=0, PaddingRight=0, FillPortions=kw.pop("FillPortions", 0), Wrap=kw.pop("Wrap", "false"), VerticalAlign="VerticalAlign.Middle", **kw)
def mu(n, v, h=20, **kw): return tx(n, v, h, "nfType.Small", color="nfColor.TextBody", **kw)
def cap(n, v, **kw): return tx(n, v, 20, "nfType.Small", weight="Semibold", color="nfColor.TextBody", **kw)
def pill(n, v, fill, color, wd=128, **kw): return tx(n, v, 26, "nfType.Caption", weight="Semibold", color=color, Fill=fill, Align="Align.Center", Width=wd, LayoutMinWidth=wd, **RAD("nfRadius.Sm"), **kw)
def bt(n, v, on, ap="Primary", h=48, **kw): return button(n, v, on, appearance=ap, Height=h, LayoutMinHeight=h, FillPortions=kw.pop("FillPortions", 0), Size="nfType.Subhead", **kw)
def row(n, ch, h, **kw): return container(n, "Horizontal", ch, gap=kw.pop("gap", "nfSpace.Sm"), FillPortions=0, Height=h, LayoutMinHeight=h, AlignInContainer=S, LayoutAlignItems="LayoutAlignItems.Center", **kw)
def card(n, ch, h, **kw): return container(n, "Vertical", ch, gap=kw.pop("gap", "nfSpace.Xs"), pad="nfSpace.Md", fill=kw.pop("fill", "nfColor.Surface"), BorderColor="nfColor.Border", BorderThickness=1, FillPortions=0, Height=h, LayoutMinHeight=h, AlignInContainer=S, **RAD(), **kw)
# ---- data
STAT = lambda *s: "(" + " || ".join(f'FaultStatus = "{x}"' for x in s) + ")"
OPENF = f"Filter(RR_Faults, {STAT('Reported', 'Accepted', 'Waiting for parts', 'Fixed')})"
FCOLS = "ID, Title, Room, Hotel, FaultGroup, FaultItem, Priority, FaultStatus, ReportedAt, AcceptedAt, FixedAt, SentBack, ReportedBy, Technician, SendBackNote"
BCOLS = "ID, Title, Room, Hotel, BlockType, Reason, FaultID, FromDate, ReturnDate, SetBy, LateReason, Review"
LISTS = f"""Concurrent(
    ClearCollect(colOpen, ShowColumns({OPENF}, {FCOLS})),
    ClearCollect(colBlocks, ShowColumns(Filter(RR_Blocks, IsOpen = "Yes"), {BCOLS}))
)"""
FRESH = f"Concurrent(Refresh(RR_Faults), Refresh(RR_Blocks));\n{LISTS}"
LOAD = lambda extra="": f"Set(gblLoad, \"wait\");\nIfError(\n{FRESH};{extra}\nSet(gblLoad, \"ok\"),\nSet(gblLoad, \"error\"))"
ROOMS = "ClearCollect(colRooms, ShowColumns(Filter(RR_Rooms, Hotel = gblHotel), Title, Hotel, Floor, RoomType)); Set(gblFloor, Min(colRooms, Floor))"
TOAST = lambda m, k="ok": f"Set(gblToastKind, \"{k}\"); Set(gblToastText, {m}); Set(gblToast, false); Set(gblToast, true)"
def save(act, ok, after="", fresh=None): return f"IfError(\n{act},\n{TOAST(w('save_fail'), 'bad')},\n{TOAST(ok)};\n{fresh or FRESH}{after}\n)"
# ---- page frame
NAV = [("Rooms", "nav_rooms", "true"), ("Jobs", "nav_jobs", 'gblAs.StaffRole = "Technician" || rrIsManager'), ("Inspect", "nav_inspect", 'gblAs.StaffRole = "Supervisor" || rrIsManager'), ("Blocked", "nav_blocked", 'gblAs.StaffRole = "Supervisor" || rrIsManager')]
def page(p, title, sub, body, on, back=None, onvisible=None, extra=(), wide=False, scroll=True, right=()):
    head = [button(f"btn{p}Back", '"‹"', back, appearance="Transparent", accessible=w("back"), Width=44, Height=44, Color="nfColor.TextOnPrimary", Size=24)] if back else []
    head += [container(f"cnt{p}Ttl", "Vertical", [tx(f"txt{p}Ttl", title, 26, "nfType.CardTitle", weight="Semibold", color="nfColor.TextOnPrimary"), tx(f"txt{p}Sub", sub, 18, "nfType.Small", color="nfColor.TextOnPrimary")], gap=0, FillPortions=1, Height=44, LayoutMinHeight=44, LayoutMinWidth=0, LayoutJustifyContent="LayoutJustifyContent.Center"), *right,
             button(f"btn{p}Lang", 'If(gblMs, "EN", "BM")', "Set(gblMs, !gblMs)", appearance="Transparent", accessible='If(gblMs, "Change to English", "Tukar ke Bahasa Melayu")', Width=52, Height=44, Color="nfColor.TextOnPrimary", BorderColor="nfColor.TextOnPrimary", BorderThickness=1)]
    wid = "Min(Parent.Width, If(nfIsDesktop, 1160, 720))" if wide else "Min(Parent.Width, 720)"
    kids = [row(f"cnt{p}Head", head, 64, Fill="nfColor.Primary", PaddingLeft="nfSpace.Lg", PaddingRight="nfSpace.Lg"),
            container(f"cnt{p}Mid", "Vertical", [container(f"cnt{p}Body", "Vertical", body, gap="nfSpace.Sm", pad="nfSpace.Md", Width=wid, AlignInContainer="AlignInContainer.Center", FillPortions=1, **({"LayoutOverflowY": "LayoutOverflow.Scroll"} if scroll else {}))], gap=0, FillPortions=1, AlignInContainer=S, LayoutAlignItems="LayoutAlignItems.Center"),
            row(f"cnt{p}Nav", [button(f"btn{p}Nav{n}", w(k), f"Navigate(scr{n}, ScreenTransition.None)", appearance="Transparent", Height=52, FillPortions=1, LayoutMinWidth=0, Visible=v, Color="nfColor.Primary" if n == on else "nfColor.TextBody", FontWeight="FontWeight.Bold" if n == on else "FontWeight.Normal", Size="nfType.Small") for n, k, v in NAV], 56, gap=0, Fill="nfColor.Surface", BorderColor="nfColor.Border", BorderThickness=1)]
    toast = tx(f"txt{p}Toast", "gblToastText", 48, weight="Semibold", color="nfColor.TextOnDark", Fill='If(gblToastKind = "bad", nfColor.DangerText, nfColor.SuccessText)', Align="Align.Center", Visible="gblToast", Width="Min(440, Parent.Width - 24)", X="(Parent.Width - Self.Width) / 2", Y="Parent.Height - 116", Wrap="true", Live="Live.Polite", **RAD())
    toast["Properties"].pop("Live"); [toast["Properties"].pop(k) for k in ("LayoutMinHeight", "FillPortions")]
    return screen(f"scr{p}", [container(f"cnt{p}Root", "Vertical", kids, gap=0, fill="nfColor.Canvas", Width="Parent.Width", Height="Parent.Height"), *extra, toast,
                  timer(f"tmr{p}Toast", 3500, on_end="Set(gblToast, false)", Start="gblToast", AutoStart="gblToast", Repeat="false", Reset="!gblToast")], Fill="nfColor.Canvas", **({"OnVisible": onvisible} if onvisible else {}))
def rowbox(n, ch, h, gap="nfSpace.Xxs", **kw):
    """One card inside a gallery template of height h + 8."""
    return container(n, "Vertical", ch, gap=gap, pad="nfSpace.Md", fill="nfColor.Surface", BorderColor="nfColor.Border", BorderThickness=1, X=0, Y=0, Width="Parent.TemplateWidth", Height=h, **RAD(), **kw)
def empty(p, msg, vis): return tx(f"txt{p}Empty", msg, 60, color="nfColor.TextBody", Align="Align.Center", Visible=vis, AlignInContainer=S, Wrap="true")
def lab(items, label): return f"ForAll({items} As i, {{ Value: i.Value, Label: {label} }})"      # ItemDisplayText cannot read a variable or a function, so the label is a column
def pick(items, label, val): return f"LookUp({lab(items, label)}, Value = {val})"
def chip(n, v, on, sel, wd=None, **kw): return button(n, v, on, Height=40, LayoutMinHeight=40, **({"Width": wd, "LayoutMinWidth": 0} if wd else {"FillPortions": 1, "LayoutMinWidth": 0}), Size="nfType.Small", **kw) | {"_sel": sel}
def chips(n, ch):
    for c in ch: c["Properties"]["Appearance"] = f"=If({c.pop('_sel')}, ButtonAppearance.Primary, ButtonAppearance.Outline)"
    return row(n, ch, 44)
# ---------------------------------------------------------------- 1 Rooms
INIT = f"""If(IsBlank(gblMe.Title),
    Set(gblLoad, "wait");
    IfError(
        Concurrent(
            ClearCollect(colHotels, ShowColumns(RR_Hotels, Title, HotelName, Rooms)),
            ClearCollect(colSettings, ShowColumns(RR_Settings, Title, SettingValue)),
            ClearCollect(colStaff, ShowColumns(RR_Staff, Title, Hotel, StaffRole, Email, Tester)),
            {LISTS.replace(chr(10), chr(10) + '            ')}
        );
        Set(gblMe, LookUp(colStaff, Lower(Email) = Lower(User().Email)));
        Set(gblAs, If(gblMe.Tester = "Yes" && !IsBlank(Param("as")), Coalesce(LookUp(colStaff, Title = Param("as")), gblMe), gblMe));
        If(Param("lang") = "ms", Set(gblMs, true));
        Set(gblHotel, Coalesce(gblAs.Hotel, "KL"));
        {ROOMS};
        Set(gblLoad, If(IsBlank(gblMe.Title), "nostaff", "ok"));
        Set(gblLand, gblAs.StaffRole = "Technician" || gblAs.StaffRole = "Supervisor"),
        Set(gblLoad, "error")
    ),
    {LISTS}
)"""
RV = 'With({ v: Coalesce(locView, "floor"), s: txtRoomsFind.Text }, Filter(colRooms, (IsBlank(s) || StartsWith(Mid(Title, 4), s)) && Switch(v, "floor", !IsBlank(s) || Floor = gblFloor, "faults", Title in colOpen.Room, "blocked", Title in colBlocks.Room, true)))'
GO = "Set(gblRoom, ThisItem.Title); Navigate(scrRoom, ScreenTransition.None)"
r_row = [rowbox("cntRoomsRow", [row("cntRoomsRowIn", [container("cntRoomsRowTx", "Vertical", [tx("txtRoomsNo", "Mid(ThisItem.Title, 4)", 22, "nfType.Subhead", weight="Semibold", OnSelect=GO), mu("txtRoomsLine", "rrRoomLine(ThisItem.Title)", OnSelect=GO)], gap=0, FillPortions=1, Height=44, LayoutMinHeight=44, LayoutMinWidth=0),
         pill("txtRoomsState", "rrStateWord(rrState(ThisItem.Title))", "rrStateFill(rrState(ThisItem.Title))", "rrStateText(rrState(ThisItem.Title))", wd=108, OnSelect=GO)], 44)], 68)]
rooms = page("Rooms", w("nav_rooms"), 'If(IsBlank(gblHotel), "", rrHotel(gblHotel) & ", ") & rrDay(Now()) & ", " & rrTime(Now())', [
    chips("cntRoomsChips", [
        chip("btnRoomsFloor", f'{w("floor")} & " " & gblFloor', "UpdateContext({ locView: \"floor\", locPick: true })", 'Coalesce(locView, "floor") = "floor"'),
        chip("btnRoomsFaults", w("faults"), 'UpdateContext({ locView: "faults", locPick: false })', 'locView = "faults"'),
        chip("btnRoomsBlocked", w("nav_blocked"), 'UpdateContext({ locView: "blocked", locPick: false })', 'locView = "blocked"'),
        chip("btnRoomsAll", w("all"), 'UpdateContext({ locView: "all", locPick: false })', 'locView = "all"')]),
    gallery("galRoomsFloors", "Sort(Distinct(colRooms, Floor), Value, SortOrder.Ascending)", [button("btnRoomsPick", "Text(ThisItem.Value)", 'Set(gblFloor, ThisItem.Value); UpdateContext({ locPick: false })', appearance="Outline", accessible=f'{w("floor")} & " " & ThisItem.Value', X=0, Y=0, Width=50, Height=44)], w("floor"), variant="Horizontal", template_size=56, Visible="locPick", FillPortions=0, Height=48, AlignInContainer=S),
    text_input("txtRoomsFind", w("find_room"), w("find_room"), kind="Search", Height=T44, FillPortions=0, AlignInContainer=S, Size="nfType.Input"),
    gallery("galRooms", RV, r_row, w("nav_rooms"), template_size=76, FillPortions=1, AlignInContainer=S, Visible=f'gblLoad = "ok" && !IsEmpty({RV})', OnSelect=GO),
    empty("Rooms", w("no_faults_here"), f'gblLoad = "ok" && IsEmpty({RV})'),
    container("cntRoomsMsg", "Vertical", [tx("txtRoomsMsg", f'Switch(gblLoad, "error", {w("load_fail")}, "nostaff", {w("no_staff")}, {w("loading")})', 48, "nfType.CardTitle", weight="Semibold", Align="Align.Center", Wrap="true"),
              mu("txtRoomsMsg2", f'Switch(gblLoad, "error", {w("load_fail2")}, "nostaff", "", {w("loading2")})', 24, Align="Align.Center"), bt("btnRoomsRetry", w("try_again"), f"Set(gblMe, Blank()); {INIT}", Visible='gblLoad = "error"')], Visible='gblLoad <> "ok"', FillPortions=1, AlignInContainer=S, LayoutJustifyContent="LayoutJustifyContent.Center"),
    mu("txtRoomsSynth", w("synthetic"), 18, Align="Align.Center"),
], "Rooms", onvisible=INIT, scroll=False,
    right=[button("btnRoomsYou", w("you"), "UpdateContext({ locYou: true })", appearance="Transparent", Width=60, Height=44, Color="nfColor.TextOnPrimary", Visible='gblMe.Tester = "Yes" || IsBlank(gblMe.Hotel)')],
    extra=[timer("tmrRoomsLand", 50, on_end='Set(gblLand, false); If(gblAs.StaffRole = "Technician", Navigate(scrJobs, ScreenTransition.None), Navigate(scrInspect, ScreenTransition.None))', Start="gblLand", AutoStart="gblLand", Repeat="false", Reset="!gblLand"), container("cntRoomsYou", "Vertical", [tx("txtYouName", 'gblAs.Title & If(gblAs.Title = gblAs.StaffRole, "", ", " & gblAs.StaffRole)', 26, "nfType.Subhead", weight="Semibold"),
        cap("txtYouHotelCap", w("hotel")), dropdown("drpYouHotel", "colHotels", "ThisItem.HotelName", w("hotel"), default="LookUp(colHotels, Title = gblHotel)", Height=T44, OnChange=f"Set(gblHotel, Self.Selected.Title); {ROOMS}"),
        cap("txtYouAsCap", w("act_as"), Visible='gblMe.Tester = "Yes"'), dropdown("drpYouAs", "colStaff", "ThisItem.Title", w("act_as"), default="gblAs", Height=T44, Visible='gblMe.Tester = "Yes"', OnChange=f"Set(gblAs, Self.Selected); Set(gblHotel, Coalesce(gblAs.Hotel, gblHotel)); {ROOMS}"),
        bt("btnYouClose", w("close"), "UpdateContext({ locYou: false })")], gap="nfSpace.Sm", pad="nfSpace.Lg", fill="nfColor.Surface", Visible="locYou", BorderColor="nfColor.BorderStrong", BorderThickness=1, Width="Min(360, Parent.Width - 24)", Height=300, X="(Parent.Width - Self.Width) / 2", Y=76, **RAD())])
# ---------------------------------------------------------------- 2 Room
OF = "LookUp(colOpen, Room = gblRoom)"; OB = "LookUp(colBlocks, Room = gblRoom)"
EARL = 'FirstN(Sort(Filter(RR_Faults, Room = gblRoom && FaultStatus = "Released"), ReportedAt, SortOrder.Descending), 3)'
room = page("Room", f'{w("room")} & " " & Mid(gblRoom, 4)', f'rrHotel(Left(gblRoom, 2)) & ", " & {w("floor")} & " " & LookUp(colRooms, Title = gblRoom).Floor', [
    card("cntRoomBlk", [row("cntRoomBlkTop", [tx("txtRoomBlkT", w("nav_blocked"), 26, weight="Semibold", FillPortions=1), pill("txtRoomBlkP", "rrStateWord(rrState(gblRoom))", "rrStateFill(rrState(gblRoom))", "rrStateText(rrState(gblRoom))")], 28),
        tx("txtRoomBlkR", f"rrWord({OB}.Reason)"), mu("txtRoomBlkD", f'{w("return")} & ": " & rrDay({OB}.ReturnDate)')], 104, Visible=f"!IsBlank({OB}.Room)"),
    card("cntRoomOpen", [row("cntRoomOpenTop", [tx("txtRoomOpenT", w("open_fault"), 26, weight="Semibold", FillPortions=1), pill("txtRoomOpenP", f'If({OF}.FaultStatus = "Fixed", "◉ " & {w("fixed_insp")}, "! " & rrWord({OF}.FaultStatus))', f'If({OF}.FaultStatus = "Fixed", nfColor.InfoFill, nfColor.WarnFill)', f'If({OF}.FaultStatus = "Fixed", nfColor.InfoText, nfColor.WarnText)', wd=190)], 28),
        tx("txtRoomOpenI", f"rrWord({OF}.FaultItem)"), mu("txtRoomOpenD", f'{w("reported")} & " " & rrDay({OF}.ReportedAt) & " " & {w("at")} & " " & rrTime({OF}.ReportedAt) & "." & If(IsBlank({OF}.FixedAt), "", " " & {w("fixed")} & " " & rrTime({OF}.FixedAt) & ".")')], 104, Visible=f"!IsBlank({OF}.Room)"),
    cap("txtRoomEarlCap", w("earlier")),
    gallery("galRoomEarl", "colEarlier", [rowbox("cntRoomEarlRow", [row("cntRoomEarlIn", [tx("txtRoomEarlI", "rrWord(ThisItem.FaultItem)", FillPortions=1), mu("txtRoomEarlD", 'rrDay(ThisItem.ReportedAt) & " " & Year(ThisItem.ReportedAt)', Width=96, Align="Align.Right")], 22)], 46)], w("earlier"), template_size=54, FillPortions=0, Height="Max(1, CountRows(colEarlier)) * 54", AlignInContainer=S, Visible="!IsEmpty(colEarlier)"),
    mu("txtRoomNone", w("none"), Visible="IsEmpty(colEarlier)"),
    bt("btnRoomReport", w("report"), "Navigate(scrReport, ScreenTransition.None)"),
    mu("txtRoomAlready", w("already"), 36, Align="Align.Center", Wrap="true", Visible=f"!IsBlank({OF}.Room)"),
    bt("btnRoomBlock", w("block"), 'Set(gblNewRoom, gblRoom); Set(gblMode, "new"); Navigate(scrBlocked, ScreenTransition.None)', "Outline", Visible=f"rrIsManager && IsBlank({OB}.Room)"),
], "Rooms", back="Navigate(scrRooms, ScreenTransition.None)", onvisible=f"ClearCollect(colEarlier, ShowColumns({EARL}, Title, FaultItem, ReportedAt));\n{LISTS}")
# ---------------------------------------------------------------- 3 Report a fault
PRIO = "LookUp(rrItems, Item = locItem).Priority"
flow = f"""If(CountRows(attReport.Attachments) > 0,
        IfError(
            'RRSavephoto'.Run({{ name: First(attReport.Attachments).DisplayName, contentBytes: First(attReport.Attachments).Value }}, gblNew.ID); true,
            {TOAST(w('sent_nophoto'), 'bad')}; false))""" if FLOW else "false"
SEND = f"""UpdateContext({{ locBusy: true }});
IfError(
    Set(gblNew, Patch(RR_Faults, Defaults(RR_Faults), {{ Title: "F-new", Room: gblRoom, Hotel: Left(gblRoom, 2), FaultGroup: locKind, FaultItem: locItem, Priority: {PRIO}, FaultStatus: "Reported", ReportedAt: Now(), SentBack: 0, WaitingParts: "No", ReportedBy: gblAs.Title }}));
    Patch(RR_Faults, gblNew, {{ Title: "F-" & Text(gblNew.ID, "00000") }}),
    {TOAST(w('save_fail'), 'bad')},
    {TOAST(w('sent'))};
    {flow};
    {FRESH};
    Navigate(scrRoom, ScreenTransition.None)
);
UpdateContext({{ locBusy: false }})"""
def tile(n, val, on, sel): return [button(n, f'If(ThisItem.Value = "Furniture and fittings", {w("Furniture")}, rrWord(ThisItem.Value))' if n.endswith("Kind") else "rrWord(ThisItem.Item)", on, accessible=f"rrWord({val})", X=0, Y=0, Width="Parent.TemplateWidth - 8", Height=52, Size="nfType.Body", Appearance=f"If({sel}, ButtonAppearance.Primary, ButtonAppearance.Outline)")]
tk = tile("btnReportKind", "ThisItem.Value", "UpdateContext({ locKind: ThisItem.Value, locItem: Blank() })", "ThisItem.Value = locKind"); ti = tile("btnReportItem", "ThisItem.Item", "UpdateContext({ locItem: ThisItem.Item })", "ThisItem.Item = locItem")
report = page("Report", w("report"), f'{w("room")} & " " & Mid(gblRoom, 4)', [
    cap("txtReportKindCap", w("what_kind")),
    gallery("galReportKind", "rrKinds", tk, w("what_kind"), template_size=60, WrapCount=2, FillPortions=0, Height=180, AlignInContainer=S),
    cap("txtReportItemCap", w("what_wrong"), Visible="!IsBlank(locKind)"),
    gallery("galReportItem", "Filter(rrItems, Kind = locKind)", ti, w("what_wrong"), template_size=60, WrapCount=2, FillPortions=0, Height="RoundUp(CountRows(Filter(rrItems, Kind = locKind)) / 2, 0) * 60", AlignInContainer=S, Visible="!IsBlank(locKind)"),
    cap("txtReportPhotoCap", f'{w("photo")} & ". " & {w("photo_opt")}'),
    ctl("attReport", "ModernAttachments", dict(Items="Blank()", MaxAttachments=1, MaxAttachmentSize=10, AcceptedFileTypes='[".jpg", ".jpeg", ".png", ".heic"]', LayoutMinWidth=0, DropShadow="DropShadow.None", DropZoneText=w("photo"), NoAttachmentsText=w("photo_opt"), AccessibleLabel=w("photo"), Height=148, LayoutMinHeight=148, DropZoneVisibility="DropZoneVisibility.Hidden", FillPortions=0, AlignInContainer=S)),
    card("cntReportPrio", [tx("txtReportPrio", f'{w("priority")} & ": " & rrWord({PRIO})', weight="Semibold"), mu("txtReportPrioN", w("prio_note"))], 70, Visible="!IsBlank(locItem)"),
    bt("btnReportSend", w("send"), SEND, DisplayMode="If(IsBlank(locItem) || locBusy, DisplayMode.Disabled, DisplayMode.Edit)"),
], "Rooms", back="Navigate(scrRoom, ScreenTransition.None)", onvisible="UpdateContext({ locKind: Blank(), locItem: Blank(), locBusy: false }); Reset(attReport)")
# ---------------------------------------------------------------- 4 My jobs
MINE = '(rrIsManager || FaultStatus = "Reported" || Technician = gblAs.Title)'
JB = f'Switch(Coalesce(locTab, "todo"), "todo", Filter(colOpen, Hotel = gblHotel && FaultStatus in ["Reported", "Accepted"] && {MINE}), "parts", Filter(colOpen, Hotel = gblHotel && FaultStatus = "Waiting for parts" && {MINE}), colDone)'
JS = f"SortByColumns(AddColumns({JB}, Rank, rrRank(Priority)), \"Rank\", SortOrder.Ascending, \"ReportedAt\", SortOrder.Ascending)"
GJ = "Set(gblJob, ThisItem.ID); Navigate(scrJob, ScreenTransition.None)"
LATE = "rrLate(ThisItem.Priority, ThisItem.FaultStatus, ThisItem.ReportedAt)"
def pfill(x, l): return (f'If({x} = "Urgent" || {l}, nfColor.DangerFill, {x} = "Tonight", nfColor.WarnFill, nfColor.NeutralFill)', f'If({x} = "Urgent" || {l}, nfColor.DangerText, {x} = "Tonight", nfColor.WarnText, nfColor.NeutralText)')
DUE = "rrDue(ThisItem.Priority, ThisItem.FaultStatus, ThisItem.ReportedAt)"
j_row = [rowbox("cntJobsRow", [row("cntJobsTop", [tx("txtJobsRoom", "Mid(ThisItem.Room, 4)", 26, "nfType.Subhead", weight="Semibold", FillPortions=1, OnSelect=GJ), pill("txtJobsPrio", "rrWord(ThisItem.Priority)", *pfill("ThisItem.Priority", "false"), wd=88, OnSelect=GJ)], 28),
        tx("txtJobsItem", "rrWord(ThisItem.FaultItem)", OnSelect=GJ), mu("txtJobsDue", f'If(ThisItem.FaultStatus = "Released", {w("released_ok")}, {DUE})', OnSelect=GJ, FontWeight=f"If({LATE}, FontWeight.Semibold, FontWeight.Normal)")], 100)]
jobs = page("Jobs", w("nav_jobs"), 'If(rrIsManager, rrHotel(gblHotel), gblAs.Title)', [
    chips("cntJobsChips", [chip("btnJobsTodo", f'{w("todo")} & " " & CountRows(Filter(colOpen, Hotel = gblHotel && FaultStatus in ["Reported", "Accepted"] && {MINE}))', 'UpdateContext({ locTab: "todo" })', 'Coalesce(locTab, "todo") = "todo"'),
        chip("btnJobsParts", f'{w("parts")} & " " & CountRows(Filter(colOpen, Hotel = gblHotel && FaultStatus = "Waiting for parts" && {MINE}))', 'UpdateContext({ locTab: "parts" })', 'locTab = "parts"'), chip("btnJobsDone", w("done_today"), 'UpdateContext({ locTab: "done" })', 'locTab = "done"')]),
    gallery("galJobs", JS, j_row, w("nav_jobs"), template_size=108, FillPortions=1, AlignInContainer=S, Visible=f"!IsEmpty({JB})", OnSelect=GJ), empty("Jobs", w("no_jobs"), f"IsEmpty({JB})"),
], "Jobs", scroll=False, onvisible=f"{LISTS};\nClearCollect(colDone, ShowColumns(Filter(RR_Faults, Hotel = gblHotel && FixedAt >= Today()), {FCOLS}));\nIf(!rrIsManager, RemoveIf(colDone, Technician <> gblAs.Title))")
# ---------------------------------------------------------------- 5 Job
PR = '["Urgent", "Tonight", "Minor", "Planned"]'
AGAIN = f"First(Sort(Filter(RR_Faults, Room = recJob.Room && FaultGroup = recJob.FaultGroup && FaultStatus = \"Released\" && ReleasedAt >= DateAdd(recJob.ReportedAt, -rrSet(\"RepeatDays\"), TimeUnit.Days)), ReleasedAt, SortOrder.Descending))"
JLOAD = f"Set(recJob, LookUp(RR_Faults, ID = gblJob)); Set(recAgain, {AGAIN})"
def jsave(fields, ok): return save(f"Set(recJob, Patch(RR_Faults, LookUp(RR_Faults, ID = gblJob), {{ {fields} }}))", ok)
jp = [f'If(recJob.FaultStatus = "Fixed", {a}, {b})' for a, b in zip(("nfColor.InfoFill", "nfColor.InfoText"), pfill("recJob.Priority", "rrLate(recJob.Priority, recJob.FaultStatus, recJob.ReportedAt)"))]
job = page("Job", "rrWord(recJob.FaultItem)", f'{w("room")} & " " & Mid(recJob.Room, 4) & ", " & rrHotel(recJob.Hotel)', [
    card("cntJobTop", [row("cntJobTopIn", [dropdown("drpJobPrio", lab(PR, "rrWord(i.Value)"), "ThisItem.Label", w("priority"), default=pick(PR, "rrWord(i.Value)", "recJob.Priority"), Width=132, Height=T44, OnChange="If(Self.Selected.Value <> recJob.Priority, " + jsave("Priority: drpJobPrio.Selected.Value", w("saved")) + ")"), container("cntJobGap", "Horizontal", [], FillPortions=1, Height=10, LayoutMinHeight=10, LayoutMinWidth=0), pill("txtJobDue", "rrDue(recJob.Priority, recJob.FaultStatus, recJob.ReportedAt)", *jp, wd=190)], 48),
        mu("txtJobRep", f'{w("reported")} & " " & rrDay(recJob.ReportedAt) & " " & rrTime(recJob.ReportedAt) & " " & {w("by")} & " " & recJob.ReportedBy'), mu("txtJobNote", "recJob.SendBackNote", 20, Visible="!IsBlank(recJob.SendBackNote)")], "If(IsBlank(recJob.SendBackNote), 100, 124)"),
    card("cntJobPhoto", [cap("txtJobPhotoCap", w("photo_w")), ctl("imgJob", "Image", dict(Image="First(recJob.Attachments).Value", AccessibleLabel=w("photo_w"), Height=180, LayoutMinHeight=180, FillPortions=0, AlignInContainer=S, ImagePosition="ImagePosition.Fit"))], 230, Visible="CountRows(recJob.Attachments) > 0"),
    card("cntJobAgain", [tx("txtJobAgain", w("same_fault"), 40, weight="Semibold", Wrap="true"), mu("txtJobAgainBy", f'{w("fixed_by")} & " " & recAgain.Technician & ", " & rrDay(recAgain.ReleasedAt) & ". " & {w("look_cause")}', 40, Wrap="true")], 114, Visible="!IsBlank(recAgain.ID)"),
    bt("btnJobAccept", w("accept"), jsave('FaultStatus: "Accepted", AcceptedAt: Now(), Technician: gblAs.Title', w("saved")), Visible='recJob.FaultStatus = "Reported"'),
    bt("btnJobFixed", w("markfixed"), jsave('FaultStatus: "Fixed", FixedAt: Now()', w("saved")), Visible='recJob.FaultStatus = "Accepted" || recJob.FaultStatus = "Waiting for parts"'),
    bt("btnJobParts", w("parts"), jsave('FaultStatus: "Waiting for parts", WaitingParts: "Yes"', w("saved")), "Outline", Visible='recJob.FaultStatus = "Accepted"'),
], "Jobs", back="Navigate(scrJobs, ScreenTransition.None)", onvisible=JLOAD)
# ---------------------------------------------------------------- 6 Inspect
QI = 'Filter(colOpen, FaultStatus = "Fixed" && (IsBlank(gblAs.Hotel) || Hotel = gblAs.Hotel))'
DROP = "RemoveIf(colOpen, ID = gblRow)"      # reloading the list from inside its own row stops half way: the row goes, and the rest of the formula with it
P1 = lambda f: f"Patch(RR_Faults, LookUp(RR_Faults, ID = {f}.ID), "
i_row = [rowbox("cntInspRow", [row("cntInspTop", [tx("txtInspRoom", "ThisItem.Room", 26, "nfType.Subhead", weight="Semibold", FillPortions=1), pill("txtInspP", f'"◉ " & {w("inspect")}', "nfColor.InfoFill", "nfColor.InfoText")], 28), tx("txtInspItem", "rrWord(ThisItem.FaultItem)"),
        mu("txtInspBy", f'{w("fixed")} & " " & rrDay(ThisItem.FixedAt) & " " & rrTime(ThisItem.FixedAt) & " " & {w("by")} & " " & ThisItem.Technician'),
        row("cntInspBtns", [bt("btnInspRelease", w("release"), "Set(gblRow, ThisItem.ID);\n" + save(P1("ThisItem") + '{ FaultStatus: "Released", ReleasedAt: Now(), ReleasedBy: gblAs.Title })', w("released_ok"), fresh=DROP), h=44, FillPortions=1, LayoutMinWidth=0), bt("btnInspBack", w("sendback"), "Set(recBack, ThisItem); Reset(txtInspNote)", "Outline", h=44, FillPortions=1, LayoutMinWidth=0)], 48)], 150)]
insp = page("Inspect", w("nav_inspect"), f'If(IsBlank(gblAs.Hotel), {w("all_hotels")}, rrHotel(gblAs.Hotel)) & ", " & CountRows({QI}) & " " & {w("waiting_rooms")}', [
    card("cntInspSend", [tx("txtInspSendT", f'recBack.Room & ". " & {w("what_still")}', weight="Semibold"), text_input("txtInspNote", w("what_still"), w("what_still"), Height=T44, FillPortions=0, Size="nfType.Input"),
        row("cntInspSendB", [bt("btnInspSend", w("sendback"), save(P1("recBack") + '{ FaultStatus: "Accepted", FixedAt: Blank(), SentBack: recBack.SentBack + 1, SendBackNote: txtInspNote.Text })', w("saved"), ";\nSet(recBack, Blank())", fresh="RemoveIf(colOpen, ID = recBack.ID)"), h=44, FillPortions=1, LayoutMinWidth=0, DisplayMode="If(IsBlank(txtInspNote.Text), DisplayMode.Disabled, DisplayMode.Edit)"), bt("btnInspCancel", w("cancel"), "Set(recBack, Blank())", "Outline", h=44, FillPortions=1, LayoutMinWidth=0)], 48)], 150, Visible="!IsBlank(recBack.ID)"),
    gallery("galInsp", f"Sort({QI}, FixedAt, SortOrder.Ascending)", i_row, w("nav_inspect"), template_size=158, FillPortions=1, AlignInContainer=S, Visible=f"!IsEmpty({QI})"), empty("Inspect", w("nothing_inspect"), f"IsEmpty({QI})"),
], "Inspect", scroll=False, onvisible=f"Set(recBack, Blank());\n{LISTS}")
# ---------------------------------------------------------------- 7 Blocked rooms, phone and desk
BQ = '(IsBlank(gblAs.Hotel) || Hotel = gblAs.Hotel)'
BF = f'Filter(colBlocks, {BQ} && Switch(Coalesce(locSet, "all"), "late", ReturnDate < Today(), "today", DateDiff(ReturnDate, Today()) = 0, true))'
BG = f"Sort(GroupBy({BF}, ReturnDate, Hotel, Reason, BlockType, FromDate, Rows), ReturnDate, SortOrder.Ascending)"
GB = 'Set(recGrp, ThisItem); Set(gblMode, "one"); Reset(datBlkNew); Reset(txtBlkWhy); Reset(drpBlkWhich)'
bl = "ThisItem.ReturnDate < Today()"
st = lambda x: f'If({x}.BlockType = "Out of order", "OOO", "OOS")'
b_row = [rowbox("cntBlkRow", [row("cntBlkTop", [tx("txtBlkName", f'rrHotel(ThisItem.Hotel) & " " & If(CountRows(ThisItem.Rows) = 1, Mid(First(ThisItem.Rows).Room, 4), CountRows(ThisItem.Rows) & " " & {w("rooms_n")})', 26, weight="Semibold", FillPortions=1, OnSelect=GB), pill("txtBlkP", f"rrStateWord({st('ThisItem')})", f"rrStateFill({st('ThisItem')})", f"rrStateText({st('ThisItem')})", wd=78, OnSelect=GB)], 28),
        tx("txtBlkWhyL", "rrWord(ThisItem.Reason)", OnSelect=GB), mu("txtBlkBack", f'If({bl}, {w("late")} & ". " & {w("was_due")} & " ", {w("return")} & " ") & rrDay(ThisItem.ReturnDate)', OnSelect=GB, FontWeight=f"If({bl}, FontWeight.Bold, FontWeight.Normal)", Color=f"If({bl}, nfColor.DangerText, nfColor.TextBody)")], 100)]
b_row[0]["Children"][2]["Properties"]["Color"] = f"=If({bl}, nfColor.DangerText, nfColor.TextBody)"
def dcol(n, v, wd=None, **k): return tx(n, v, 24, OnSelect=GB, **({"Width": wd, "LayoutMinWidth": wd} if wd else {"FillPortions": 1, "LayoutMinWidth": 0}), **k)
b_row[0]["Properties"]["Visible"] = "=!nfIsDesktop"
b_row.append(container("cntBlkDesk", "Horizontal", [dcol("txtDkHotel", "rrHotel(ThisItem.Hotel)", 116), dcol("txtDkRooms", f'Concat(FirstN(ThisItem.Rows, 3), Mid(Room, 4), ", ") & If(CountRows(ThisItem.Rows) > 3, " " & {w("and_w")} & " " & (CountRows(ThisItem.Rows) - 3) & " " & {w("more_w")}, "")'), dcol("txtDkWhy", "rrWord(ThisItem.Reason)", 176),
    pill("txtDkP", f"rrStateWord({st('ThisItem')})", f"rrStateFill({st('ThisItem')})", f"rrStateText({st('ThisItem')})", wd=78, OnSelect=GB), dcol("txtDkBack", "rrDay(ThisItem.ReturnDate)", 64), dcol("txtDkLate", f'If({bl}, {w("late")}, "")', 52, weight="Semibold")], gap="nfSpace.Sm", fill="nfColor.Surface", BorderColor="nfColor.Border", BorderThickness=1, PaddingLeft=12, PaddingRight=12, X=0, Y=0, Width="Parent.TemplateWidth", Height=44, LayoutAlignItems="LayoutAlignItems.Center", Visible="nfIsDesktop", **RAD("nfRadius.Sm")))
b_row[1]["Children"][5]["Properties"]["Color"] = "=nfColor.DangerText"
hcol = lambda n, v, wd=None: cap(n, v, **({"Width": wd, "LayoutMinWidth": wd} if wd else {"FillPortions": 1, "LayoutMinWidth": 0}))
b_head = row("cntBlkHead", [hcol("txtHkHotel", w("hotel"), 116), hcol("txtHkRooms", w("nav_rooms")), hcol("txtHkWhy", w("reason"), 176), hcol("txtHkP", w("type"), 78), hcol("txtHkBack", w("return"), 124)], 24, PaddingLeft=12, PaddingRight=12, Visible="nfIsDesktop")
WHICH = 'Filter(recGrp.Rows, drpBlkWhich.Selected.Value = "All" || CountRows(recGrp.Rows) = 1 || Room = drpBlkWhich.Selected.Value)'
each = lambda f: f"Patch(RR_Blocks, ForAll({WHICH} As x, {{ ID: x.ID, {f} }}))"
CLOSE = ';\nSet(gblMode, "list"); Set(recGrp, Blank())'
one = container("cntBlkOne", "Vertical", [
    tx("txtBlkOneT", f'rrHotel(recGrp.Hotel) & ", " & rrWord(recGrp.Reason) & ", " & If(CountRows(recGrp.Rows) = 1, {w("room")} & " " & Mid(First(recGrp.Rows).Room, 4), CountRows(recGrp.Rows) & " " & {w("rooms_n")})', 26, "nfType.Subhead", weight="Semibold"),
    mu("txtBlkOneS", f'If(recGrp.BlockType = "Out of order", "OOO", "OOS") & " " & {w("since")} & " " & rrDay(recGrp.FromDate) & ". " & {w("return")} & ": " & rrDay(recGrp.ReturnDate) & "."'),
    mu("txtBlkOneR", 'Concat(recGrp.Rows, Mid(Room, 4), ", ")', 40, Wrap="true"),
    cap("txtBlkWhichC", w("which_rooms"), Visible="CountRows(recGrp.Rows) > 1"), dropdown("drpBlkWhich", f'Table({{ Value: "All", Label: {w("all")} }}, ForAll(recGrp.Rows As x, {{ Value: x.Room, Label: Mid(x.Room, 4) }}))', "ThisItem.Label", w("which_rooms"), default=f'{{ Value: "All", Label: {w("all")} }}', Height=T44, Visible="CountRows(recGrp.Rows) > 1"),
    cap("txtBlkNewC", w("new_return")), date_picker("datBlkNew", w("new_return"), Format="DatePickerFormat.LongAbbreviated", StartDate="Today()", Placeholder=w("pick_date"), Height=T44), cap("txtBlkWhyC", w("why_late")), text_input("txtBlkWhy", w("why_late"), w("why_late"), Height=T44, Size="nfType.Input"),
    bt("btnBlkSave", w("save_date"), save(each("ReturnDate: datBlkNew.SelectedDate, LateReason: txtBlkWhy.Text"), w("saved"), CLOSE), Visible="rrIsManager", DisplayMode="If(IsBlank(datBlkNew.SelectedDate) || datBlkNew.SelectedDate < Today(), DisplayMode.Disabled, DisplayMode.Edit)"),
    bt("btnBlkBack", w("room_back"), save(each('IsOpen: "No", ReturnedAt: Now()'), w("saved"), CLOSE), "Outline", Visible="rrIsManager"),
    bt("btnBlkClose", w("close"), 'Set(gblMode, "list")', "Subtle", h=44)], gap="nfSpace.Sm", pad="nfSpace.Md", fill="nfColor.Surface", BorderColor="nfColor.Border", BorderThickness=1, FillPortions=1, LayoutOverflowY="LayoutOverflow.Scroll", Visible='gblMode = "one"', AlignInContainer=S, **RAD())
TY = '["Out of service", "Out of order"]'; TL = f'If(i.Value = "Out of order", {w("ooo_long")}, {w("oos_long")})'
NEWOK = "!IsBlank(gblNewRoom) && !IsBlank(drpNewWhy.Selected.Value) && datNewBack.SelectedDate >= Today()"
new = container("cntBlkNew", "Vertical", [
    tx("txtNewT", w("block"), 26, "nfType.Subhead", weight="Semibold"),
    cap("txtNewRoomC", w("room")), ctl("cmbNewRoom", "ModernCombobox", dict(Items="Filter(colRooms, !(Title in colBlocks.Room))", ItemDisplayText="Mid(ThisItem.Title, 4)", AccessibleLabel=w("pick_room"), Appearance="Appearance.Outline", SelectMultiple="false", IsSearchable="true", DefaultSelectedItems="Filter(colRooms, Title = gblNewRoom)", OnChange="Set(gblNewRoom, First(Self.SelectedItems).Title)", Height=T44)),
    cap("txtNewTypeC", w("type")), dropdown("drpNewType", lab(TY, TL), "ThisItem.Label", w("type"), default=pick(TY, TL, '"Out of service"'), Height=T44),
    cap("txtNewWhyC", w("reason")), dropdown("drpNewWhy", lab("rrReasons", "rrWord(i.Value)"), "ThisItem.Label", w("pick_reason"), Height=T44), cap("txtNewBackC", w("return")), date_picker("datNewBack", w("return"), Format="DatePickerFormat.LongAbbreviated", StartDate="Today()", Placeholder=w("pick_date"), Height=T44), mu("txtNewNeed", w("need_all"), 36, Wrap="true", Visible=f"!({NEWOK})"),
    bt("btnNewSave", w("block"), save(f'Set(gblNew2, Patch(RR_Blocks, Defaults(RR_Blocks), {{ Title: "B-new", Room: gblNewRoom, Hotel: Left(gblNewRoom, 2), BlockType: drpNewType.Selected.Value, Reason: drpNewWhy.Selected.Value, FaultID: {"LookUp(colOpen, Room = gblNewRoom).Title"}, FromDate: Today(), ReturnDate: datNewBack.SelectedDate, SetBy: gblAs.Title, IsOpen: "Yes", Review: "No" }}));\nPatch(RR_Blocks, gblNew2, {{ Title: "B-" & Text(gblNew2.ID, "0000") }})', w("block_ok"), CLOSE), DisplayMode=f"If({NEWOK}, DisplayMode.Edit, DisplayMode.Disabled)"),
    bt("btnNewClose", w("cancel"), 'Set(gblMode, "list")', "Subtle", h=44)], gap="nfSpace.Sm", pad="nfSpace.Md", fill="nfColor.Surface", BorderColor="nfColor.Border", BorderThickness=1, FillPortions=1, LayoutOverflowY="LayoutOverflow.Scroll", Visible='gblMode = "new" && rrIsManager', AlignInContainer=S, **RAD())
n_ = lambda c: f'CountRows(Filter(colBlocks, {BQ}{c}))'
blst = container("cntBlkList", "Vertical", [
    chips("cntBlkChips", [chip("btnBlkAll", f'{w("all")} & " " & {n_("")}', 'UpdateContext({ locSet: "all" })', 'Coalesce(locSet, "all") = "all"'), chip("btnBlkLate", f'{w("late")} & " " & {n_(" && ReturnDate < Today()")}', 'UpdateContext({ locSet: "late" })', 'locSet = "late"'), chip("btnBlkToday", f'{w("back_today")} & " " & {n_(" && DateDiff(ReturnDate, Today()) = 0")}', 'UpdateContext({ locSet: "today" })', 'locSet = "today"')]),
    b_head, gallery("galBlk", BG, b_row, w("blocked"), template_size="If(nfIsDesktop, 50, 108)", FillPortions=1, AlignInContainer=S, Visible=f"!IsEmpty({BF})", OnSelect=GB), empty("Blk", w("no_blocked"), f"IsEmpty({BF})"),
    bt("btnBlkNew", w("block"), 'Set(gblNewRoom, Blank()); Reset(cmbNewRoom); Reset(drpNewType); Reset(drpNewWhy); Reset(datNewBack); Set(gblMode, "new")', Visible="rrIsManager")], gap="nfSpace.Sm", FillPortions=2, AlignInContainer=S, Visible='nfIsDesktop || Coalesce(gblMode, "list") = "list"')
blk = page("Blocked", w("blocked"), w("late_first"), [container("cntBlkSplit", "Horizontal", [blst, one, new], gap="nfSpace.Lg", FillPortions=1, AlignInContainer=S, LayoutAlignItems="LayoutAlignItems.Stretch")], "Blocked", wide=True, scroll=False, onvisible=f"If(IsBlank(gblMode), Set(gblMode, \"list\"));\n{LISTS};\nIf(nfIsDesktop && gblMode = \"list\", Set(recGrp, First({BG})); Set(gblMode, \"one\"))")
def brand(nodes):
    for n in nodes:
        if str(n.get("Control", "")).startswith("ModernButton"): n["Properties"].setdefault("BasePaletteColor", "=nfColor.Primary")
        brand(n.get("Children", []) or [])
for sc in (rooms, room, report, jobs, job, insp, blk): brand(sc["Children"])
a = app(formulas=theme + rules, StartScreen="scrRooms", MinScreenWidth=320, MinScreenHeight=400)
files = write_app(OUT, a, [rooms, room, report, jobs, job, insp, blk])
print(len(files), "files,", len(USED), "fixed words used,", sorted(k for k in W if k not in USED and k not in vals), "not used")
