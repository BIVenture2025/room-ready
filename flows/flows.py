#!/usr/bin/env python3
"""flows in the solution RoomReady, as Dataverse workflow rows. Runs on Windows with your own `az login`. Safe to run again.
Set CONN (your three connection ids) and VARS (site address, app link) first.
  RR Save photo     the app sends a file and an item id: the file becomes an attachment of the fault
  RR Urgent alert   a new Urgent fault: Teams message to the hotel's technicians; not accepted after EscalateMinutes: one to the duty manager
  RR Late rooms     daily 08:00: one email per hotel with rooms past their return date; none when there are none
  RR Block check    a block added or changed by someone who is not a duty manager or chief engineer: Review = Yes, and the manager is told
Usage: flows.py [--lint]   (--lint builds and checks only)"""
import json, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(H, "..", "solution"), os.path.join(H, "..", "kit")]
import flow_kit as fk  # noqa: E402
SOL, SP, OL, TM = "RoomReady", "shared_sharepointonline", "shared_office365", "shared_teams"
CONN = {SP: ("tsr_sharepointonline", "RR SharePoint", "<your-sharepoint-connection-id>"), OL: ("tsr_office365", "RR Outlook", "<your-outlook-connection-id>"), TM: ("tsr_teams", "RR Teams", "<your-teams-connection-id>")}
SITE, APP = "RR Site URL (tsr_RRSiteUrl)", "RR App link (tsr_RRAppLink)"
VARS = {"tsr_RRSiteUrl": ("RR Site URL", "https://<yourtenant>.sharepoint.com/sites/RoomReady", "The SharePoint site that holds the RR_ lists."),
        "tsr_RRAppLink": ("RR App link", "https://apps.powerapps.com/play/e/Default-<your-tenant-id>/a/<your-app-id>", "The web link of the Room Ready app, used in messages.")}
S = lambda *n: {x: ["Succeeded"] for x in n}
TZ = "'Singapore Standard Time'"
def act(op, conn, par, after): return {"runAfter": after, "type": "OpenApiConnection", "inputs": {"host": {"apiId": "/providers/Microsoft.PowerApps/apis/" + conn, "connectionName": conn, "operationId": op}, "parameters": par, "authentication": "@parameters('$authentication')"}}
def sp(op, table, par, after): return act(op, SP, {"dataset": f"@parameters('{SITE}')", "table": table, **par}, after)
def get(table, flt, after, top=1, **kw): return sp("GetItems", table, {"$filter": flt, "$top": top, **kw}, after)
def teams(to, html, after): return act("PostMessageToConversation", TM, {"poster": "Flow bot", "location": "Chat with Flow bot", "body/recipient": to, "body/messageBody": html}, after)
def log(kind, ref, hotel, room, detail, after): return sp("PostItem", "RR_StatusLog", {"item/Title": kind, "item/RefID": ref, "item/Hotel": hotel, "item/Room": room, "item/Detail": detail, "item/LoggedAt": "@utcNow()"}, after)
def doc(trig, acts, conns): 
    d = fk.definition(trig, list(acts.items()), params=[SITE, APP], conns=conns, prefix="tsr")
    return d
def T(c): return f"triggerBody()?['{c}']"
F1 = lambda a, c: f"first(outputs('{a}')?['body/value'])?['{c}']"
def save_photo():
    t = fk.trigger_powerapp_v2([("file", "file"), ("number", "number")]); s = t["manual"]["inputs"]["schema"]["properties"]; s["file"]["title"] = "Photo"; s["number"]["title"] = "ItemId"
    a = {"Add_attachment": sp("CreateAttachment", "RR_Faults", {"itemId": "@triggerBody()['number']", "displayName": "@triggerBody()['file']['name']", "body": "@triggerBody()['file']['contentBytes']"}, {}),
         "Respond": {"runAfter": S("Add_attachment"), "type": "Response", "kind": "PowerApp", "inputs": {"statusCode": 200, "body": {"saved": "Yes"}, "schema": {"type": "object", "properties": {"saved": {"title": "saved", "type": "string", "x-ms-dynamically-added": True}}}}}}
    return doc(t, a, [SP])
def urgent():
    t = fk.trigger_sp_item_created(SITE, "x"); k = next(iter(t)); t[k]["inputs"]["parameters"]["table"] = "RR_Faults"; t[k]["conditions"] = [{"expression": "@equals(triggerBody()?['Priority'],'Urgent')"}]
    ref = f"F-@{{formatNumber({T('ID')},'00000')}}"; head = f"<p><b>Urgent: @{{{T('FaultItem')}}}</b><br>Room @{{{T('Room')}}}, fault {ref}, reported by @{{{T('ReportedBy')}}} at @{{formatDateTime(convertFromUtc({T('ReportedAt')},{TZ}),'HH:mm')}}.</p>"; link = f"<p><a href=\"@{{parameters('{APP}')}}\">Open Room Ready</a></p>"
    a = {"Hotel": get("RR_Hotels", f"Title eq '@{{{T('Hotel')}}}'", {}), "Wait_setting": get("RR_Settings", "Title eq 'EscalateMinutes'", {}),
         "Tell_technicians": teams(f"@{F1('Hotel', 'TechnicianMail')}", head + "<p>Accept it within 15 minutes.</p>".replace("15", "@{int(" + F1("Accept_setting", "SettingValue") + ")}") + link, S("Hotel", "Accept_setting")),
         "Accept_setting": get("RR_Settings", "Title eq 'UrgentAcceptMinutes'", {}),
         "Log_technicians": log("Urgent alert", ref, f"@{T('Hotel')}", f"@{T('Room')}", f"Teams message to the technicians: @{{{F1('Hotel', 'TechnicianMail')}}}", S("Tell_technicians")),
         "Wait_for_accept": {"runAfter": S("Log_technicians", "Wait_setting"), "type": "Wait", "inputs": {"interval": {"count": f"@int({F1('Wait_setting', 'SettingValue')})", "unit": "Minute"}}},
         "Fault_now": sp("GetItem", "RR_Faults", {"id": f"@{T('ID')}"}, S("Wait_for_accept")),
         "Nobody_accepted": {"runAfter": S("Fault_now"), "type": "If", "expression": {"and": [{"equals": ["@outputs('Fault_now')?['body/FaultStatus']", "Reported"]}]}, "actions": {
             "Tell_manager": teams(f"@{F1('Hotel', 'ManagerMail')}", head + f"<p>Nobody has accepted it after @{{int({F1('Wait_setting', 'SettingValue')})}} minutes.</p>" + link, {}),
             "Log_manager": log("Urgent alert, not accepted", ref, f"@{T('Hotel')}", f"@{T('Room')}", f"Teams message to the duty manager: @{{{F1('Hotel', 'ManagerMail')}}}", S("Tell_manager"))}, "else": {"actions": {}}}}
    return doc(t, a, [SP, TM])
def late():
    now = f"convertFromUtc(utcNow(),{TZ})"; h = "items('Each_hotel')"; day0 = f"convertToUtc(startOfDay({now}),{TZ})"
    each = {"Late_blocks": get("RR_Blocks", f"IsOpen eq 'Yes' and Hotel eq '@{{{h}?['Title']}}' and ReturnDate lt '@{{{day0}}}'", {}, 200, **{"$orderby": "ReturnDate asc"}),
            "Any_late": {"runAfter": S("Late_blocks"), "type": "If", "expression": {"and": [{"greater": ["@length(outputs('Late_blocks')?['body/value'])", 0]}]}, "actions": {
                "Rows": {"runAfter": {}, "type": "Select", "inputs": {"from": "@outputs('Late_blocks')?['body/value']", "select": {"Room": "@item()?['Room']", "Reason": "@item()?['Reason']", "Status": "@item()?['BlockType']", "Was due": "@formatDateTime(item()?['ReturnDate'],'d MMM yyyy')", "Set by": "@item()?['SetBy']"}}},
                "Table": {"runAfter": S("Rows"), "type": "Table", "inputs": {"from": "@body('Rows')", "format": "HTML"}},
                "Email_manager": act("SendEmailV2", OL, {"emailMessage/To": f"@{h}?['ManagerMail']", "emailMessage/Subject": f"@{{{h}?['HotelName']}}: @{{length(outputs('Late_blocks')?['body/value'])}} room(s) past the return date",
                    "emailMessage/Body": f"<p>These rooms at @{{{h}?['HotelName']}} should be back on sale. Set a new return date with the reason, or mark the room as back.</p>@{{body('Table')}}<p><a href=\"@{{parameters('{APP}')}}\">Open Blocked rooms</a></p><p style=\"color:#55564F\">Synthetic data for a fictional hotel group.</p>", "emailMessage/Importance": "Normal"}, S("Table")),
                "Log_late": log("Late rooms", "Daily", f"@{h}?['Title']", "", f"Email to @{{{h}?['ManagerMail']}}: @{{length(outputs('Late_blocks')?['body/value'])}} room(s)", S("Email_manager"))}, "else": {"actions": {}}}}
    a = {"Hotels": sp("GetItems", "RR_Hotels", {"$top": 50}, {}), "Each_hotel": {"runAfter": S("Hotels"), "type": "Foreach", "foreach": "@outputs('Hotels')?['body/value']", "runtimeConfiguration": {"concurrency": {"repetitions": 1}}, "actions": each}}
    return doc({"Recurrence": {"type": "Recurrence", "recurrence": {"frequency": "Day", "interval": 1, "timeZone": "Singapore Standard Time", "schedule": {"hours": ["8"], "minutes": [0]}}}}, a, [SP, OL])
def check():
    t = fk.trigger_sp_item_modified(SITE, "x", conditions=["@not(equals(triggerBody()?['Review'],'Yes'))"]); k = next(iter(t)); t[k]["inputs"]["parameters"]["table"] = "RR_Blocks"
    who = T("Editor") + "?['Email']"; role = f"coalesce({F1('Person', 'StaffRole')},'not on the staff list')"; why = f"Changed by @{{coalesce({T('Editor')}?['DisplayName'],'an unknown person')}} (@{{{role}}}). Only a duty manager or chief engineer may block a room."
    a = {"Person": get("RR_Staff", f"Email eq '@{{coalesce({who},'none')}}'", {}),
         "Not_allowed": {"runAfter": S("Person"), "type": "If", "expression": {"and": [{"not": {"equals": [f"@{role}", "Duty Manager"]}}, {"not": {"equals": [f"@{role}", "Chief Engineer"]}}]}, "actions": {
             "Mark_to_review": fk.sp_http("x", SITE, "POST", f"_api/web/lists/getbytitle('RR_Blocks')/items(@{{{T('ID')}}})", body={"Review": "Yes", "ReviewReason": why}, headers={"X-HTTP-Method": "MERGE", "IF-MATCH": "*"})[1],
             "Hotel": get("RR_Hotels", f"Title eq '@{{{T('Hotel')}}}'", S("Mark_to_review")),
             "Tell_manager": teams(f"@{F1('Hotel', 'ManagerMail')}", f"<p><b>To review: block @{{{T('Title')}}}, room @{{{T('Room')}}}</b><br>{why}</p><p><a href=\"@{{parameters('{APP}')}}\">Open Room Ready</a></p>", S("Hotel")),
             "Log_check": log("Block check", f"@{T('Title')}", f"@{T('Hotel')}", f"@{T('Room')}", why, S("Tell_manager"))}, "else": {"actions": {}}}}
    return doc(t, a, [SP, TM])
FLOWS = [("RR Save photo", "Adds a photo from the app to a fault.", save_photo), ("RR Urgent alert", "Tells technicians about a new urgent fault, then the duty manager if nobody accepts it.", urgent),
         ("RR Late rooms", "Daily email per hotel: rooms past their return date.", late), ("RR Block check", "Marks a block for review when it was set or changed by someone without the right role.", check)]
def main():
    docs = [(n, d, json.loads(json.dumps(f()))) for n, d, f in FLOWS]; bad = 0
    for n, _, d in docs:
        json.dump(d, open(os.path.join(H, n.replace(" ", "_") + ".json"), "w"), indent=1); L = fk.lint_flow(d); bad += sum(x[0] == "error" for x in L); print(n, len(list(fk._all_actions(d["properties"]["definition"]["actions"]))), "actions", L)
    if bad: sys.exit("lint errors")
    if "--lint" in sys.argv: return
    import dv
    for sn, (dn, v, ds) in VARS.items():
        r = dv.first("environmentvariabledefinitions", f"schemaname eq '{sn}'", "environmentvariabledefinitionid")
        if not r:
            st, b, h = dv.req("POST", "environmentvariabledefinitions", {"schemaname": sn, "displayname": dn, "description": ds, "type": 100000000}, solution=SOL); dv.ok(st, b, sn); i = dv.entity_id_from(h)
            st, b, _ = dv.req("POST", "environmentvariablevalues", {"value": v, "EnvironmentVariableDefinitionId@odata.bind": f"/environmentvariabledefinitions({i})"}); dv.ok(st, b, sn + " value"); print("variable", sn, "created")
    for c, (ln, dn, cid) in CONN.items():
        if not dv.first("connectionreferences", f"connectionreferencelogicalname eq '{ln}'", "connectionreferenceid"):
            st, b, _ = dv.req("POST", "connectionreferences", {"connectionreferencelogicalname": ln, "connectionreferencedisplayname": dn, "connectorid": "/providers/Microsoft.PowerApps/apis/" + c, "connectionid": cid}, solution=SOL); dv.ok(st, b, ln); print("reference", ln, "created")
    out = {}
    for n, ds, d in docs:
        r = dv.first("workflows", f"name eq '{n}' and category eq 5", "workflowid,statecode")
        if r:
            i = r["workflowid"]
            if r["statecode"] == 1: dv.ok(*dv.req("PATCH", f"workflows({i})", {"statecode": 0, "statuscode": 1})[:2], "off " + n)
            dv.ok(*dv.req("PATCH", f"workflows({i})", {"clientdata": json.dumps(d), "description": ds}, solution=SOL)[:2], "patch " + n)
        else:
            st, b, h = dv.req("POST", "workflows", {"name": n, "category": 5, "type": 1, "primaryentity": "none", "statecode": 0, "description": ds, "clientdata": json.dumps(d)}, solution=SOL); dv.ok(st, b, "create " + n); i = dv.entity_id_from(h)
        st, b, _ = dv.req("PATCH", f"workflows({i})", {"statecode": 1, "statuscode": 2}); print(n, i, "on" if st < 400 else "NOT ON: " + json.dumps(b)[:700]); out[n] = i
    json.dump(out, open(os.path.join(H, "flow_ids.json"), "w"), indent=1)
main()
