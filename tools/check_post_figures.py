"""Verify every figure in a LinkedIn post draft against its source-reference list.

Usage: python tools/check_post_figures.py POST.md REFERENCES.csv
REFERENCES.csv columns: figure,source,url  (one row per figure used in the post)
Exit 0 = every figure in the post is listed; 1 = unlisted figure(s); 2 = bad input.
Standard library only. A person must still confirm each source says what is claimed.
"""
import csv, re, sys
from pathlib import Path
FIGURE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
def figures(text):
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"\b(?:No\.|Article|Phase|Table|Section)\s*\d+(?:\.\d+)?", " ", text)
    out = [float(m.replace(",", "")) for m in FIGURE.findall(text)]
    return [v for v in out if not (v.is_integer() and 1990 <= v <= 2060)]
def main(argv):
    if len(argv) != 3:
        print(__doc__); return 2
    post, refs = Path(argv[1]), Path(argv[2])
    if not post.exists() or not refs.exists():
        print("missing input file"); return 2
    listed = set()
    with refs.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try: listed.add(float(str(row["figure"]).replace(",", "")))
            except (KeyError, ValueError): print(f"bad reference row: {row}"); return 2
            if not str(row.get("url", "")).startswith("https://"):
                print(f"reference without https url: {row}"); return 2
    missing = sorted(set(figures(post.read_text(encoding="utf-8"))) - listed)
    if missing:
        print("Figures in post not in reference list:", ", ".join(str(m) for m in missing)); return 1
    print("OK: every figure in the post is in the reference list."); return 0
if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
