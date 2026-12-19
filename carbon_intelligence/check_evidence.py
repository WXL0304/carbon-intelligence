"""Check a research note against its evidence ledger (standard library only, read-only).

Usage: python check_evidence.py note.md evidence.csv [--max-age-days 365] [--today YYYY-MM-DD]

Every paragraph, list item or table row with a figure must cite evidence as [E1], and every cited
figure must match the ledger. It does not open the sources; a person must still confirm that each
source says what the ledger records. Exit code: 0 clean, 1 findings, 2 bad input.
"""
import argparse
import csv
import datetime as dt
import re
import sys
from pathlib import Path

FIELDS = ["id", "claim", "figures", "as_of", "source", "url", "type", "accessed", "confidence"]
TYPES = {"primary", "secondary"}
LEVELS = {"high", "medium", "low"}
FIGURE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")


def figures(text):
    """Figures that are claims: citations, dates, years and labels such as "Phase 2" are left out."""
    text = re.sub(r"\[E\d+\]|\(https?:[^)]*\)|https?:\S+", " ", text)
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2} (?:January|February|March|April|May|June|July|August|September|October|November|December)\b", " ", text)
    text = re.sub(r"\b(?:Phase|Article|Annex|Volume|Table|Section) \d+(?:\.\d+)?", " ", text)
    out = [float(m.replace(",", "")) for m in FIGURE.findall(text)]
    return [v for v in out if not (v.is_integer() and 1990 <= v <= 2060)]


def blocks(note):
    note = re.sub(r"```.*?```", "", note, flags=re.S)
    for para in re.split(r"\n\s*\n", note):
        lines = [ln for ln in para.splitlines() if ln.strip()]
        if not lines or lines[0].startswith("#"):
            lines = [ln for ln in lines if not ln.startswith("#")]
        if any(re.match(r"\s*(?:[-*|]|\d+[.)])\s*", ln) for ln in lines):
            for ln in lines:
                yield re.sub(r"^\s*\d+[.)]\s+", "", ln)
        elif lines:
            yield " ".join(lines)


def check(note, rows, today, max_age):
    out, ledger = [], {}
    for r in rows:
        r = {k: (r.get(k) or "").strip() for k in FIELDS}
        i = r["id"]
        if not re.fullmatch(r"E\d+", i):
            out.append((i or "?", "id must look like E1"))
        if i in ledger:
            out.append((i, "duplicate id"))
        ledger[i] = r
        for k in ("claim", "source"):
            if not r[k]:
                out.append((i, f"{k} is missing"))
        if not r["url"].startswith("https://"):
            out.append((i, "url must start with https://"))
        if r["type"] not in TYPES:
            out.append((i, "type must be primary or secondary"))
        if r["confidence"] not in LEVELS:
            out.append((i, "confidence must be high, medium or low"))
        elif r["confidence"] == "high" and r["type"] == "secondary":
            out.append((i, "a secondary source cannot have high confidence"))
        for k in ("as_of", "accessed"):
            try:
                d = dt.date.fromisoformat(r[k] + "-01" if re.fullmatch(r"\d{4}-\d{2}", r[k]) else r[k])
            except ValueError:
                out.append((i, f"{k} must be YYYY-MM or YYYY-MM-DD"))
                continue
            if d > today:
                out.append((i, f"{k} is in the future"))
            elif k == "as_of" and (today - d).days > max_age:
                out.append((i, f"data is {(today - d).days} days old; confirm it is still current"))
    cited = set()
    for b in blocks(note):
        refs = re.findall(r"\[(E\d+)\]", b)
        cited.update(refs)
        for r in refs:
            if r not in ledger:
                out.append((r, "cited but not in the ledger"))
        values = figures(b)
        if values and not refs:
            out.append(("note", f"figure without a citation: {b.strip()[:70]}"))
        allowed = {float(v) for r in refs if r in ledger for v in ledger[r]["figures"].replace(",", "").split(";") if v.strip()}
        for v in values:
            if refs and v not in allowed:
                out.append(("/".join(refs), f"{v:g} does not match the ledger: {b.strip()[:60]}"))
    for i in ledger:
        if i not in cited:
            out.append((i, "in the ledger but never cited"))
    if not re.search(r"(?im)^#+\s*(limits|limitations|what this does not show)", note):
        out.append(("note", "add a Limits section"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("note")
    ap.add_argument("ledger")
    ap.add_argument("--max-age-days", type=int, default=365)
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    a = ap.parse_args(argv)
    try:
        note = Path(a.note).read_text(encoding="utf-8-sig")
        with open(a.ledger, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = [k for k in FIELDS if k not in (reader.fieldnames or [])]
            if missing:
                raise ValueError(f"missing columns: {', '.join(missing)}")
            rows = list(reader)
        if not rows:
            raise ValueError("the ledger is empty")
        found = check(note, rows, a.today, a.max_age_days)
    except (OSError, ValueError, csv.Error) as e:
        print(f"Could not check the note: {e}", file=sys.stderr)
        return 2
    for who, text in found:
        print(f"FIX {who}: {text}")
    print(f"{len(found)} finding(s)." if found else f"Clean: {len(rows)} evidence rows, all cited and matching.")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
