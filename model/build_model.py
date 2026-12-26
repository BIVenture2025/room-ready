#!/usr/bin/env python3
"""Room Ready: the semantic model. Sources: the RR_ lists and the library Hotel System on one SharePoint site.
python3 build_model.py [out folder]   writes P45_RoomReady.SemanticModel (TMDL, CRLF)."""
import json, os, sys, uuid
H = os.path.dirname(os.path.abspath(__file__)); O = sys.argv[1] if len(sys.argv) > 1 else H; N = "P45_RoomReady"; S = f"{N}.SemanticModel"
NS = uuid.UUID("45450000-4545-4545-8545-454545454546"); t = lambda *a: str(uuid.uuid5(NS, "/".join(a)))
SITE = "https://<yourtenant>.sharepoint.com/sites/RoomReady"
def W(p, x):
    p = os.path.join(O, S, p); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8", newline="").write(x.replace("\r\n", "\n").replace("\n", "\r\n"))
q = lambda n: f"'{n}'" if not n.replace("_", "").isalnum() else n
ind = lambda s, n: "\n".join(("\t" * n + l) if l.strip() else "" for l in s.strip("\n").split("\n"))
FMT = {"dateTime": "d mmm yyyy", "int64": "#,0", "double": "#,0.00"}
TABLES = []
def table(name, doc, cols, m, date=False):
    """cols: (name, type, visible, options). options: sort, fmt, key, doc."""
    o = f"/// {doc}\ntable {q(name)}\n\tlineageTag: {t(name)}\n" + ("\tdataCategory: Time\n" if date else "") + "\n"
    for c in cols:
        n, d, vis = c[:3]; x = c[3] if len(c) > 3 else {}; f = x.get("fmt", FMT.get(d))
        o += (f"\t/// {x['doc']}\n" if x.get("doc") else "") + f"\tcolumn {q(n)}\n" + ("\t\tisKey\n" if x.get("key") else "") + f"\t\tdataType: {d}\n" + ("" if vis else "\t\tisHidden\n") + (f"\t\tformatString: {f}\n" if f else "") + f"\t\tlineageTag: {t(name, n)}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {n}\n" + (f"\t\tsortByColumn: {q(x['sort'])}\n" if x.get("sort") else "") + "\n\t\tannotation SummarizationSetBy = Automatic\n\n"
    o += f"\tpartition {q(name)} = m\n\t\tmode: import\n\t\tsource =\n{ind(m, 4)}\n\n\tannotation PBI_ResultType = Table\n\n"
    W(f"definition/tables/{name}.tmdl", o); TABLES.append(name)

# ------------------------------------------------------------------ shared queries
EX = [("SiteUrl", f'"{SITE}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]', "Text"),
("HotelFile", """(FileName as text) as table =>
let
    Files = SharePoint.Files(SiteUrl, [ApiVersion=15]),
    Found = Table.SelectRows(Files, each [Name] = FileName and Text.Contains([Folder Path], "/Hotel System/")),
    Parsed = Csv.Document(Found{0}[Content], [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Result = Table.PromoteHeaders(Parsed, [PromoteAllScalars=true])
in
    Result""", "Function"),
("ListRows", """(ListName as text, ColumnNames as list) as table =>
let
    Site = SharePoint.Tables(SiteUrl, [Implementation="2.0", ViewMode="All"]),
    Items = Site{[Title=ListName]}[Items],
    Result = Table.SelectColumns(Items, ColumnNames)
in
    Result""", "Function"),
("SiteTime", """(Stamp as any) as nullable datetime =>
let
    Result = if Stamp = null then null else if Stamp is datetimezone then DateTimeZone.RemoveZone(DateTimeZone.SwitchZone(Stamp, 8)) else DateTime.From(Stamp)
in
    Result""", "Function"),
("Limits", """let
    Raw = ListRows("RR_Settings", {"Title", "SettingValue"}),
    Pairs = Table.RenameColumns(Raw, {{"Title", "Name"}, {"SettingValue", "Value"}}),
    Result = Record.FromTable(Table.Buffer(Pairs))
in
    Result""", "Record"),
("Bookings", """let
    Raw = HotelFile("on_the_books.csv"),
    Result = Table.TransformColumnTypes(Raw, {{"SnapshotDate", type date}, {"Hotel", type text}, {"StayDate", type date}, {"RoomsBooked", Int64.Type}}, "en-US")
in
    Result""", "Table"),
("AsOfDate", """let
    Result = List.Max(Bookings[SnapshotDate])
in
    Result""", "Date"),
("HotelRows", """let
    Raw = ListRows("RR_Hotels", {"Title", "HotelName", "State", "Rooms", "SchoolGroup"}),
    Named = Table.RenameColumns(Raw, {{"Title", "Hotel"}}),
    Short = Table.TransformColumns(Named, {{"HotelName", each Text.Replace(_, "Tujuh Serai ", ""), type text}}),
    Result = Table.TransformColumnTypes(Short, {{"Hotel", type text}, {"State", type text}, {"Rooms", Int64.Type}, {"SchoolGroup", type text}}, "en-US")
in
    Result""", "Table"),
("NightRows", """let
    Raw = HotelFile("room_nights.csv"),
    Typed = Table.TransformColumnTypes(Raw, {{"Hotel", type text}, {"StayDate", type date}, {"RoomsOwned", Int64.Type}, {"RoomsOutOfOrder", Int64.Type}, {"RoomsSold", Int64.Type}, {"RoomRevenue", type number}, {"GuestsTurnedAway", Int64.Type}}, "en-US"),
    Lost = Table.AddColumn(Typed, "LostRooms", each List.Min({[RoomsOutOfOrder], [GuestsTurnedAway]}), Int64.Type),
    Sales = Table.AddColumn(Lost, "LostSales", each if [RoomsSold] = 0 then 0 else [LostRooms] * [RoomRevenue] / [RoomsSold], type number),
    Usual = Table.AddColumn(Sales, "ExpectedLoss", each [RoomsOutOfOrder] * [RoomRevenue] / [RoomsOwned], type number),
    Result = Table.AddColumn(Usual, "HighestLoss", each if [RoomsSold] = 0 then 0 else [RoomsOutOfOrder] * [RoomRevenue] / [RoomsSold], type number)
in
    Result""", "Table"),
("CalendarRows", """let
    Raw = HotelFile("calendar.csv"),
    Blanks = Table.ReplaceValue(Raw, "", null, Replacer.ReplaceValue, {"Festival", "SchoolBreak", "LastYearNight"}),
    Result = Table.TransformColumnTypes(Blanks, {{"Date", type date}, {"SchoolGroup", type text}, {"Festival", type text}, {"Ramadan", type text}, {"SchoolBreak", type text}, {"LastYearNight", type date}, {"LastYearRule", type text}}, "en-US")
in
    Result""", "Table"),
("BlockRows", """let
    Raw = ListRows("RR_Blocks", {"Title", "Room", "Hotel", "BlockType", "Reason", "FromDate", "ReturnDate", "ReturnedAt"}),
    Named = Table.RenameColumns(Raw, {{"Title", "BlockID"}}),
    Today = AsOfDate,
    Dated = Table.TransformColumns(Named, {{"FromDate", each DateTime.Date(SiteTime(_)), type date}, {"ReturnDate", each DateTime.Date(SiteTime(_)), type date}, {"ReturnedAt", each SiteTime(_), type nullable datetime}}),
    Typed = Table.TransformColumnTypes(Dated, {{"BlockID", type text}, {"Room", type text}, {"Hotel", type text}, {"BlockType", type text}, {"Reason", type text}}, "en-US"),
    Open = Table.AddColumn(Typed, "IsOpen", each if [ReturnedAt] = null then "Yes" else "No", type text),
    Result = Table.AddColumn(Open, "ReturnState", each if [IsOpen] = "No" then "Back" else if [ReturnDate] < Today then "Late" else "On time", type text)
in
    Result""", "Table")]
W("definition/expressions.tmdl", "".join((f"expression {n} = {b}\n" if n == "SiteUrl" else f"expression {n} =\n{ind(b, 2)}\n") + f"\tlineageTag: {t('expr', n)}\n\n\tannotation PBI_ResultType = {r}\n\n" for n, b, r in EX))

# ------------------------------------------------------------------ tables
table("Hotel", "One row per hotel.", [("Hotel", "string", False, {"key": True}), ("HotelName", "string", True), ("State", "string", True), ("Rooms", "int64", False), ("SchoolGroup", "string", False)], "let\n    Result = HotelRows\nin\n    Result")
table("Room", "One row per room.", [("Room", "string", True, {"key": True}), ("RoomHotel", "string", True, {"doc": "The hotel the room belongs to."}), ("Floor", "int64", True, {"fmt": "0"}), ("RoomType", "string", True), ("RenovatedYear", "int64", True, {"fmt": "0"})], """let
    Raw = ListRows("RR_Rooms", {"Title", "Hotel", "Floor", "RoomType", "RenovatedYear"}),
    Named = Table.RenameColumns(Raw, {{"Title", "Room"}, {"Hotel", "HotelCode"}}),
    Joined = Table.NestedJoin(Named, {"HotelCode"}, HotelRows, {"Hotel"}, "H", JoinKind.LeftOuter),
    WithName = Table.ExpandTableColumn(Joined, "H", {"HotelName"}, {"RoomHotel"}),
    Kept = Table.SelectColumns(WithName, {"Room", "RoomHotel", "Floor", "RoomType", "RenovatedYear"}),
    Result = Table.TransformColumnTypes(Kept, {{"Room", type text}, {"RoomHotel", type text}, {"Floor", Int64.Type}, {"RoomType", type text}, {"RenovatedYear", Int64.Type}}, "en-US")
in
    Result""")
table("Date", "One row per day. Holidays and school breaks come from the hotel system calendar.", [("Date", "dateTime", True, {"key": True}), ("Year", "int64", True, {"fmt": "0"}), ("Month No", "int64", False, {"fmt": "0"}), ("Month", "string", True, {"sort": "Month No"}), ("Month Of Year", "int64", False, {"fmt": "0"}), ("Month Name", "string", True, {"sort": "Month Of Year"}), ("Festival", "string", True), ("Ramadan", "string", True), ("School Break A", "string", True), ("School Break B", "string", True), ("Is This Year", "string", False, {"doc": "Yes for the year of the last closed night."})], """let
    FirstDay = #date(2025, 1, 1),
    LastDay = #date(2027, 12, 31),
    Days = List.Dates(FirstDay, Duration.Days(LastDay - FirstDay) + 1, #duration(1, 0, 0, 0)),
    Base = Table.FromColumns({Days}, type table [Date = date]),
    ThisYear = Date.Year(Date.AddDays(AsOfDate, -1)),
    AddYear = Table.AddColumn(Base, "Year", each Date.Year([Date]), Int64.Type),
    AddMonthNo = Table.AddColumn(AddYear, "Month No", each [Year] * 100 + Date.Month([Date]), Int64.Type),
    AddMonth = Table.AddColumn(AddMonthNo, "Month", each Date.ToText([Date], [Format="MMM yy", Culture="en-US"]), type text),
    AddMonthOfYear = Table.AddColumn(AddMonth, "Month Of Year", each Date.Month([Date]), Int64.Type),
    AddMonthName = Table.AddColumn(AddMonthOfYear, "Month Name", each Date.ToText([Date], [Format="MMM", Culture="en-US"]), type text),
    GroupA = Table.SelectRows(CalendarRows, each [SchoolGroup] = "A"),
    GroupB = Table.SelectRows(CalendarRows, each [SchoolGroup] = "B"),
    JoinA = Table.ExpandTableColumn(Table.NestedJoin(AddMonthName, {"Date"}, GroupA, {"Date"}, "A", JoinKind.LeftOuter), "A", {"Festival", "Ramadan", "SchoolBreak"}, {"Festival", "Ramadan", "School Break A"}),
    JoinB = Table.ExpandTableColumn(Table.NestedJoin(JoinA, {"Date"}, GroupB, {"Date"}, "B", JoinKind.LeftOuter), "B", {"SchoolBreak"}, {"School Break B"}),
    Flag = Table.AddColumn(JoinB, "Is This Year", each if [Year] = ThisYear then "Yes" else "No", type text),
    Result = Table.TransformColumnTypes(Flag, {{"Festival", type text}, {"Ramadan", type text}, {"School Break A", type text}, {"School Break B", type text}}, "en-US")
in
    Result""", date=True)
table("Room Night", "One row per hotel and closed night. Lost sales are worked out per row, so every total adds up.", [("Hotel", "string", False), ("StayDate", "dateTime", False)] + [(c, "int64", False) for c in ("RoomsOwned", "RoomsOutOfOrder", "RoomsSold", "GuestsTurnedAway", "LostRooms")] + [(c, "double", False) for c in ("RoomRevenue", "LostSales", "ExpectedLoss", "HighestLoss")], "let\n    Result = NightRows\nin\n    Result")
table("Block Night", "One row per out-of-order room and night, with an equal share of that night's lost sales.", [("Hotel", "string", False), ("StayDate", "dateTime", False), ("Room", "string", True), ("BlockID", "string", True), ("Reason", "string", True), ("WorkType", "string", True), ("PastReturnDate", "string", True), ("LostSales", "double", False)], """let
    PlannedReasons = {"Bathroom renewal", "Carpet and paint", "Air conditioning renewal"},
    Today = AsOfDate,
    OutOfOrder = Table.SelectRows(BlockRows, each [BlockType] = "Out of order"),
    Nights = Table.AddColumn(OutOfOrder, "StayDate", (Block) => let
        Back = if Block[ReturnedAt] = null then Today else DateTime.Date(Block[ReturnedAt]),
        Until = List.Min({Back, Today})
        in List.Dates(Block[FromDate], List.Max({0, Duration.Days(Until - Block[FromDate])}), #duration(1, 0, 0, 0)), type {date}),
    PerNight = Table.SelectRows(Table.ExpandListColumn(Nights, "StayDate"), each [StayDate] <> null),
    Typed = Table.TransformColumnTypes(PerNight, {{"StayDate", type date}}),
    LowestFirst = Table.Buffer(Table.Sort(Typed, {{"BlockID", Order.Ascending}})),
    OneBlock = Table.Distinct(LowestFirst, {"Room", "StayDate"}),
    Joined = Table.NestedJoin(OneBlock, {"Hotel", "StayDate"}, NightRows, {"Hotel", "StayDate"}, "N", JoinKind.LeftOuter),
    Night = Table.ExpandTableColumn(Joined, "N", {"LostSales", "RoomsOutOfOrder"}, {"NightSales", "NightBlocked"}),
    Share = Table.AddColumn(Night, "LostSales", each if [NightBlocked] = null or [NightBlocked] = 0 then 0 else [NightSales] / [NightBlocked], type number),
    Work = Table.AddColumn(Share, "WorkType", each if List.Contains(PlannedReasons, [Reason]) then "Planned work" else "Breakdown", type text),
    Late = Table.AddColumn(Work, "PastReturnDate", each if [StayDate] >= [ReturnDate] then "Yes" else "No", type text),
    Result = Table.SelectColumns(Late, {"Hotel", "StayDate", "Room", "BlockID", "Reason", "WorkType", "PastReturnDate", "LostSales"})
in
    Result""")
table("Fault", "One row per fault reported in the app.", [("FaultID", "string", True, {"key": True}), ("Room", "string", False), ("Hotel", "string", False), ("FaultGroup", "string", True), ("FaultItem", "string", True), ("Priority", "string", True, {"sort": "PriorityOrder"}), ("PriorityOrder", "int64", False), ("PriorityTarget", "string", True, {"sort": "PriorityOrder", "doc": "The priority and its target, from the settings list."}), ("FaultStatus", "string", True), ("ReportedAt", "dateTime", True, {"fmt": "d mmm yyyy hh:nn"}), ("ReportedDate", "dateTime", False), ("AcceptedAt", "dateTime", True, {"fmt": "d mmm yyyy hh:nn"}), ("FixedAt", "dateTime", True, {"fmt": "d mmm yyyy hh:nn"}), ("ReleasedAt", "dateTime", True, {"fmt": "d mmm yyyy hh:nn"}), ("SentBack", "int64", False), ("WaitingParts", "string", True), ("FixedHourNo", "int64", False), ("FixedHour", "string", True, {"sort": "FixedHourNo", "doc": "The hour in which the repair ended."}), ("MinutesToAccept", "double", False), ("HoursToAccept", "double", False), ("HoursToFix", "double", False), ("HoursToInspect", "double", False), ("HoursToReady", "double", False), ("InspectedNextDay", "string", False), ("IsPlanned", "string", True), ("IsOpen", "string", True), ("IsTimed", "string", False, {"doc": "Yes when released and not planned work: the faults behind every time figure."}), ("MetTarget", "string", True, {"doc": "Yes or No for fixed faults that are not planned work, else blank."}), ("IsRepeat", "string", True), ("IsJudged", "string", False), ("IsFirstTimeFix", "string", True)], """let
    Raw = ListRows("RR_Faults", {"Title", "Room", "Hotel", "FaultGroup", "FaultItem", "Priority", "FaultStatus", "ReportedAt", "AcceptedAt", "FixedAt", "ReleasedAt", "SentBack", "WaitingParts"}),
    Limit = Limits,
    Today = AsOfDate,
    Window = #duration(Limit[RepeatDays], 0, 0, 0),
    Stamp = type nullable datetime,
    Named = Table.RenameColumns(Raw, {{"Title", "FaultID"}}),
    Timed = Table.TransformColumns(Named, {{"ReportedAt", SiteTime, Stamp}, {"AcceptedAt", SiteTime, Stamp}, {"FixedAt", SiteTime, Stamp}, {"ReleasedAt", SiteTime, Stamp}}),
    Typed = Table.Buffer(Table.TransformColumnTypes(Timed, {{"FaultID", type text}, {"Room", type text}, {"Hotel", type text}, {"FaultGroup", type text}, {"FaultItem", type text}, {"Priority", type text}, {"FaultStatus", type text}, {"SentBack", Int64.Type}, {"WaitingParts", type text}}, "en-US")),
    Minutes = (Start, End) => if Start = null or End = null then null else Duration.TotalMinutes(End - Start),
    Hours = (Start, End) => if Start = null or End = null then null else Duration.TotalHours(End - Start),
    YesNo = (Test) => if Test then "Yes" else "No",
    Judge = (Group as table) as table => let
        Rows = Table.Buffer(Group),
        Released = List.Buffer(List.RemoveNulls(Rows[ReleasedAt])),
        Reported = List.Buffer(Rows[ReportedAt]),
        Repeat = Table.AddColumn(Rows, "IsRepeat", (Fault) => YesNo(List.MatchesAny(Released, (Earlier) => Fault[ReportedAt] > Earlier and Fault[ReportedAt] - Earlier <= Window)), type text)
        in Table.AddColumn(Repeat, "CameBack", (Fault) => Fault[ReleasedAt] <> null and List.MatchesAny(Reported, (Later) => Later > Fault[ReleasedAt] and Later - Fault[ReleasedAt] <= Window), type logical),
    NotPlanned = Table.SelectRows(Typed, each [Priority] <> "Planned"),
    Grouped = Table.Group(Table.SelectColumns(NotPlanned, {"FaultID", "Room", "FaultGroup", "ReportedAt", "ReleasedAt"}), {"Room", "FaultGroup"}, {{"Rows", Judge, type table}}),
    Flags = Table.Buffer(Table.SelectColumns(Table.Combine(Grouped[Rows]), {"FaultID", "IsRepeat", "CameBack"})),
    Joined = Table.ExpandTableColumn(Table.NestedJoin(Typed, {"FaultID"}, Flags, {"FaultID"}, "F", JoinKind.LeftOuter), "F", {"IsRepeat", "CameBack"}),
    Repeat = Table.ReplaceValue(Joined, null, "No", Replacer.ReplaceValue, {"IsRepeat"}),
    Planned = Table.AddColumn(Repeat, "IsPlanned", each YesNo([Priority] = "Planned"), type text),
    Open = Table.AddColumn(Planned, "IsOpen", each YesNo([ReleasedAt] = null), type text),
    IsTimed = Table.AddColumn(Open, "IsTimed", each YesNo([ReleasedAt] <> null and [Priority] <> "Planned"), type text),
    Day = Table.AddColumn(IsTimed, "ReportedDate", each DateTime.Date([ReportedAt]), type date),
    AcceptMin = Table.AddColumn(Day, "MinutesToAccept", each Minutes([ReportedAt], [AcceptedAt]), type number),
    AcceptHours = Table.AddColumn(AcceptMin, "HoursToAccept", each Hours([ReportedAt], [AcceptedAt]), type number),
    FixHours = Table.AddColumn(AcceptHours, "HoursToFix", each Hours([AcceptedAt], [FixedAt]), type number),
    InspectHours = Table.AddColumn(FixHours, "HoursToInspect", each Hours([FixedAt], [ReleasedAt]), type number),
    ReadyHours = Table.AddColumn(InspectHours, "HoursToReady", each Hours([ReportedAt], [ReleasedAt]), type number),
    NextDay = Table.AddColumn(ReadyHours, "InspectedNextDay", each if [FixedAt] = null or [ReleasedAt] = null then null else YesNo(DateTime.Date([ReleasedAt]) > DateTime.Date([FixedAt])), type text),
    HourNo = Table.AddColumn(NextDay, "FixedHourNo", each if [FixedAt] = null then null else Time.Hour(DateTime.Time([FixedAt])), Int64.Type),
    HourText = Table.AddColumn(HourNo, "FixedHour", each if [FixedHourNo] = null then null else Text.From([FixedHourNo]) & ":00", type text),
    Target = Table.AddColumn(HourText, "MetTarget", each if [FixedAt] = null or [Priority] = "Planned" then null
        else if [Priority] = "Urgent" then YesNo([MinutesToAccept] <> null and [MinutesToAccept] <= Limit[UrgentAcceptMinutes] and Minutes([ReportedAt], [FixedAt]) <= Limit[UrgentFixMinutes])
        else if [Priority] = "Tonight" then YesNo(DateTime.Date([FixedAt]) <= Date.AddDays(DateTime.Date([ReportedAt]), if Time.Hour(DateTime.Time([ReportedAt])) >= Limit[TonightCutoffHour] then 1 else 0))
        else YesNo(Hours([ReportedAt], [FixedAt]) <= Limit[MinorFixHours]), type text),
    Judged = Table.AddColumn(Target, "IsJudged", each YesNo([IsTimed] = "Yes" and Date.AddDays(DateTime.Date([ReleasedAt]), Limit[RepeatDays]) <= Today), type text),
    FirstTime = Table.AddColumn(Judged, "IsFirstTimeFix", each if [IsJudged] = "No" then null else YesNo(([SentBack] = null or [SentBack] = 0) and [CameBack] <> true), type text),
    Ranked = Table.AddColumn(FirstTime, "PriorityOrder", each List.PositionOf({"Urgent", "Tonight", "Minor", "Planned"}, [Priority]) + 1, Int64.Type),
    TargetText = [Urgent = "Urgent: accept in " & Text.From(Limit[UrgentAcceptMinutes]) & " min, fix in " & Text.From(Limit[UrgentFixMinutes] / 60) & " h", Tonight = "Tonight: fix the same day", Minor = "Minor: fix in " & Text.From(Limit[MinorFixHours] / 24) & " days", Planned = "Planned: by the return date"],
    Labelled = Table.AddColumn(Ranked, "PriorityTarget", each Record.FieldOrDefault(TargetText, [Priority], [Priority]), type text),
    Result = Table.RemoveColumns(Labelled, {"CameBack"})
in
    Result""")
table("Block", "One row per block: a room taken off sale, or marked with a small problem.", [("BlockID", "string", True, {"key": True}), ("Room", "string", False), ("Hotel", "string", False), ("BlockType", "string", True), ("Reason", "string", True), ("FromDate", "dateTime", True), ("ReturnDate", "dateTime", True), ("ReturnedAt", "dateTime", True, {"fmt": "d mmm yyyy hh:nn"}), ("IsOpen", "string", True), ("ReturnState", "string", True, {"doc": "Late when the return date is before today, On time, or Back."})], "let\n    Result = BlockRows\nin\n    Result")
table("Last Year Basis", "The three ways to choose last year's night.", [("Basis", "string", True, {"sort": "BasisOrder", "key": True}), ("BasisOrder", "int64", False), ("BasisText", "string", False, {"doc": "How a title names the basis."})], """let
    Raw = #table({"Basis", "BasisOrder", "BasisText"}, {{"Same event", 1, "once holidays are lined up"}, {"Same weekday", 2, "against the same weekday"}, {"Same date", 3, "against the same date"}}),
    Result = Table.TransformColumnTypes(Raw, {{"Basis", type text}, {"BasisOrder", Int64.Type}, {"BasisText", type text}})
in
    Result""")
table("Last Year Match", "One row per closed night, hotel and basis, beside its night last year. Nights without a match have no row.", [("Hotel", "string", False), ("StayDate", "dateTime", False), ("Basis", "string", False), ("LastYearNight", "dateTime", False), ("LastYearKey", "string", False), ("RoomsOwned", "int64", False), ("RoomRevenue", "double", False), ("LastYearRooms", "int64", False), ("LastYearRevenue", "double", False)], """let
    Nights = Table.Buffer(Table.SelectColumns(NightRows, {"Hotel", "StayDate", "RoomsOwned", "RoomRevenue"})),
    WithGroup = Table.ExpandTableColumn(Table.NestedJoin(Nights, {"Hotel"}, HotelRows, {"Hotel"}, "H", JoinKind.LeftOuter), "H", {"SchoolGroup"}),
    Links = Table.SelectColumns(CalendarRows, {"Date", "SchoolGroup", "LastYearNight"}),
    Event = Table.ExpandTableColumn(Table.NestedJoin(WithGroup, {"StayDate", "SchoolGroup"}, Links, {"Date", "SchoolGroup"}, "C", JoinKind.LeftOuter), "C", {"LastYearNight"}),
    ByEvent = Table.AddColumn(Event, "Basis", each "Same event", type text),
    ByWeekday = Table.AddColumn(Table.AddColumn(WithGroup, "LastYearNight", each Date.AddDays([StayDate], -364), type date), "Basis", each "Same weekday", type text),
    ByDate = Table.AddColumn(Table.AddColumn(WithGroup, "LastYearNight", each Date.AddYears([StayDate], -1), type date), "Basis", each "Same date", type text),
    All = Table.Combine({ByEvent, ByWeekday, ByDate}),
    YearBefore = Table.SelectRows(All, each [LastYearNight] <> null and Date.Year([LastYearNight]) = Date.Year([StayDate]) - 1),
    Matched = Table.NestedJoin(YearBefore, {"Hotel", "LastYearNight"}, Nights, {"Hotel", "StayDate"}, "L", JoinKind.Inner),
    Values = Table.ExpandTableColumn(Matched, "L", {"RoomsOwned", "RoomRevenue"}, {"LastYearRooms", "LastYearRevenue"}),
    Key = Table.AddColumn(Values, "LastYearKey", each [Hotel] & " " & Date.ToText([LastYearNight], [Format="yyyy-MM-dd", Culture="en-US"]), type text),
    Kept = Table.SelectColumns(Key, {"Hotel", "StayDate", "Basis", "LastYearNight", "LastYearKey", "RoomsOwned", "RoomRevenue", "LastYearRooms", "LastYearRevenue"}),
    Result = Table.TransformColumnTypes(Kept, {{"LastYearNight", type date}, {"LastYearRooms", Int64.Type}, {"LastYearRevenue", type number}})
in
    Result""")
table("Coming Night", "One row per hotel and coming night: bookings held now, a week ago and at the same distance last year.", [("Hotel", "string", False), ("StayDate", "dateTime", False), ("Night", "dateTime", True, {"fmt": "d mmm", "doc": "The coming night, short form."}), ("SnapshotDate", "dateTime", False), ("RoomsBooked", "int64", False), ("RoomsBookedWeekAgo", "int64", False), ("RoomsBookedLastYear", "int64", False), ("RoomsCanSell", "int64", False), ("RoomsExpected", "int64", False), ("RoomsFree", "int64", False), ("HasMatch", "string", False), ("IsQuiet", "string", True), ("IsBestRun", "string", True, {"doc": "Yes for the longest run of quiet nights of the hotel; the first one when two are equal."}), ("WeekOrder", "int64", False), ("Week", "string", True, {"sort": "WeekOrder"})], """let
    Today = AsOfDate,
    Limit = Limits,
    Books = Table.Buffer(Bookings),
    Nights = Table.Buffer(Table.SelectColumns(NightRows, {"Hotel", "StayDate", "RoomsOwned", "RoomsOutOfOrder", "RoomsSold"})),
    LastTwelve = Table.SelectRows(Nights, each [StayDate] >= Date.AddYears(Today, -1)),
    Averages = Table.Buffer(Table.Group(LastTwelve, {"Hotel"}, {{"QuietLimit", each List.Sum([RoomsSold]) / (List.Sum([RoomsOwned]) - List.Sum([RoomsOutOfOrder])) - Limit[QuietPoints] / 100, type number}})),
    OpenBlocks = Table.Buffer(Table.SelectRows(BlockRows, each [IsOpen] = "Yes" and [BlockType] = "Out of order")),
    Now = Table.SelectRows(Books, each [SnapshotDate] = Today and [StayDate] >= Today),
    WeekAgo = Table.SelectRows(Books, each [SnapshotDate] = Date.AddDays(Today, -7)),
    AddWeek = Table.ExpandTableColumn(Table.NestedJoin(Now, {"Hotel", "StayDate"}, WeekAgo, {"Hotel", "StayDate"}, "W", JoinKind.LeftOuter), "W", {"RoomsBooked"}, {"RoomsBookedWeekAgo"}),
    AddHotel = Table.ExpandTableColumn(Table.NestedJoin(AddWeek, {"Hotel"}, HotelRows, {"Hotel"}, "H", JoinKind.LeftOuter), "H", {"Rooms", "SchoolGroup"}),
    AddLimit = Table.ExpandTableColumn(Table.NestedJoin(AddHotel, {"Hotel"}, Averages, {"Hotel"}, "A", JoinKind.LeftOuter), "A", {"QuietLimit"}),
    AddLink = Table.ExpandTableColumn(Table.NestedJoin(AddLimit, {"StayDate", "SchoolGroup"}, CalendarRows, {"Date", "SchoolGroup"}, "C", JoinKind.LeftOuter), "C", {"LastYearNight"}),
    AddDistance = Table.AddColumn(AddLink, "LastYearSnapshot", each if [LastYearNight] = null then null else Date.AddDays([LastYearNight], - Duration.Days([StayDate] - Today)), type date),
    AddHeld = Table.ExpandTableColumn(Table.NestedJoin(AddDistance, {"LastYearSnapshot", "Hotel", "LastYearNight"}, Books, {"SnapshotDate", "Hotel", "StayDate"}, "B", JoinKind.LeftOuter), "B", {"RoomsBooked"}, {"RoomsBookedLastYear"}),
    AddFinal = Table.ExpandTableColumn(Table.NestedJoin(AddHeld, {"Hotel", "LastYearNight"}, Nights, {"Hotel", "StayDate"}, "N", JoinKind.LeftOuter), "N", {"RoomsSold"}, {"SoldLastYear"}),
    AddCan = Table.AddColumn(AddFinal, "RoomsCanSell", (Night) => Night[Rooms] - Table.RowCount(Table.SelectRows(OpenBlocks, each [Hotel] = Night[Hotel] and ([ReturnDate] > Night[StayDate] or [ReturnState] = "Late"))), Int64.Type),
    AddMatch = Table.AddColumn(AddCan, "HasMatch", each if [RoomsBookedLastYear] = null or [SoldLastYear] = null then "No" else "Yes", type text),
    AddExpected = Table.AddColumn(AddMatch, "RoomsExpected", each if [HasMatch] = "No" then null else List.Min({[RoomsCanSell], [RoomsBooked] + List.Max({0, [SoldLastYear] - [RoomsBookedLastYear]})}), Int64.Type),
    AddFree = Table.AddColumn(AddExpected, "RoomsFree", each if [RoomsExpected] = null then null else [RoomsCanSell] - [RoomsExpected], Int64.Type),
    AddQuiet = Table.AddColumn(AddFree, "IsQuiet", each if [RoomsExpected] <> null and [RoomsExpected] / [RoomsCanSell] <= [QuietLimit] then "Yes" else "No", type text),
    Ordered = Table.Buffer(Table.Sort(AddQuiet, {{"Hotel", Order.Ascending}, {"StayDate", Order.Ascending}})),
    Runs = Table.Group(Ordered, {"Hotel", "IsQuiet"}, {{"RunStart", each List.Min([StayDate]), type date}, {"RunNights", each Table.RowCount(_), Int64.Type}}, GroupKind.Local),
    QuietRuns = Table.Buffer(Table.Sort(Table.SelectRows(Runs, each [IsQuiet] = "Yes"), {{"Hotel", Order.Ascending}, {"RunNights", Order.Descending}, {"RunStart", Order.Ascending}})),
    BestRuns = Table.Buffer(Table.Distinct(QuietRuns, {"Hotel"})),
    AddRun = Table.ExpandTableColumn(Table.NestedJoin(Ordered, {"Hotel"}, BestRuns, {"Hotel"}, "R", JoinKind.LeftOuter), "R", {"RunStart", "RunNights"}),
    AddBest = Table.AddColumn(AddRun, "IsBestRun", each if [RunStart] <> null and [StayDate] >= [RunStart] and [StayDate] < Date.AddDays([RunStart], [RunNights]) then "Yes" else "No", type text),
    AddWeekStart = Table.AddColumn(AddBest, "WeekStart", each List.Max({Date.StartOfWeek([StayDate], Day.Monday), Today}), type date),
    AddWeekOrder = Table.AddColumn(AddWeekStart, "WeekOrder", each Duration.Days([WeekStart] - Today), Int64.Type),
    AddWeekText = Table.AddColumn(AddWeekOrder, "Week", each "from " & Date.ToText([WeekStart], [Format="d MMM", Culture="en-US"]), type text),
    AddNight = Table.AddColumn(AddWeekText, "Night", each [StayDate], type date),
    Kept = Table.SelectColumns(AddNight, {"Hotel", "StayDate", "Night", "SnapshotDate", "RoomsBooked", "RoomsBookedWeekAgo", "RoomsBookedLastYear", "RoomsCanSell", "RoomsExpected", "RoomsFree", "HasMatch", "IsQuiet", "IsBestRun", "WeekOrder", "Week"}),
    Result = Table.TransformColumnTypes(Kept, {{"RoomsBookedWeekAgo", Int64.Type}, {"RoomsBookedLastYear", Int64.Type}})
in
    Result""")
table("Step", "The three steps between a report and a room that is ready.", [("Step", "string", True, {"sort": "StepOrder", "key": True}), ("StepOrder", "int64", False)], """let
    Raw = #table({"Step", "StepOrder"}, {{"Wait to accept", 1}, {"Repair", 2}, {"Wait for inspection", 3}}),
    Result = Table.TransformColumnTypes(Raw, {{"Step", type text}, {"StepOrder", Int64.Type}})
in
    Result""")
table("Setting", "One row per limit, from the settings list the app also reads.", [("Key", "string", True, {"key": True}), ("SettingValue", "double", True, {"fmt": "#,0"}), ("Unit", "string", True), ("Meaning", "string", True)], """let
    Raw = ListRows("RR_Settings", {"Title", "SettingValue", "Unit", "Meaning"}),
    Named = Table.RenameColumns(Raw, {{"Title", "Key"}}),
    Result = Table.TransformColumnTypes(Named, {{"Key", type text}, {"SettingValue", type number}, {"Unit", type text}, {"Meaning", type text}}, "en-US")
in
    Result""")
GUIDE = [("Rooms, money and time", "Out of order", '"The room cannot be sold. A manager sets it, with a reason and a return date."'),
("Rooms, money and time", "Out of service", '"A small problem. The room stays in the count and can be sold if needed."'),
("Rooms, money and time", "Occupancy and revenue per room", '"Rooms sold, or room revenue, divided by every room we own. Coming nights use the rooms we can sell."'),
("Rooms, money and time", "Lost sales", '"Blocked rooms or guests turned away, whichever is smaller, times that night\'s average rate."'),
("Rooms, money and time", "Usual estimate", '"Every blocked room night times that night\'s revenue per room owned."'),
("Rooms, money and time", "Most it could be", '"Every blocked room night times that night\'s average rate."'),
("Rooms, money and time", "Report to ready", '"From the report to the supervisor\'s release. The middle value, so one long repair does not distort it."'),
("Rooms, money and time", "Target", '"Ours, not a standard. Urgent: accept in " & Text.From(Limit[UrgentAcceptMinutes]) & " minutes, fix in " & Text.From(Limit[UrgentFixMinutes] / 60) & " hours. Tonight: same day, or the next day if reported from " & Text.From(Limit[TonightCutoffHour]) & ":00. Minor: " & Text.From(Limit[MinorFixHours] / 24) & " days."'),
("Repeats, last year and coming nights", "Fixed first time", '"Released, never sent back, and no new fault of the same group in that room for " & Text.From(Limit[RepeatDays]) & " days. A repeat can itself be fixed first time."'),
("Repeats, last year and coming nights", "Repeat fault", '"Same room and same group, not always the same item, within " & Text.From(Limit[RepeatDays]) & " days of release. Planned work is left out."'),
("Repeats, last year and coming nights", "Same event", '"A holiday night is compared with the same day of that holiday last year. Ramadan and school breaks match by week, other nights by weekday. Nights with no match are left out."'),
("Repeats, last year and coming nights", "Same weekday, same date", '"Same weekday is 364 days back, same date is the calendar date. Holidays are not lined up."'),
("Repeats, last year and coming nights", "Expected occupancy", '"Bookings held now plus the bookings that came after this point last year, up to the rooms we can sell."'),
("Repeats, last year and coming nights", "Quiet night", '"Expected occupancy at least " & Text.From(Limit[QuietPoints]) & " points under that hotel\'s own 12-month average, both on rooms we can sell."'),
("Repeats, last year and coming nights", "Data", '"Synthetic. Rooms, faults and blocks come from SharePoint lists; nights, bookings and holidays from hotel system files."')]
table("Guide", "What every figure means. Limits come from the settings list.", [("Section", "string", True), ("GuideOrder", "int64", False), ("Term", "string", True, {"sort": "GuideOrder"}), ("Meaning", "string", True)], "let\n    Limit = Limits,\n    Raw = #table({\"Section\", \"GuideOrder\", \"Term\", \"Meaning\"}, {\n" + ",\n".join(f'        {{"{s}", {i}, "{a}", {m}}}' for i, (s, a, m) in enumerate(GUIDE, 1)) + "}),\n    Result = Table.TransformColumnTypes(Raw, {{\"Section\", type text}, {\"GuideOrder\", Int64.Type}, {\"Term\", type text}, {\"Meaning\", type text}})\nin\n    Result")

# ------------------------------------------------------------------ functions
FN = [("Setting", "A limit from the settings list. @param keyName the key of the setting.", "keyName : STRING", "LOOKUPVALUE ( Setting[SettingValue], Setting[Key], keyName )"),
("HotelScope", "The hotels in the selection, as text for a subtitle.", "", """IF (
    ISFILTERED ( Hotel[HotelName] ),
    CONCATENATEX ( VALUES ( Hotel[HotelName] ), Hotel[HotelName], ", ", Hotel[HotelName] ),
    "All hotels"
)"""),
("Money", "An amount in ringgit as text, no decimals. @param amount the amount.", "amount : NUMERIC", 'FORMAT ( amount, "\\R\\M#,0" )'),
("Counted", "A count with its noun, for example 1 night or 47 nights. @param amount the count. @param oneText words for one. @param manyText words for none or many.", "amount : NUMERIC, oneText : STRING, manyText : STRING", 'FORMAT ( COALESCE ( amount, 0 ), "#,0" ) & " " & IF ( amount = 1, oneText, manyText )'),
("DayText", "A date as text, for example 5 Mar 2026. @param dayValue the date.", "dayValue : DATETIME", 'FORMAT ( dayValue, "d mmm yyyy" )'),
("UpDown", "A change as words, for example up 4%. @param change the change as a share. @param pattern the number format.", "change : NUMERIC, pattern : STRING", 'IF ( change < 0, "down ", "up " ) & FORMAT ( ABS ( change ), pattern )'),
("Middle", "The middle value of a time column over released faults, planned work left out. @param timeColumn a time column of Fault.", "timeColumn : COLUMNREF", 'CALCULATE ( MEDIAN ( timeColumn ), Fault[IsTimed] = "Yes" )'),
("UrgentOnly", "A measure for urgent faults. @param amount the measure.", "amount : SCALAR EXPR", 'CALCULATE ( amount, Fault[Priority] = "Urgent" )'),
("ThisYear", "A measure for the year of the last closed night, whatever year is selected. @param amount the measure.", "amount : SCALAR EXPR", "CALCULATE ( amount, REMOVEFILTERS ( 'Date' ), 'Date'[Is This Year] = \"Yes\" )"),
("OnBasis", "A measure on the chosen last-year basis; Same event when none is chosen. @param amount the measure.", "amount : SCALAR EXPR", """VAR ChosenBasis = SELECTEDVALUE ( 'Last Year Basis'[Basis], "Same event" )
VAR Result = CALCULATE ( amount, 'Last Year Basis'[Basis] = ChosenBasis )
RETURN Result"""),
("ChangeOn", "The change in revenue per room on one named basis. @param basisName Same event, Same weekday or Same date.", "basisName : STRING", "CALCULATE ( [RevPAR Change], 'Last Year Basis'[Basis] = basisName )"),
("Highlight", "The bar colour: dark for the bar the title speaks about, light for the others. @param isMain true for the main bar.", "isMain : BOOLEAN", 'IF ( isMain, "#0047A0", "#6B93C8" )')]
W("definition/functions.tmdl", "".join(f"/// {d}\nfunction 'Local.{n}' =\n\t\t({' ' + p + ' ' if p else ' '}) =>\n{ind(b, 3)}\n\tlineageTag: {t('fn', n)}\n\n" for n, d, p, b in FN))

# ------------------------------------------------------------------ measures
RM, RM2, I0, P1, P0, SP1, SI = '"""RM""#,0"', '"""RM""#,0.00"', "#,0", "0.0%", "0%", "+0.0%;-0.0%;0.0%", "+#,0;-#,0;0"
HR, MIN = '0.0 "h"  ', '0 "min"  '
HR, MIN = '0.0\\ \\h', '0\\ \\m\\i\\n'
D3 = "d mmm yyyy"
M = [  # folder, name, format, description, dax
("Rooms", "Rooms", I0, "Rooms owned by the hotels in the selection.", "SUM ( Hotel[Rooms] )"),
("Rooms", "Out-of-order Nights", I0, "Room nights that could not be sold because the room was out of order.", "SUM ( 'Room Night'[RoomsOutOfOrder] )"),
("Rooms", "Rooms Owned Nights", I0, "Room nights owned: every room, every closed night.", "SUM ( 'Room Night'[RoomsOwned] )"),
("Rooms", "Rooms Sold", I0, "Room nights sold.", "SUM ( 'Room Night'[RoomsSold] )"),
("Rooms", "Room Revenue", RM, "Room revenue of closed nights.", "SUM ( 'Room Night'[RoomRevenue] )"),
("Rooms", "Out-of-order Share", P1, "Out-of-order room nights as a share of room nights owned.", "DIVIDE ( [Out-of-order Nights], [Rooms Owned Nights] )"),
("Rooms", "Occupancy", P1, "Room nights sold as a share of every room night owned.", "DIVIDE ( [Rooms Sold], [Rooms Owned Nights] )"),
("Rooms", "Occupancy Of Rooms We Could Sell", P1, "Room nights sold as a share of the room nights that could be sold: owned, less out of order.", "DIVIDE ( [Rooms Sold], [Rooms Owned Nights] - [Out-of-order Nights] )"),
("Rooms", "Average Rate", RM2, "Room revenue per room night sold.", "DIVIDE ( [Room Revenue], [Rooms Sold] )"),
("Rooms", "RevPAR", RM2, "Room revenue per room night owned.", "DIVIDE ( [Room Revenue], [Rooms Owned Nights] )"),
("Rooms", "Occupancy This Year", P1, "Occupancy in the year of the last closed night, to date.", "Local.ThisYear ( [Occupancy] )"),
("Rooms", "Occupancy Of Rooms We Could Sell This Year", P1, "Occupancy on rooms that could be sold, this year to date.", "Local.ThisYear ( [Occupancy Of Rooms We Could Sell] )"),
("Rooms", "RevPAR This Year", RM, "Room revenue per room night owned, this year to date.", "Local.ThisYear ( [RevPAR] )"),
("Cost", "Lost Sales", RM, "Sales lost because a room was out of order on a night the hotel turned guests away: out-of-order rooms or guests turned away, whichever is smaller, times that night's average rate.", "SUM ( 'Room Night'[LostSales] )"),
("Cost", "Expected Loss", RM, "The usual estimate: every out-of-order room night times that night's revenue per room owned.", "SUM ( 'Room Night'[ExpectedLoss] )"),
("Cost", "Highest Loss", RM, "The most it could be: every out-of-order room night times that night's average rate.", "SUM ( 'Room Night'[HighestLoss] )"),
("Cost", "Lost Room Nights", I0, "Out-of-order room nights on which a guest was turned away.", "SUM ( 'Room Night'[LostRooms] )"),
("Cost", "Nights With Lost Sales", I0, "Hotel nights on which an out-of-order room cost a sale.", "CALCULATE ( COUNTROWS ( 'Room Night' ), 'Room Night'[LostRooms] > 0 )"),
("Cost", "Full Nights", I0, "Hotel nights on which guests were turned away.", "CALCULATE ( COUNTROWS ( 'Room Night' ), 'Room Night'[GuestsTurnedAway] > 0 )"),
("Cost", "Guests Turned Away", I0, "Room requests refused because the hotel was full.", "SUM ( 'Room Night'[GuestsTurnedAway] )"),
("Cost", "Lost Sales By Reason", RM, "Lost sales shared equally between the rooms out of order that night. Adds up to Lost Sales.", "SUM ( 'Block Night'[LostSales] )"),
("Cost", "Lost Sales From Planned Work", RM, "Lost sales on rooms closed for planned work.", "CALCULATE ( [Lost Sales By Reason], 'Block Night'[WorkType] = \"Planned work\" )"),
("Time", "Faults", I0, "Faults reported, planned work included.", "COUNTROWS ( Fault )"),
("Time", "Open Faults", I0, "Faults not yet released.", "COALESCE ( CALCULATE ( [Faults], Fault[IsOpen] = \"Yes\" ), 0 )"),
("Time", "Report To Ready Hours", HR, "Middle time from the report to the supervisor's release, planned work left out.", "Local.Middle ( Fault[HoursToReady] )"),
("Time", "Hours To Accept", HR, "Middle time from the report until a technician accepts.", "Local.Middle ( Fault[HoursToAccept] )"),
("Time", "Minutes To Accept", MIN, "Middle time from the report until a technician accepts, in minutes.", "Local.Middle ( Fault[MinutesToAccept] )"),
("Time", "Hours To Fix", HR, "Middle time from acceptance until the fault is fixed.", "Local.Middle ( Fault[HoursToFix] )"),
("Time", "Hours To Inspect", HR, "Middle time from fixed until the supervisor releases the room.", "Local.Middle ( Fault[HoursToInspect] )"),
("Time", "Step Hours", HR, "Middle time of the step shown: wait to accept, repair, or wait for inspection.", """
SWITCH (
    SELECTEDVALUE ( Step[Step] ),
    "Wait to accept", [Hours To Accept],
    "Repair", [Hours To Fix],
    "Wait for inspection", [Hours To Inspect]
)"""),
("Time", "Fixed Faults With A Target", I0, "Fixed faults that have a target: planned work left out.", "CALCULATE ( [Faults], NOT ISBLANK ( Fault[MetTarget] ) )"),
("Time", "On Target", P0, "Fixed faults that met our own target, as a share of fixed faults with a target.", "DIVIDE ( CALCULATE ( [Faults], Fault[MetTarget] = \"Yes\" ), [Fixed Faults With A Target] )"),
("Repeats", "Unplanned Faults", I0, "Faults reported, planned work left out.", "CALCULATE ( [Faults], Fault[IsPlanned] = \"No\" )"),
("Repeats", "Repeat Faults", I0, "Faults in the same room and fault group within the repeat window after an earlier one was released.", "CALCULATE ( [Faults], Fault[IsRepeat] = \"Yes\" )"),
("Repeats", "Repeat Share", P0, "Repeat faults as a share of faults, planned work left out.", "DIVIDE ( [Repeat Faults], [Unplanned Faults] )"),
("Repeats", "Judged Faults", I0, "Faults released long enough ago to know whether they came back.", "CALCULATE ( [Faults], Fault[IsJudged] = \"Yes\" )"),
("Repeats", "Fixed First Time", P0, "Judged faults never sent back and not repeated, as a share of judged faults.", "DIVIDE ( CALCULATE ( [Faults], Fault[IsFirstTimeFix] = \"Yes\" ), [Judged Faults] )"),
("Repeats", "Air Conditioning Repeat Share", P0, "Repeat share of air conditioning faults.", "CALCULATE ( [Repeat Share], Fault[FaultGroup] = \"Air conditioning\" )"),
("Repeats", "Air Conditioning Faults", I0, "Air conditioning faults, planned work left out.", "CALCULATE ( [Unplanned Faults], Fault[FaultGroup] = \"Air conditioning\" )"),
("Repeats", "Room Repeat Rank", "0", "Place of the room by repeat faults, then by faults, then by room number.", """
VAR Result =
    IF (
        NOT ISBLANK ( [Unplanned Faults] ),
        RANK (
            SKIP,
            ALLSELECTED ( Room[Room], Room[RoomHotel], Room[RenovatedYear] ),
            ORDERBY ( [Repeat Faults], DESC, [Unplanned Faults], DESC, Room[Room], ASC )
        )
    )
RETURN
    Result"""),
("Last year", "Matched Nights", I0, "Hotel nights that have a night to compare with last year, on the chosen basis.", "Local.OnBasis ( COUNTROWS ( 'Last Year Match' ) )"),
("Last year", "Different Last Year Nights", I0, "Different nights of last year behind the matches: one night can stand in for more than one.", "Local.OnBasis ( DISTINCTCOUNT ( 'Last Year Match'[LastYearKey] ) )"),
("Last year", "RevPAR Matched", RM2, "Room revenue per room owned on nights that have a match.", "Local.OnBasis ( DIVIDE ( SUM ( 'Last Year Match'[RoomRevenue] ), SUM ( 'Last Year Match'[RoomsOwned] ) ) )"),
("Last year", "RevPAR Last Year", RM2, "Room revenue per room owned on the matching nights last year.", "Local.OnBasis ( DIVIDE ( SUM ( 'Last Year Match'[LastYearRevenue] ), SUM ( 'Last Year Match'[LastYearRooms] ) ) )"),
("Last year", "RevPAR Change", SP1, "Change in room revenue per room owned against the matching nights last year.", "DIVIDE ( [RevPAR Matched] - [RevPAR Last Year], [RevPAR Last Year] )"),
("Last year", "Change Same Event", SP1, "Change against last year with holidays lined up.", "Local.ChangeOn ( \"Same event\" )"),
("Last year", "Change Same Weekday", SP1, "Change against the same weekday last year.", "Local.ChangeOn ( \"Same weekday\" )"),
("Last year", "Change Same Date", SP1, "Change against the same date last year.", "Local.ChangeOn ( \"Same date\" )"),
("Last year", "Change This Year", SP1, "Change against last year with holidays lined up, this year to date.", "Local.ThisYear ( [Change Same Event] )"),
("Last year", "First Night", D3, "First matched night in the selection.", "Local.OnBasis ( MIN ( 'Last Year Match'[StayDate] ) )"),
("Last year", "First Night Last Year", D3, "The matching night last year of the first night.", "Local.OnBasis ( MIN ( 'Last Year Match'[LastYearNight] ) )"),
("Last year", "Days Apart", I0, "Days between the first night and its match last year.", "DATEDIFF ( [First Night Last Year], [First Night], DAY )"),
("Coming nights", "As Of Date", D3, "The day the bookings were read: the latest snapshot in the hotel file.", "CALCULATE ( MAX ( 'Coming Night'[SnapshotDate] ), REMOVEFILTERS () )"),
("Coming nights", "Last Coming Night", D3, "The last night with bookings on file.", "MAX ( 'Coming Night'[StayDate] )"),
("Coming nights", "Rooms Booked", I0, "Room nights booked for coming nights, as held today.", "SUM ( 'Coming Night'[RoomsBooked] )"),
("Coming nights", "Rooms Booked Last Year", I0, "Room nights that were booked at the same distance before the matching nights last year.", "SUM ( 'Coming Night'[RoomsBookedLastYear] )"),
("Coming nights", "Pickup 7 Days", SI, "Room nights added in the last 7 days, for the same nights.", "CALCULATE ( [Rooms Booked] - SUM ( 'Coming Night'[RoomsBookedWeekAgo] ), NOT ISBLANK ( 'Coming Night'[RoomsBookedWeekAgo] ) )"),
("Coming nights", "Rooms We Can Sell", I0, "Room nights that can be sold: owned, less open out-of-order blocks.", "SUM ( 'Coming Night'[RoomsCanSell] )"),
("Coming nights", "Pace", SI, "Room nights booked now, less those booked at the same distance last year.", "CALCULATE ( [Rooms Booked] - [Rooms Booked Last Year], 'Coming Night'[HasMatch] = \"Yes\" )"),
("Coming nights", "Expected Occupancy", P0, "Bookings now plus the later bookings of last year, as a share of the rooms we can sell.", "DIVIDE ( SUM ( 'Coming Night'[RoomsExpected] ), CALCULATE ( [Rooms We Can Sell], 'Coming Night'[HasMatch] = \"Yes\" ) )"),
("Coming nights", "Expected Occupancy Points", "0", "Expected occupancy in percent, without the sign, for narrow cells.", "[Expected Occupancy] * 100"),
("Coming nights", "Quiet Nights", I0, "Hotel nights with expected occupancy well under the hotel's own 12-month average.", "COALESCE ( CALCULATE ( COUNTROWS ( 'Coming Night' ), 'Coming Night'[IsQuiet] = \"Yes\" ), 0 )"),
("Coming nights", "Nights Without A Match", I0, "Coming hotel nights with no fair night last year.", "COALESCE ( CALCULATE ( COUNTROWS ( 'Coming Night' ), 'Coming Night'[HasMatch] = \"No\" ), 0 )"),
("Coming nights", "Quiet Run Nights", I0, "Nights in the longest run of quiet nights.", "CALCULATE ( COUNTROWS ( 'Coming Night' ), 'Coming Night'[IsBestRun] = \"Yes\" )"),
("Coming nights", "Quiet Run Starts", "d mmm", "First night of the longest quiet run.", "CALCULATE ( MIN ( 'Coming Night'[StayDate] ), 'Coming Night'[IsBestRun] = \"Yes\" )"),
("Coming nights", "Quiet Run Ends", "d mmm", "Last night of the longest quiet run.", "CALCULATE ( MAX ( 'Coming Night'[StayDate] ), 'Coming Night'[IsBestRun] = \"Yes\" )"),
("Coming nights", "Quiet Run Occupancy", P0, "Expected occupancy over the longest quiet run.", "CALCULATE ( [Expected Occupancy], 'Coming Night'[IsBestRun] = \"Yes\" )"),
("Coming nights", "Quiet Run Rooms Free", I0, "Rooms expected to stay free on every night of the longest quiet run.", "CALCULATE ( MIN ( 'Coming Night'[RoomsFree] ), 'Coming Night'[IsBestRun] = \"Yes\" )"),
("Blocks", "Blocks", I0, "Blocks in the selection, open or closed. A room can be blocked more than once.", "COUNTROWS ( Block )"),
("Blocks", "Rooms Blocked Now", I0, "Rooms with an open block, out of order or out of service.", "COALESCE ( CALCULATE ( [Blocks], Block[IsOpen] = \"Yes\" ), 0 )"),
("Blocks", "Out Of Order Now", I0, "Rooms out of order now.", "CALCULATE ( [Rooms Blocked Now], Block[BlockType] = \"Out of order\" )"),
("Blocks", "Blocks Past Return Date", I0, "Open blocks whose return date is before today.", "CALCULATE ( [Rooms Blocked Now], Block[ReturnState] = \"Late\" )"),
# titles
("Titles", "Overview Title", None, "Page title: lost sales and what caused most of it.", """
VAR LostAmount = [Lost Sales]
VAR PlannedAmount = [Lost Sales From Planned Work]
VAR MainCause = IF ( PlannedAmount > LostAmount - PlannedAmount, "planned work", "breakdowns" )
VAR Result =
    IF (
        LostAmount > 0,
        "Blocked rooms cost " & Local.Money ( LostAmount ) & ". Most of it was " & MainCause & " on full nights",
        "No sales were lost to blocked rooms"
    )
RETURN
    Result"""),
("Titles", "Overview Subtitle", None, "Page subtitle: hotels, closed nights and the day of the bookings.", """
Local.HotelScope () & ", " & Local.DayText ( MIN ( 'Room Night'[StayDate] ) ) & " to " & Local.DayText ( MAX ( 'Room Night'[StayDate] ) )
    & ", with bookings held on " & Local.DayText ( [As Of Date] )"""),
("Titles", "Blocks Title", None, "Table title: how many blocked rooms are late.", """
IF (
    [Rooms Blocked Now] > 0,
    [Blocks Past Return Date] & " of " & Local.Counted ( [Rooms Blocked Now], "blocked room", "blocked rooms" ) & IF ( [Blocks Past Return Date] = 1, " is", " are" ) & " past the return date",
    "No rooms are blocked now"
)"""),
("Titles", "Steps Title", None, "Chart title: the hotel that waits longest for inspection of urgent faults.", """
VAR HotelWaits = ADDCOLUMNS ( VALUES ( Hotel[HotelName] ), "@Wait", Local.UrgentOnly ( [Hours To Inspect] ), "@Fix", Local.UrgentOnly ( [Hours To Fix] ) )
VAR SlowHotel = TOPN ( 1, HotelWaits, [@Wait], DESC, Hotel[HotelName], ASC )
VAR Result =
    MAXX ( SlowHotel, Hotel[HotelName] ) & " repairs in " & FORMAT ( MAXX ( SlowHotel, [@Fix] ), "0.0" ) & " hours, then waits "
        & FORMAT ( MAXX ( SlowHotel, [@Wait] ), "0.0" ) & " for inspection"
RETURN
    Result"""),
("Titles", "Quiet Title", None, "Title: quiet hotel nights left and the last night on file.", """
Local.Counted ( [Quiet Nights], "quiet hotel night is", "quiet hotel nights are" ) & " left for planned work before " & FORMAT ( [Last Coming Night], "d mmmm" )"""),
("Titles", "Cost Title", None, "Page title: lost sales and the number of nights, for the selection.", """
VAR LostAmount = [Lost Sales]
VAR Result =
    IF (
        LostAmount > 0,
        "Blocked rooms cost " & Local.Money ( LostAmount ) & " in lost sales, on " & Local.Counted ( [Nights With Lost Sales], "night", "nights" ) & " when a hotel was full",
        "No sales were lost to blocked rooms in this selection"
    )
RETURN
    Result"""),
("Titles", "Cost Subtitle", None, "Page subtitle: hotels and nights in the selection.", """
Local.HotelScope () & ", " & Local.DayText ( MIN ( 'Room Night'[StayDate] ) ) & " to " & Local.DayText ( MAX ( 'Room Night'[StayDate] ) )
    & ". The usual estimate counts every blocked night, even when other rooms stood empty.\""""),
("Titles", "Reason Title", None, "Chart title: share of lost sales on rooms closed for planned work.", """
VAR LostAmount = [Lost Sales By Reason]
VAR PlannedAmount = [Lost Sales From Planned Work]
VAR Result =
    SWITCH (
        TRUE (),
        LostAmount = 0, "No sales were lost to blocked rooms",
        PlannedAmount = 0, "None of the lost sales came from planned work",
        "Planned work caused " & FORMAT ( DIVIDE ( PlannedAmount, LostAmount ), "0%" ) & " of the lost sales"
    )
RETURN
    Result"""),
("Titles", "Reason Subtitle", None, "Chart subtitle: lost sales on nights after the return date given when the room was blocked.", """
VAR LateAmount = CALCULATE ( [Lost Sales By Reason], 'Block Night'[PastReturnDate] = "Yes" )
VAR Result = IF ( LateAmount > 0, Local.Money ( LateAmount ) & " was lost after the promised return date", "Nothing was lost after the promised return date" )
RETURN
    Result"""),
("Titles", "Month Title", None, "Chart title: the month with the highest lost sales.", """
VAR MonthSales = ADDCOLUMNS ( VALUES ( 'Date'[Month No] ), "@Sales", [Lost Sales], "@FirstDay", CALCULATE ( MIN ( 'Date'[Date] ) ) )
VAR TopMonth = TOPN ( 1, MonthSales, [@Sales], DESC, 'Date'[Month No], ASC )
VAR TopSales = MAXX ( TopMonth, [@Sales] )
VAR Result = IF ( TopSales > 0, FORMAT ( MAXX ( TopMonth, [@FirstDay] ), "mmmm yyyy" ) & " cost the most, " & Local.Money ( TopSales ), "No month lost sales" )
RETURN
    Result"""),
("Titles", "Ready Title", None, "Page title: repair time and total time of an urgent fault.", """
"An urgent fault is repaired in " & FORMAT ( Local.UrgentOnly ( [Hours To Fix] ), "0.0" ) & " hours and the room is ready after "
    & FORMAT ( Local.UrgentOnly ( [Report To Ready Hours] ), "0.0" )"""),
("Titles", "Fault Subtitle", None, "Page subtitle: hotels and report dates in the selection.", """
Local.HotelScope () & ", faults reported " & Local.DayText ( MIN ( Fault[ReportedDate] ) ) & " to " & Local.DayText ( MAX ( Fault[ReportedDate] ) ) & ", planned work left out\""""),
("Titles", "Target Title", None, "Chart title: share of urgent faults that miss the target.", """
FORMAT ( 1 - Local.UrgentOnly ( [On Target] ), "0%" ) & " of urgent faults miss the target\""""),
("Titles", "Wait Hour Title", None, "Chart title: the hour from which most repairs wait for inspection until the next day.", """
VAR HourWaits =
    ADDCOLUMNS (
        VALUES ( Fault[FixedHourNo] ),
        "@NextDay", CALCULATE ( [Faults], Fault[IsTimed] = "Yes", Fault[InspectedNextDay] = "Yes" ),
        "@SameDay", CALCULATE ( [Faults], Fault[IsTimed] = "Yes", Fault[InspectedNextDay] = "No" )
    )
VAR LastSameDayHour = MAXX ( FILTER ( HourWaits, [@SameDay] >= [@NextDay] ), Fault[FixedHourNo] )
VAR FirstLateHour = MINX ( FILTER ( HourWaits, Fault[FixedHourNo] > LastSameDayHour && [@NextDay] > 0 ), Fault[FixedHourNo] )
VAR Result =
    IF (
        ISBLANK ( FirstLateHour ),
        "Most repairs are inspected on the same day",
        "Repairs that end at " & FirstLateHour & ":00 or later mostly wait until the next day"
    )
RETURN
    Result"""),
("Titles", "Open Title", None, "Table title: faults open now.", """
Local.Counted ( [Open Faults], "fault is", "faults are" ) & " open now\""""),
("Titles", "Repeat Title", None, "Page title: one fault in how many comes back.", """
VAR ShareBack = [Repeat Share]
VAR Result =
    IF (
        ShareBack > 0,
        "One fault in " & FORMAT ( DIVIDE ( 1, ShareBack ), "0" ) & " comes back within " & Local.Setting ( "RepeatDays" ) & " days",
        "No fault came back in this selection"
    )
RETURN
    Result"""),
("Titles", "Group Title", None, "Chart title: the fault group that comes back most.", """
VAR GroupShares = ADDCOLUMNS ( VALUES ( Fault[FaultGroup] ), "@Share", [Repeat Share] )
VAR TopGroup = TOPN ( 1, GroupShares, [@Share], DESC, Fault[FaultGroup], ASC )
VAR Result = MAXX ( TopGroup, Fault[FaultGroup] ) & " comes back most, " & FORMAT ( MAXX ( TopGroup, [@Share] ), "0%" ) & " within " & Local.Setting ( "RepeatDays" ) & " days"
RETURN
    Result"""),
("Titles", "Floor Title", None, "Chart title: repeat share of air conditioning on the floors renovated longest ago, Kuala Lumpur.", """
VAR HotelRooms = CALCULATETABLE ( Room, Room[RoomHotel] = "Kuala Lumpur" )
VAR OldestYear = MINX ( HotelRooms, Room[RenovatedYear] )
VAR OldRooms = FILTER ( HotelRooms, Room[RenovatedYear] = OldestYear )
VAR OldShare = CALCULATE ( [Air Conditioning Repeat Share], OldRooms )
VAR Result =
    "Kuala Lumpur floors " & MINX ( OldRooms, Room[Floor] ) & " to " & MAXX ( OldRooms, Room[Floor] ) & ", renovated longest ago, repeat "
        & FORMAT ( OldShare, "0%" ) & " of the time"
RETURN
    Result"""),
("Titles", "Last Year Title", None, "Page title: the change against last year on the chosen basis.", """
IF (
    ISBLANK ( [RevPAR Change] ),
    "No night in this selection has a match last year",
    "Revenue per room is " & Local.UpDown ( [RevPAR Change], "0.0%" ) & " " & Local.OnBasis ( SELECTEDVALUE ( 'Last Year Basis'[BasisText] ) )
)"""),
("Titles", "Last Year Subtitle", None, "Page subtitle: hotels, nights and how many have a match.", """
Local.HotelScope () & ", " & Local.DayText ( MIN ( 'Room Night'[StayDate] ) ) & " to " & Local.DayText ( MAX ( 'Room Night'[StayDate] ) ) & ". "
    & FORMAT ( [Matched Nights], "#,0" ) & " of " & FORMAT ( COUNTROWS ( 'Room Night' ), "#,0" ) & " hotel nights have a match the year before\""""),
("Titles", "Last Year Month Title", None, "Chart title: the month where the calendar date misleads most.", """
VAR MonthChanges = ADDCOLUMNS ( VALUES ( 'Date'[Month No] ), "@Event", [Change Same Event], "@Date", [Change Same Date], "@FirstDay", CALCULATE ( MIN ( 'Date'[Date] ) ) )
VAR WideMonth = TOPN ( 1, MonthChanges, ABS ( [@Date] - [@Event] ), DESC, 'Date'[Month No], ASC )
VAR Result =
    FORMAT ( MAXX ( WideMonth, [@FirstDay] ), "mmmm" ) & " is " & Local.UpDown ( MAXX ( WideMonth, [@Date] ), "0%" ) & " by date, but "
        & Local.UpDown ( MAXX ( WideMonth, [@Event] ), "0%" ) & " once holidays are lined up"
RETURN
    Result"""),
("Titles", "Last Year Month Subtitle", None, "Chart subtitle: the month with the weakest match, by different nights behind it.", """
VAR MonthMatches =
    ADDCOLUMNS (
        VALUES ( 'Date'[Month No] ),
        "@Matched", CALCULATE ( [Matched Nights], 'Last Year Basis'[Basis] = "Same event" ),
        "@Different", CALCULATE ( [Different Last Year Nights], 'Last Year Basis'[Basis] = "Same event" ),
        "@FirstDay", CALCULATE ( MIN ( 'Date'[Date] ) )
    )
VAR WeakMonth = TOPN ( 1, FILTER ( MonthMatches, [@Matched] > 0 ), DIVIDE ( [@Different], [@Matched] ), ASC, 'Date'[Month No], ASC )
VAR Result =
    "Change in revenue per room owned, by month. " & FORMAT ( MAXX ( WeakMonth, [@FirstDay] ), "mmmm" ) & " has the weakest match: "
        & MAXX ( WeakMonth, [@Different] ) & " different nights stand in for " & MAXX ( WeakMonth, [@Matched] )
RETURN
    Result"""),
("Titles", "Ahead Subtitle", None, "Page subtitle: hotels, the day of the bookings and the last night.", """
Local.HotelScope () & ", bookings held on " & Local.DayText ( [As Of Date] ) & " for nights to " & Local.DayText ( [Last Coming Night] )"""),
("Titles", "Run Title", None, "Chart title: the hotels with the longest run of quiet nights.", """
VAR HotelRuns = ADDCOLUMNS ( VALUES ( Hotel[HotelName] ), "@Nights", [Quiet Run Nights] )
VAR LongestRun = MAXX ( HotelRuns, [@Nights] )
VAR LongestHotels = FILTER ( HotelRuns, [@Nights] = LongestRun )
VAR HotelText = CONCATENATEX ( LongestHotels, Hotel[HotelName], ", ", Hotel[HotelName] )
VAR Result =
    IF (
        LongestRun > 0,
        "Longest quiet run: " & Local.Counted ( LongestRun, "night", "nights" ) & ", in " & HotelText,
        "No quiet nights in this selection"
    )
RETURN
    Result"""),
# colours
("Colours", "Step Colour", None, "Bar colour: the wait for inspection is the main bar.", 'Local.Highlight ( SELECTEDVALUE ( Step[Step] ) = "Wait for inspection" )'),
("Colours", "Group Colour", None, "Bar colour: the fault group with the highest repeat share is the main bar.", "Local.Highlight ( [Repeat Share] = MAXX ( ALLSELECTED ( Fault[FaultGroup] ), [Repeat Share] ) )"),
("Colours", "Hour Colour", None, "Bar colour: hours after which most repairs wait until the next day.", """
Local.Highlight (
    CALCULATE ( [Faults], Fault[IsTimed] = "Yes", Fault[InspectedNextDay] = "Yes" ) > CALCULATE ( [Faults], Fault[IsTimed] = "Yes", Fault[InspectedNextDay] = "No" )
)"""),
("Colours", "Floor Colour", None, "Bar colour: the floors renovated longest ago are the main bars.", """
VAR OldestYear = CALCULATE ( MIN ( Room[RenovatedYear] ), ALLSELECTED ( Room ) )
VAR Result = Local.Highlight ( MIN ( Room[RenovatedYear] ) = OldestYear )
RETURN
    Result"""),
("Colours", "Night Fill", None, "Cell colour: dark for a quiet night, pale for the others.", "IF ( [Quiet Nights] > 0, \"#0047A0\", \"#EAF0F8\" )"),
("Colours", "Night Text", None, "Text colour that reads on the cell colour.", "IF ( [Quiet Nights] > 0, \"#FFFFFF\", \"#1A1A18\" )")]
def meas():
    o = f"/// All measures of the report, in folders.\ntable _Measures\n\tlineageTag: {t('_Measures')}\n\n"
    for f, n, fs, d, x in M:
        o += f"\t/// {d}\n\tmeasure {q(n)} =" + (f"\n{ind(x, 3)}\n" if "\n" in x else f" {x}\n") + (f"\t\tformatString: {fs}\n" if fs else "") + ("\t\tisHidden\n" if f == "Colours" else "") + f"\t\tdisplayFolder: {f}\n\t\tlineageTag: {t('m', n)}\n" + ("" if fs else '\n\t\tannotation BestPracticeAnalyzer_IgnoreRules = {"RuleIDs":["PROVIDE_FORMAT_STRING_FOR_MEASURES"]}\n') + "\n"
    return o + f"\tcolumn Blank\n\t\tdataType: string\n\t\tisHidden\n\t\tlineageTag: {t('_Measures', 'Blank')}\n\t\tsummarizeBy: none\n\t\tsourceColumn: Blank\n\n\t\tannotation SummarizationSetBy = Automatic\n\n\tpartition _Measures = m\n\t\tmode: import\n\t\tsource =\n{ind('let' + chr(10) + '    Result = #table(type table [Blank = text], {})' + chr(10) + 'in' + chr(10) + '    Result', 4)}\n\n\tannotation PBI_ResultType = Table\n\n"
W("definition/tables/_Measures.tmdl", meas()); TABLES.append("_Measures")
REL = [("Room Night.Hotel", "Hotel.Hotel"), ("Room Night.StayDate", "Date.Date"), ("Block Night.Hotel", "Hotel.Hotel"), ("Block Night.StayDate", "Date.Date"), ("Fault.Hotel", "Hotel.Hotel"), ("Fault.ReportedDate", "Date.Date"), ("Fault.Room", "Room.Room"), ("Block.Hotel", "Hotel.Hotel"), ("Block.FromDate", "Date.Date"), ("Block.Room", "Room.Room"), ("Last Year Match.Hotel", "Hotel.Hotel"), ("Last Year Match.StayDate", "Date.Date"), ("Last Year Match.Basis", "Last Year Basis.Basis"), ("Coming Night.Hotel", "Hotel.Hotel"), ("Coming Night.StayDate", "Date.Date")]
qq = lambda s: ".".join(q(x) for x in s.split("."))
W("definition/relationships.tmdl", "".join(f"relationship {t('rel', a, b)}\n\tfromColumn: {qq(a)}\n\ttoColumn: {qq(b)}\n\n" for a, b in REL))
W("definition/database.tmdl", "database\n\tcompatibilityLevel: 1702\n\n")
order = [n for n, *_ in EX] + TABLES
W("definition/model.tmdl", "model Model\n\tculture: en-MY\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tdiscourageImplicitMeasures\n\tsourceQueryCulture: en-MY\n\tdataAccessOptions\n\t\tlegacyRedirects\n\t\treturnErrorValuesAsNull\n\nannotation PBI_QueryOrder = " + json.dumps(order, separators=(",", ":")) + "\n\nannotation __PBI_TimeIntelligenceEnabled = 0\n\nannotation PBI_ProTooling = [\"DevMode\"]\n\n" + "".join(f"ref table {q(x)}\n" for x in TABLES) + "\n")
def J(p, o):
    p = os.path.join(O, S, p); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh: json.dump(o, fh, indent=2)
J("definition.pbism", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json", "version": "4.2", "settings": {"qnaEnabled": False}})
J(".platform", {"$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json", "metadata": {"type": "SemanticModel", "displayName": N}, "config": {"version": "2.0", "logicalId": t("SemanticModel")}})
print(len(TABLES), "tables", len(M), "measures", len(FN), "functions", len(REL), "relationships", len(EX), "expressions")
