#!/usr/bin/env python3
"""Room Ready: the report, 7 pages and one tooltip page. python3 build_report.py [out folder]"""
import json, os, sys, uuid
H = os.path.dirname(os.path.abspath(__file__)); KIT = os.path.join(H, "..", "kit"); sys.path.insert(0, KIT)
import pbir_kit as k
O = sys.argv[1] if len(sys.argv) > 1 else H; N = "P45_RoomReady"; NS = uuid.UUID("45450000-4545-4545-8545-454545454546"); R = f"{N}.Report"
INK, SEC, MUT, BLUE, MID, GREY, LINE, PAGE = "#1A1A18", "#55564F", "#6B6C65", "#0047A0", "#6B93C8", "#8A8B83", "#DEDDD6", "#FAFAF8"
k.configure(INK=INK, SEC=SEC, TER=MUT, CARD_BG="#FFFFFF", BORDER=LINE, PAGE_BG=PAGE, D1=BLUE, D3=BLUE)
J = lambda p, o: k.write_json(os.path.join(O, p), o); WRITTEN = set()
M = "_Measures"; P = k.pos; me = lambda n, d=None: k.measure(M, n, d); co = lambda e, c, d=None: k.column(e, c, d)
mexp = lambda n: {"Measure": {"Expression": {"SourceRef": {"Entity": M}}, "Property": n}}
def titled(v, title=None, sub=None):
    c = v["visual"]["visualContainerObjects"]
    if title: c["title"][0]["properties"]["text"] = k.mtext(M, title)
    if sub: c["subTitle"][0]["properties"]["text"] = k.mtext(M, sub)
    return v
def widths(v, ws):
    v["visual"]["objects"]["columnWidth"] = [{"properties": {"value": k.num(w)}, "selector": {"metadata": n}} for n, w in ws]
    v["visual"]["objects"]["values"][0]["properties"].update({"backColorPrimary": k.color("#FFFFFF"), "backColorSecondary": k.color("#F7F7F4")}); return v
def centred(v, *names):
    v["visual"]["objects"]["columnFormatting"] = [{"properties": {"alignment": k.s("Center"), "styleHeader": k.b(True), "styleValues": k.b(True)}, "selector": {"metadata": n}} for n in names]; return v
def heading(name, p, text, size, colr, bold):
    v = k.takeaway(name, p, M, "Rooms", size, colr, bold, alt=text); v["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"] = k.s(text); return v
def bar_colour(v, name):
    v["visual"]["objects"]["dataPoint"] = [{"properties": {"fill": {"solid": {"color": {"expr": mexp(name)}}}}, "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}]}}]; return v
def above(fname, name, low=0, high=None):
    """Visual filter: the measure is over `low` and, when given, at most `high`."""
    c = lambda kind, x: {"Comparison": {"ComparisonKind": kind, "Left": {"Measure": {"Expression": {"SourceRef": {"Source": "m"}}, "Property": name}}, "Right": {"Literal": {"Value": f"{x}D"}}}}
    cond = c(1, low) if high is None else {"And": {"Left": c(1, low), "Right": c(4, high)}}
    return {"name": fname, "field": mexp(name), "type": "Advanced", "filter": {"Version": 2, "From": [{"Name": "m", "Entity": M, "Type": 0}], "Where": [{"Condition": cond}]}}
def sync(v, group):
    v["visual"]["syncGroup"] = {"groupName": group, "fieldChanges": True, "filterChanges": True}; return v
def slicer(name, x, w, tab, ent, col, label, group=None, default=None):
    v = k.slicer(name, P(x, 8, w, 68, tab, tab), ent, col, label)
    v["visual"]["visualContainerObjects"]["title"] = [{"properties": {"show": k.b(True), "text": k.s(label), "fontSize": k.num(9), "fontColor": k.color(SEC)}}]
    if default:
        v["visual"]["objects"]["general"] = [{"properties": {"filter": {"filter": {"Version": 2, "From": [{"Name": "c", "Entity": ent, "Type": 0}], "Where": [{"Condition": {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "c"}}, "Property": col}}], "Values": [[{"Literal": {"Value": f"'{default}'"}}]]}}}]}}}}]
        v["visual"]["objects"]["selection"] = [{"properties": {"singleSelect": k.b(True)}}]
    return sync(v, group) if group else v
def kpis(cards, alt, filters=None):
    v = k.kpi_card("kpi", P(24, 122, 1232, 84, 6, 6), [(M, a, b) for a, b in cards], alt)
    v["visual"]["visualContainerObjects"].update({"background": [{"properties": {"show": k.b(True), "color": k.color("#FFFFFF"), "transparency": k.num(0)}}], "border": [{"properties": {"show": k.b(True), "color": k.color(LINE), "radius": k.num(6)}}]})
    v["visual"]["objects"]["layout"][0]["properties"].update({"backgroundFillColor": k.color("#FFFFFF"), "borderColor": k.color("#FFFFFF")})
    if filters: v["filterConfig"] = {"filters": filters}
    return v
def head(title, sub, slicers, wide=860):
    return [k.takeaway("title", P(24, 14, wide, 34, 1, 1), M, title, 16, INK, True), k.takeaway("subtitle", P(24, 48, wide, 24, 2, 2), M, sub, 10, SEC)] + slicers + [k.nav("nav", P(24, 80, 1232, 32, 5, 5))]
NOTE = "Synthetic data for a fictional hotel group."
def note(text=NOTE):
    v = k.textbox("note", P(24, 694, 1232, 20, 40, 40), [(text, 8, SEC, False, False)], flag=True)
    v["visual"]["objects"]["general"][0]["properties"]["paragraphs"][0]["textRuns"][0]["textStyle"]["fontFamily"] = "Segoe UI"; return v
HOTEL = lambda: slicer("slHotel", 1076, 180, 4, "Hotel", "HotelName", "Hotel", "SyncHotel")
YEAR = lambda: slicer("slYear", 936, 128, 3, "Date", "Year", "Year", "SyncYear")
def steps(p, fname):
    v = k.chart("steps", "clusteredBarChart", p, co("Hotel", "HotelName", "Hotel"), [me("Step Hours", "Hours")], "x", "Urgent faults, middle value of each step. The steps do not add up to the total", "Bars per hotel for the three steps of an urgent fault: wait to accept, repair, wait for inspection.", sort=k.by_column("Hotel", "HotelName"), margin=40, filters=[k.cat_filter(fname, "Fault", "Priority", ["Urgent"])])
    v["visual"]["query"]["queryState"]["Rows"] = {"projections": [co("Step", "Step", "Step")]}
    v["visual"]["objects"]["smallMultiplesLayout"] = [{"properties": {"rowCount": k.lng(1), "columnCount": k.lng(3)}}]
    return titled(bar_colour(v, "Step Colour"), "Steps Title")
def strip(p, title):
    v = k.xmatrix("strip", p, [co("Hotel", "HotelName", "Hotel")], [co("Coming Night", "Night", "Night")], [me("Expected Occupancy Points", "Expected occupancy, %")], "x", "Expected occupancy in %, by night. Dark blue marks a quiet night", "Table of expected occupancy by hotel and coming night. Quiet nights are dark blue.")
    o = v["visual"]["objects"]; q = f"{M}.Expected Occupancy Points"; wild = {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": q}
    o["values"] = [{"properties": {"bandedRowHeaders": k.b(False), "fontSize": k.num(8), "fontColorPrimary": k.color(INK), "fontColorSecondary": k.color(INK)}}, {"properties": {"backColor": {"solid": {"color": {"expr": mexp("Night Fill")}}}, "fontColor": {"solid": {"color": {"expr": mexp("Night Text")}}}}, "selector": wild}]
    o["columnHeaders"][0]["properties"].update({"fontSize": k.num(7), "fontFamily": k.s("Arial"), "wordWrap": k.b(True), "autoSizeColumnWidth": k.b(False), "alignment": k.s("Center")})
    o["rowHeaders"][0]["properties"].update({"fontSize": k.num(9), "backColor": k.color("#FFFFFF")})
    o["subTotals"] = [{"properties": {"rowSubtotals": k.b(False), "columnSubtotals": k.b(False)}}]
    o["columnWidth"] = [{"properties": {"value": k.num(30)}, "selector": {"metadata": q}}, {"properties": {"value": k.num(92)}, "selector": {"metadata": "Hotel.HotelName"}}]
    o["columnFormatting"] = [{"properties": {"alignment": k.s("Center"), "styleHeader": k.b(False), "styleValues": k.b(True)}, "selector": {"metadata": q}}]
    o["grid"][0]["properties"].update({"gridHorizontal": k.b(True), "gridHorizontalColor": k.color("#FFFFFF"), "gridHorizontalWeight": k.num(2), "gridVertical": k.b(True), "gridVerticalColor": k.color("#FFFFFF"), "gridVerticalWeight": k.num(2), "rowPadding": k.num(4)})
    return titled(v, title)
PAGES = {}
# ------------------------------------------------------------------ 1 Overview
PAGES["PageOverview"] = ("Overview", head("Overview Title", "Overview Subtitle", [HOTEL()], 1030) + [
 kpis([("Occupancy This Year", "Occupancy this year"), ("Occupancy Of Rooms We Could Sell This Year", "On rooms we could sell"), ("RevPAR This Year", "Revenue per room owned"), ("Change This Year", "Against last year"), ("Lost Sales", "Lost sales, all nights"), ("Rooms Blocked Now", "Rooms blocked now"), ("Open Faults", "Open faults")], "Occupancy, revenue per room, change against last year, lost sales, rooms blocked now and open faults."),
 titled(centred(widths(k.table_ex("blocks", P(24, 218, 604, 232, 7, 7), [co("Hotel", "HotelName", "Hotel"), co("Block", "Reason", "Reason"), co("Block", "BlockType", "Status"), me("Blocks", "Rooms"), co("Block", "ReturnDate", "Back on"), co("Block", "ReturnState", "Return")], "x", "Rooms blocked now, late ones first", "Table of rooms blocked now by hotel and reason, with the return date.", sort=k.by_column("Block", "ReturnDate"), filters=[k.cat_filter("fOpenBlocks", "Block", "IsOpen", ["Yes"])]),
  [("Hotel.HotelName", 98), ("Block.Reason", 146), ("Block.BlockType", 100), (M + ".Blocks", 54), ("Block.ReturnDate", 96), ("Block.ReturnState", 72)]), M + ".Blocks"), "Blocks Title"),
 steps(P(644, 218, 612, 232, 8, 8), "fUrgentOverview"), strip(P(24, 462, 1232, 226, 9, 9), "Quiet Title"), note()], {})
# ------------------------------------------------------------------ 2 Cost
def cost():
    m = titled(k.chart("byMonth", "columnChart", P(24, 218, 760, 240, 7, 7), co("Date", "Month"), [me("Lost Sales")], "x", "Lost sales by month", "Column chart of lost sales by month.", colors=[BLUE], sort=k.by_column("Date", "Month"), labels=False, value_axis=True, filters=[above("fMonthSold", "Rooms Sold")]), "Month Title")
    m["visual"]["objects"]["valueAxis"][0]["properties"].update({"gridlineShow": k.b(True), "gridlineColor": k.color("#EDECE6")})
    m["visual"]["visualContainerObjects"]["visualTooltip"] = [{"properties": {"show": k.b(True), "type": k.s("Canvas"), "section": k.s("TipNights")}}]
    return head("Cost Title", "Cost Subtitle", [YEAR(), HOTEL()], 890) + [
     kpis([("Lost Sales", "Lost sales"), ("Expected Loss", "Usual estimate"), ("Highest Loss", "Most it could be"), ("Out-of-order Nights", "Out-of-order room nights"), ("Lost Room Nights", "Of these, nights that cost a sale")], "Lost sales, the usual estimate, the most it could be, out-of-order room nights, and those that cost a sale."), m,
     titled(k.chart("byReason", "barChart", P(800, 218, 456, 240, 8, 8), co("Block Night", "Reason"), [me("Lost Sales By Reason", "Lost sales")], "x", "x", "Bar chart of lost sales by the reason the room was blocked.", colors=[BLUE], sort=k.by_measure(M, "Lost Sales By Reason"), margin=45, filters=[above("fReasonLost", "Lost Sales By Reason")]), "Reason Title", "Reason Subtitle"),
     widths(k.table_ex("nights", P(24, 470, 760, 218, 9, 9), [co("Date", "Date", "Night"), co("Hotel", "HotelName", "Hotel"), me("Out-of-order Nights", "Rooms blocked"), me("Guests Turned Away", "Guests turned away"), me("Lost Room Nights", "Rooms lost"), me("Lost Sales", "Lost sales")], "The nights that cost the most", "Only nights when a guest was turned away and a room was blocked", "Table of nights with lost sales, highest first.", sort=k.by_measure(M, "Lost Sales"), filters=[above("fLostNights", "Lost Sales")]),
      [("Date.Date", 120), ("Hotel.HotelName", 140), (M + ".Out-of-order Nights", 115), (M + ".Guests Turned Away", 135), (M + ".Lost Room Nights", 100), (M + ".Lost Sales", 105)]),
     widths(k.matrix("byHotel", P(800, 470, 456, 218, 10, 10), [co("Hotel", "HotelName", "Hotel")], [me("Out-of-order Nights", "Blocked"), me("Lost Room Nights", "Cost a sale"), me("Lost Sales", "Lost sales"), me("Expected Loss", "Usual estimate")], "Lost sales by hotel", "Blocked counts room nights out of order", "Table of out-of-order nights, lost sales and the usual estimate by hotel.", sort=k.by_measure(M, "Lost Sales")),
      [("Hotel.HotelName", 100), (M + ".Out-of-order Nights", 84), (M + ".Lost Room Nights", 72), (M + ".Lost Sales", 76), (M + ".Expected Loss", 92)]),
     note(NOTE + " There is no industry standard for the cost of a blocked room, so three figures are shown.")]
PAGES["PageCost"] = ("Cost of blocked rooms", cost(), {})
# ------------------------------------------------------------------ 3 Report to ready
def ready():
    t = titled(k.chart("target", "barChart", P(800, 218, 456, 232, 8, 8), co("Fault", "PriorityTarget"), [me("On Target", "On target")], "x", "Share of fixed faults that met our own target", "Bar chart of the share of fixed faults that met the target, by priority.", colors=[BLUE], sort=k.by_column("Fault", "PriorityTarget"), margin=50, filters=[k.cat_filter("fHasTarget", "Fault", "IsPlanned", ["No"])]), "Target Title")
    t["visual"]["objects"]["valueAxis"][0]["properties"].update({"start": k.num(0), "end": k.num(1.15)}); t["visual"]["objects"]["labels"][0]["properties"]["labelPosition"] = k.s("OutsideEnd")
    h = titled(bar_colour(k.chart("byHour", "columnChart", P(24, 462, 760, 226, 9, 9), co("Fault", "FixedHour", "Hour the repair ended"), [me("Hours To Inspect", "Wait for inspection")], "x", "Middle wait for inspection, by the hour the repair ended", "Column chart of the middle wait for inspection by the hour the repair ended.", sort=k.by_column("Fault", "FixedHour")), "Hour Colour"), "Wait Hour Title")
    f = titled(widths(k.table_ex("open", P(800, 462, 456, 226, 10, 10), [co("Fault", "Room", "Room"), co("Fault", "FaultItem", "Fault"), co("Fault", "Priority", "Priority"), co("Fault", "FaultStatus", "Status")], "x", "Most urgent first", "Table of open faults, most urgent first.", sort=k.by_column("Fault", "Priority"), filters=[k.cat_filter("fOpenFaults", "Fault", "IsOpen", ["Yes"])]), [("Fault.Room", 74), ("Fault.FaultItem", 144), ("Fault.Priority", 72), ("Fault.FaultStatus", 118)]), "Open Title")
    return head("Ready Title", "Fault Subtitle", [YEAR(), HOTEL()], 890) + [kpis([("Report To Ready Hours", "Urgent fault to ready"), ("Minutes To Accept", "Wait to accept"), ("Hours To Fix", "Repair"), ("Hours To Inspect", "Wait for inspection"), ("On Target", "Urgent faults on target")], "Urgent faults: time to ready, wait to accept, repair, wait for inspection, and share on target.", [k.cat_filter("fUrgentCards", "Fault", "Priority", ["Urgent"])]), steps(P(24, 218, 760, 232, 7, 7), "fUrgentSteps"), t, h, f, note()]
PAGES["PageReady"] = ("Report to ready", ready(), {"visualInteractions": [{"source": "slYear", "target": "open", "type": "NoFilter"}]})
# ------------------------------------------------------------------ 4 Repeat faults
def repeat():
    g = titled(bar_colour(k.chart("byGroup", "barChart", P(24, 218, 604, 232, 7, 7), co("Fault", "FaultGroup"), [me("Repeat Share", "Repeat share")], "x", "Repeat faults as a share of faults in the group", "Bar chart of the repeat share by fault group.", sort=k.by_measure(M, "Repeat Share"), margin=40), "Group Colour"), "Group Title")
    fl = titled(bar_colour(k.chart("byFloor", "columnChart", P(644, 218, 612, 232, 8, 8), co("Room", "Floor"), [me("Air Conditioning Repeat Share", "Repeat share")], "x", "Air conditioning repeats by floor, Kuala Lumpur. The hotel filter does not change this chart", "Column chart of the air conditioning repeat share by floor in Kuala Lumpur.", sort=k.by_column("Room", "Floor"), filters=[k.cat_filter("fKLRooms", "Room", "RoomHotel", ["Kuala Lumpur"])]), "Floor Colour"), "Floor Title")
    fl["visual"]["objects"]["categoryAxis"][0]["properties"]["axisType"] = k.s("Categorical")
    r = centred(widths(k.table_ex("rooms", P(24, 462, 1232, 226, 9, 9), [me("Room Repeat Rank", "Place"), co("Room", "Room", "Room"), co("Room", "RoomHotel", "Hotel"), co("Room", "RenovatedYear", "Last renovated"), me("Unplanned Faults", "Faults"), me("Repeat Faults", "Repeat faults"), me("Air Conditioning Faults", "Air conditioning faults")], "Six rooms to look at first", "Most repeat faults, then most faults", "Table of the six rooms with the most repeat faults.", sort=k.by_measure(M, "Room Repeat Rank", False), filters=[above("fTopRooms", "Room Repeat Rank", 0, 6)]),
     [(M + ".Room Repeat Rank", 70), ("Room.Room", 120), ("Room.RoomHotel", 180), ("Room.RenovatedYear", 150), (M + ".Unplanned Faults", 130), (M + ".Repeat Faults", 150), (M + ".Air Conditioning Faults", 190)]), M + ".Room Repeat Rank")
    return head("Repeat Title", "Fault Subtitle", [YEAR(), HOTEL()], 890) + [kpis([("Repeat Faults", "Repeat faults"), ("Repeat Share", "Share of all faults"), ("Fixed First Time", "Fixed first time"), ("Judged Faults", "Faults judged"), ("Air Conditioning Repeat Share", "Air conditioning repeats")], "Repeat faults, their share, fixed first time, faults judged and the air conditioning repeat share."), g, fl, r, note()]
PAGES["PageRepeat"] = ("Repeat faults", repeat(), {"visualInteractions": [{"source": "slHotel", "target": "byFloor", "type": "NoFilter"}]})
# ------------------------------------------------------------------ 5 Against last year
def last():
    c = titled(k.chart("byMonthChange", "clusteredColumnChart", P(24, 218, 1232, 250, 7, 7), co("Date", "Month Name", "Month"), [me("Change Same Event", "Same event"), me("Change Same Weekday", "Same weekday"), me("Change Same Date", "Same date")], "x", "x", "Column chart of the change in revenue per room by month, on three ways to choose last year's night.", colors=[BLUE, MID, GREY], sort=k.by_column("Date", "Month Name"), legend=True), "Last Year Month Title", "Last Year Month Subtitle")
    c["visual"]["objects"]["legend"][0]["properties"]["position"] = k.s("TopRight"); c["visual"]["objects"]["labels"][0]["properties"].update({"labelPrecision": k.lng(0), "fontSize": k.num(8)})
    h = widths(k.table_ex("holidays", P(24, 480, 1232, 208, 8, 8), [co("Date", "Festival", "Holiday"), me("First Night", "First night"), me("First Night Last Year", "First night last year"), me("Days Apart", "Days apart"), me("RevPAR Matched", "This year"), me("RevPAR Last Year", "Last year"), me("RevPAR Change", "Change")], "The holidays that moved, compared with themselves", "Revenue per room owned on the nights around each holiday, eve included", "Table of four holidays with their dates and revenue per room in both years.", sort=k.by_measure(M, "First Night", False), filters=[k.cat_filter("fMoved", "Date", "Festival", ["Chinese New Year", "Hari Raya Aidilfitri", "Hari Raya Haji", "Deepavali"]), k.cat_filter("fEventBasis", "Last Year Basis", "Basis", ["Same event"])]),
     [("Date.Festival", 200), (M + ".First Night", 130), (M + ".First Night Last Year", 170), (M + ".Days Apart", 110), (M + ".RevPAR Matched", 120), (M + ".RevPAR Last Year", 120), (M + ".RevPAR Change", 110)])
    return head("Last Year Title", "Last Year Subtitle", [slicer("slBasis", 914, 150, 3, "Last Year Basis", "Basis", "Compare by", None, "Same event"), HOTEL()], 880) + [kpis([("RevPAR Matched", "Revenue per room, matched nights"), ("RevPAR Last Year", "The same nights last year"), ("Change Same Event", "Same event"), ("Change Same Weekday", "Same weekday"), ("Change Same Date", "Same date")], "Revenue per room on matched nights, last year, and the change on three bases."), c, h, note()]
PAGES["PageLastYear"] = ("Against last year", last(), {"visualInteractions": [{"source": "slBasis", "target": "holidays", "type": "NoFilter"}], "filterConfig": {"filters": [k.cat_filter("fThisYear", "Date", "Is This Year", ["Yes"])]}})
# ------------------------------------------------------------------ 6 Quiet nights ahead
def ahead():
    r = widths(k.table_ex("runs", P(24, 468, 604, 220, 9, 9), [co("Hotel", "HotelName", "Hotel"), me("Quiet Run Starts", "From"), me("Quiet Run Ends", "To"), me("Quiet Run Nights", "In a row"), me("Quiet Run Occupancy", "Expected occupancy"), me("Quiet Run Rooms Free", "Rooms free")], "Best time for planned work, by hotel", "Longest run of quiet nights. Rooms free on every night of it", "Table of the longest quiet run per hotel.", sort=k.by_column("Hotel", "HotelName")), [("Hotel.HotelName", 120), (M + ".Quiet Run Starts", 72), (M + ".Quiet Run Ends", 72), (M + ".Quiet Run Nights", 76), (M + ".Quiet Run Occupancy", 140), (M + ".Quiet Run Rooms Free", 90)])
    w = k.chart("byWeek", "clusteredColumnChart", P(644, 468, 612, 220, 10, 10), co("Coming Night", "Week"), [me("Rooms Booked", "Held now"), me("Rooms Booked Last Year", "Same distance last year")], "Bookings held now against the same distance last year", "Room nights by week, nights with a match last year", "Column chart of room nights booked by week, now and at the same distance last year.", colors=[BLUE, GREY], sort=k.by_column("Coming Night", "Week"), legend=True, filters=[k.cat_filter("fHasMatch", "Coming Night", "HasMatch", ["Yes"])])
    w["visual"]["objects"]["legend"][0]["properties"]["position"] = k.s("TopRight")
    return head("Quiet Title", "Ahead Subtitle", [HOTEL()], 1030) + [kpis([("Rooms Booked", "Rooms booked ahead"), ("Pickup 7 Days", "Added in 7 days"), ("Pace", "Against last year at this distance"), ("Expected Occupancy", "Expected occupancy"), ("Quiet Nights", "Quiet hotel nights")], "Rooms booked ahead, added in 7 days, against last year at this distance, expected occupancy and quiet nights."), strip(P(24, 218, 1232, 238, 7, 7), "Run Title"), r, w, note()]
PAGES["PageAhead"] = ("Quiet nights ahead", ahead(), {})
# ------------------------------------------------------------------ 7 Guide
def guide():
    def g(name, x, sec, z):
        v = widths(k.table_ex(name, P(x, 122, 608, 566, z, z), [co("Guide", "Term", "Figure"), co("Guide", "Meaning", "What it means")], sec, "", f"Definitions: {sec}.", sort=k.by_column("Guide", "Term"), filters=[k.cat_filter("fSection" + name, "Guide", "Section", [sec])]), [("Guide.Term", 140), ("Guide.Meaning", 430)])
        v["visual"]["objects"]["values"][0]["properties"].update({"wordWrap": k.b(True), "fontSize": k.num(10)}); v["visual"]["objects"]["grid"][0]["properties"]["rowPadding"] = k.num(6); return v
    return [heading("title", P(24, 14, 860, 34, 1, 1), "What every figure means", 16, INK, True), heading("subtitle", P(24, 48, 860, 24, 2, 2), "Limits such as minutes and days come from the settings list that the app also uses", 10, SEC, False), k.nav("nav", P(24, 80, 1232, 32, 5, 5)), g("guideA", 24, "Rooms, money and time", 6), g("guideB", 648, "Repeats, last year and coming nights", 7), note()]
PAGES["PageGuide"] = ("Guide", guide(), {})
PAGES["TipNights"] = ("Tooltip nights", [k.table_ex("tipTable", P(8, 8, 404, 224, 1, 1), [co("Date", "Date", "Night"), co("Hotel", "HotelName", "Hotel"), me("Out-of-order Nights", "Blocked"), me("Guests Turned Away", "Turned away"), me("Lost Sales", "Lost sales")], "Nights with lost sales this month", "", "Nights with lost sales in the month under the pointer.", sort=k.by_measure(M, "Lost Sales"), filters=[above("fTipNights", "Lost Sales")])], {"type": "Tooltip", "visibility": "HiddenInViewMode"})
# ------------------------------------------------------------------ files
def put(p, o): J(p, o); WRITTEN.add(os.path.normpath(os.path.join(O, p)))
put(f"{N}.pbip", {"$schema": k.SCHEMA["pbip"], "version": "1.0", "artifacts": [{"report": {"path": R}}], "settings": {}})
put(f"{R}/definition.pbir", {"$schema": k.SCHEMA["pbir"], "version": "4.0", "datasetReference": {"byPath": {"path": f"../{N}.SemanticModel"}}}); put(f"{R}/definition/version.json", {"$schema": k.SCHEMA["version"], "version": "2.0.0"})
TH = "PowerBI_Theme_Korea_Obangsaek.json"
put(f"{R}/definition/report.json", {"$schema": k.SCHEMA["report"], "themeCollection": {"customTheme": {"name": TH, "reportVersionAtImport": {"visual": "2.11.0", "report": "3.3.0", "page": "2.1.0"}, "type": "RegisteredResources"}}, "objects": {"outspacePane": [{"properties": {"expanded": k.b(False)}}]}, "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": TH, "path": TH, "type": "CustomTheme"}]}], "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True, "useEnhancedTooltips": True}})
th = json.load(open(os.path.join(KIT, TH), encoding="utf-8")); th["name"] = TH; put(f"{R}/StaticResources/RegisteredResources/{TH}", th)
for n, (d, vs, x) in PAGES.items():
    tip = n == "TipNights"; put(f"{R}/definition/pages/{n}/page.json", {"$schema": k.SCHEMA["page"], "name": n, "displayName": d, "displayOption": "FitToPage", "height": 240 if tip else 720, "width": 420 if tip else 1280, "objects": {"background": [{"properties": {"color": k.color(PAGE), "transparency": k.num(0)}}]}, **x})
    for v in vs: put(f"{R}/definition/pages/{n}/visuals/{v['name']}/visual.json", v)
put(f"{R}/definition/pages/pages.json", {"$schema": k.SCHEMA["pages"], "pageOrder": list(PAGES), "activePageName": "PageOverview"})
put(f"{R}/.platform", {"$schema": k.SCHEMA["platform"], "metadata": {"type": "Report", "displayName": N}, "config": {"version": "2.0", "logicalId": str(uuid.uuid5(NS, "Report"))}})
stale = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(O, R, "definition")) for f in fs if os.path.normpath(os.path.join(r, f)) not in WRITTEN]
print(len(PAGES), "pages", sum(len(v[1]) for v in PAGES.values()), "visuals; files not written by this build:", len(stale), stale[:5])
if stale: sys.exit(3)
