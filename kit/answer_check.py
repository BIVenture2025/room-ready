#!/usr/bin/env python3
"""answer_check.py - the Build exit checks answers, not only files (optimization plan B, owner decision 2026-12-04).

WHY. P40's defects that mattered (a verdict that told 4,145 too-hot worlds they were "not warm enough", a funnel step
short by 80, a distance that wrapped and lost its unit) passed the CLI, the linter and the contrast check. A raw-data
recount found them. This tool makes that recount and the outcome listing a step with a verdict.

    python3 answer_check.py query    <facts.json>
    python3 answer_check.py facts    <facts.json> <facts_result.json>
    python3 answer_check.py outcomes <facts.json> <outcome_result.json> --measure "NAME" [--model <X.SemanticModel>]
    python3 answer_check.py fit      <X.Report> <outcome_result.json> --measure "NAME"
    (controls: test_answer_check.py)

query     prints the DAX to run through the modeling MCP (dax_query_operations Execute, resultMode Inline): one ROW
          query holding every fact, and one GROUPBY query per measure under "outcomes". Save each result as JSON.
facts     compares each fact (`data/facts.json`, recounted from raw data in Python at Design) with the model's
          value. Exit 1 on a mismatch or a missing value.
outcomes  lists every output of a text measure with its row count over every grain row and every "over" value (a
          slicer or rule). FAIL when one wording covers more than one value of a column listed in `must_distinguish`
          (the P40 signature) unless the wording is in `accept_mixed` with a reason, or when a declared count differs.
          WARN, with --model, for string literals of the measure that no output contains.
fit       estimates, for every text bound to the measure in the report, whether the longest real output fits the box
          (Segoe UI at about 0.45 em a character, bold x1.05, 1.35 line height, 4 px padding a side; calibrated on one real capture, P40). WARN only: an estimate.

facts.json
    {"facts": [{"id": "worlds", "dax": "COUNTROWS ( FactPlanet )", "value": 6470, "tol": 0, "source": "facts_v2.py n"}],
     "outcomes": {"TT World Verdict": {"grain": ["Points[Key]"], "by": ["Points[Zone]"], "over": ["'Definition Pick'[Definition]"],
                  "filter": "Points[Is Solar] = 0", "define": "optional DAX measure expression that replaces the model's",
                  "must_distinguish": ["Points[Zone]"], "accept_mixed": {"wording": "reason"},
                  "counts": [{"output": "...", "where": {"'Definition Pick'[Definition]": "Ours"}, "rows": 640}]}}}
Result files: the MCP's JSON as returned (a list of row objects somewhere inside); keys like "Points[Zone]" or "[@out]".
Every mode prints how much it read; zero read exits 1 (App C 24).
"""
import argparse
import glob
import json
import math
import os
import re
import sys

OUT, ROWS = "@out", "@rows"


# ------------------------------------------------------------------ shared
def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def find_rows(obj):
    """The first list of row objects inside an MCP result; text payloads holding JSON are opened too."""
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj) and \
            all(not isinstance(v, (dict, list)) for x in obj for v in x.values()):
        return obj
    if isinstance(obj, str):
        s = obj.strip()
        if s[:1] in "[{":
            try:
                return find_rows(json.loads(s))
            except ValueError:
                return None
        return None
    if isinstance(obj, dict):
        for k in ("rows", "data", "result", "results", "content", "text", "tables"):
            if k in obj:
                r = find_rows(obj[k])
                if r is not None:
                    return r
        for v in obj.values():
            r = find_rows(v)
            if r is not None:
                return r
    if isinstance(obj, list):
        for v in obj:
            r = find_rows(v)
            if r is not None:
                return r
    return None


def norm_key(k):
    k = str(k).strip()
    if k.startswith("[") and k.endswith("]") and k.count("[") == 1:
        return k[1:-1]
    return k


def norm_rows(rows):
    return [{norm_key(k): v for k, v in r.items()} for r in (rows or [])]


def col_key(col, row):
    """Find a column in a result row: exact, then without quotes around the table name."""
    if col in row:
        return row[col]
    alt = col.replace("'", "")
    for k, v in row.items():
        if k.replace("'", "") == alt:
            return v
    return None


# ------------------------------------------------------------------ query
def build_queries(spec):
    out = []
    facts = spec.get("facts") or []
    if facts:
        cols = ",\n    ".join(f'"{f["id"]}", {f["dax"]}' for f in facts)
        out.append(("facts", f"EVALUATE\nROW (\n    {cols}\n)"))
    for name, o in (spec.get("outcomes") or {}).items():
        grain, by, over = o.get("grain") or [], o.get("by") or [], o.get("over") or []
        table = re.match(r"'?([^'\[]+)'?\[", (grain or by)[0]).group(1)
        tref = f"'{table}'" if " " in table else table
        base = f"SUMMARIZE ( {tref}, {', '.join(grain + [c for c in by if c not in grain])} )"
        if o.get("filter"):
            base = f"CALCULATETABLE ( {base}, {o['filter']} )"
        for c in over:
            base = f"CROSSJOIN ( {base}, VALUES ( {c} ) )"
        mref = f"[{name}]"
        define = ""
        if o.get("define"):
            mtable = o.get("define_table", "_Measures")
            mref = f"[{name} (check)]"
            define = f"DEFINE\n    MEASURE '{mtable}'[{name} (check)] =\n        {o['define']}\n"
        keep = ", ".join([c for c in by] + over)
        q = (f"{define}EVALUATE\nVAR _t = ADDCOLUMNS ( {base}, \"{OUT}\", {mref} )\nRETURN\n"
             f"    GROUPBY ( _t, [{OUT}]{', ' + keep if keep else ''}, \"{ROWS}\", COUNTX ( CURRENTGROUP (), 1 ) )")
        out.append((f"outcomes: {name}", q))
    return out


# ------------------------------------------------------------------ facts
def num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return None


def check_facts(spec, result):
    facts = spec.get("facts") or []
    rows = norm_rows(find_rows(result) or [])
    got = rows[0] if rows else {}
    lines, bad = [], 0
    for f in facts:
        v = got.get(f["id"])
        if v is None:
            bad += 1
            lines.append(f"  [!!] {f['id']}: no value in the result (expected {f['value']!r})")
            continue
        a, b = num(v), num(f["value"])
        if a is not None and b is not None:
            tol = float(f.get("tol", 0 if float(b).is_integer() else 0.0005))
            ok = abs(a - b) <= tol * max(1.0, abs(b)) if tol < 1 else abs(a - b) <= tol
        else:
            ok = str(v) == str(f["value"])
        if not ok:
            bad += 1
        lines.append(f"  [{'ok' if ok else '!!'}] {f['id']}: model {v!r}, raw recount {f['value']!r}"
                     f"{'' if ok else '  <- MISMATCH'}  ({f.get('source', 'no source')})")
    return len(facts), bad, lines


# ------------------------------------------------------------------ outcomes
STR = re.compile(r'"((?:[^"]|"")*)"')


def measure_expr(model_dir, name):
    """The DAX of one measure from a TMDL folder; None when not found."""
    pat = re.compile(r"^\s*measure\s+(?:'((?:[^']|'')+)'|(\S+))\s*=(.*)$")
    for p in glob.glob(os.path.join(model_dir, "definition", "tables", "*.tmdl")):
        lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
        for i, line in enumerate(lines):
            m = pat.match(line)
            if not m or (m.group(1) or m.group(2)).replace("''", "'") != name:
                continue
            body = [m.group(3)]
            for nxt in lines[i + 1:]:
                s = nxt.strip()
                if re.match(r"^(formatString|displayFolder|lineageTag|dataType|annotation|description|isHidden|"
                            r"changedProperty|measure|column|partition|///|formatStringDefinition)\b", s):
                    break
                body.append(nxt)
            return "\n".join(body)
    return None


def check_outcomes(spec, name, result, model_dir=None):
    o = (spec.get("outcomes") or {}).get(name)
    if o is None:
        return 0, 1, [f"  [!!] facts file has no outcomes entry for {name!r}"], []
    rows = norm_rows(find_rows(result) or [])
    lines, warns, bad = [], [], 0
    by_out = {}
    for r in rows:
        w = r.get(OUT)
        w = "(blank)" if w in (None, "") else str(w)
        n = int(num(r.get(ROWS)) or 0)
        by_out.setdefault(w, []).append((r, n))
    total = sum(n for v in by_out.values() for _, n in v)
    lines.append(f"  {len(rows)} result row(s), {len(by_out)} distinct output(s), {total:,} grain x over row(s)")
    for w, items in sorted(by_out.items(), key=lambda kv: -sum(n for _, n in kv[1])):
        lines.append(f"    {sum(n for _, n in items):>8,}  {w[:150]}")
    accept = o.get("accept_mixed") or {}
    for col in o.get("must_distinguish") or []:
        for w, items in by_out.items():
            vals = {}
            for r, n in items:
                v = col_key(col, r)
                v = "(blank)" if v in (None, "") else str(v)
                vals[v] = vals.get(v, 0) + n
            if len(vals) > 1:
                desc = ", ".join(f"{k} {v:,}" for k, v in sorted(vals.items(), key=lambda kv: -kv[1]))
                if w in accept:
                    lines.append(f"  [ok] one wording, several {col} values, accepted ({accept[w]}): {w[:90]!r} -> {desc}")
                else:
                    bad += 1
                    lines.append(f"  [!!] MIXED: {w[:110]!r} covers {len(vals)} values of {col}: {desc}. Name the value "
                                 "in the wording, or accept it in accept_mixed with a reason")
    for c in o.get("counts") or []:
        got = 0
        for r, n in by_out.get(c["output"], []):
            if all(str(col_key(k, r)) == str(v) for k, v in (c.get("where") or {}).items()):
                got += n
        ok = got == int(c["rows"])
        bad += 0 if ok else 1
        lines.append(f"  [{'ok' if ok else '!!'}] count {c['output'][:70]!r} {c.get('where') or ''}: model {got:,}, "
                     f"raw recount {int(c['rows']):,}{'' if ok else '  <- MISMATCH'}")
    if model_dir:
        expr = o.get("define") or measure_expr(model_dir, name)
        if expr is None:
            warns.append(f"  [w] measure {name!r} not found in {model_dir}")
        else:
            outs = " ".join(by_out).lower()
            lits = [s.replace('""', '"') for s in STR.findall(expr)]
            never = [s for s in dict.fromkeys(lits) if len(s.strip()) >= 3 and s.strip().lower() not in outs]
            if never:
                warns.append(f"  [w] {len(never)} string literal(s) of the measure appear in no output (a branch never "
                             f"reached, or a comparison value): " + "; ".join(repr(s[:40]) for s in never[:12]))
    return len(rows), bad, lines, warns


# ------------------------------------------------------------------ fit
def _lit(v):
    try:
        return v["expr"]["Literal"]["Value"]
    except (KeyError, TypeError):
        return None


def text_bindings(report_dir, name):
    """Every properties dict whose `text` is bound to the measure, with the visual's position."""
    found = []

    def walk(o, pos, path):
        if isinstance(o, dict):
            t = o.get("text")
            if isinstance(t, dict) and isinstance(t.get("expr"), dict) and \
                    t["expr"].get("Measure", {}).get("Property") == name:
                found.append((path, pos, o))
            for v in o.values():
                walk(v, pos, path)
        elif isinstance(o, list):
            for v in o:
                walk(v, pos, path)

    files = glob.glob(os.path.join(report_dir, "definition", "pages", "*", "visuals", "*", "visual.json"))
    for p in files:
        j = json.load(open(p, encoding="utf-8"))
        walk(j.get("visual", {}), j.get("position", {}), p)
    return files, found


def lines_needed(text, per_line):
    n, cur = 1, 0
    for word in text.split():
        add = len(word) + (1 if cur else 0)
        if cur and cur + add > per_line:
            n += 1
            cur = len(word)
        else:
            cur += add
        while cur > per_line:
            n += 1
            cur -= per_line
    return n


def check_fit(report_dir, name, result):
    rows = norm_rows(find_rows(result) or [])
    outs = sorted({str(r.get(OUT)) for r in rows if r.get(OUT) not in (None, "")
                   and not str(r.get(OUT)).startswith("data:")}, key=len, reverse=True)
    files, binds = text_bindings(report_dir, name)
    lines, warns = [f"  {len(files)} visual file(s) read, {len(binds)} text binding(s) of {name!r}, "
                    f"{len(outs)} distinct output(s)"], 0
    if not outs or not binds:
        return len(files), len(binds), lines, (1 if not binds else 0)
    for path, pos, props in binds:
        size = float(str(_lit(props.get("fontSize")) or "10D").rstrip("D") or 10)
        bold = str(_lit(props.get("bold"))).lower() == "true"
        wrap = any(str(_lit(props.get(k))).lower() == "true" for k in ("titleWrap", "wordWrap", "wrap"))
        w, h = float(pos.get("width", 0)), float(pos.get("height", 0))
        cpx = size * 96 / 72 * 0.45 * (1.05 if bold else 1)   # calibrated on P40's distance column (n=1, 2026-12-04)
        per_line = max(1, int((w - 8) // cpx))
        avail = max(1, int((h - 4) // (size * 96 / 72 * 1.35))) if wrap else 1
        worst = max(outs, key=lambda t: lines_needed(t, per_line))
        need = lines_needed(worst, per_line)
        rel = os.path.relpath(path, report_dir)
        if need > avail:
            warns += 1
            lines.append(f"  [w] {rel}: {size:g} pt{' bold' if bold else ''}, box {w:g} x {h:g}: about {per_line} "
                         f"characters a line, {avail} line(s); {worst[:80]!r} needs {need}")
        else:
            lines.append(f"  [ok] {rel}: longest output needs {need} of {avail} line(s) ({per_line} characters a line)")
    return len(files), len(binds), lines, warns


# ------------------------------------------------------------------ main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["query", "facts", "outcomes", "fit"])
    ap.add_argument("a")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--measure")
    ap.add_argument("--model")
    a = ap.parse_args(argv)
    if a.mode == "query":
        qs = build_queries(load_json(a.a))
        if not qs:
            print("FATAL: the facts file holds no facts and no outcomes - nothing to query")
            return 1
        for label, q in qs:
            print(f"-- {label}\n{q}\n")
        print(f"[scan] {len(qs)} quer(ies) written")
        return 0
    if a.mode == "facts":
        n, bad, lines = check_facts(load_json(a.a), load_json(a.b))
        print("\n".join(lines))
        print(f"[scan] {n} fact(s) read, {bad} mismatch(es) or missing")
        return 1 if (bad or n == 0) else 0
    if a.mode == "outcomes":
        n, bad, lines, warns = check_outcomes(load_json(a.a), a.measure, load_json(a.b), a.model)
        print("\n".join(lines + warns))
        print(f"[scan] {n} result row(s) read for {a.measure!r}; {bad} failure(s), {len(warns)} warning(s)")
        return 1 if (bad or n == 0) else 0
    nf, nb, lines, warns = check_fit(a.a, a.measure, load_json(a.b))
    print("\n".join(lines))
    print(f"[scan] {nf} visual file(s), {nb} binding(s); {warns} possible overflow(s) (estimate, WARN)")
    return 1 if (nf == 0 or nb == 0) else 0


if __name__ == "__main__":
    sys.exit(main())
