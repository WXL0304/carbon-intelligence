"""Policy events, entered by hand in config/policy_events.csv and checked before import."""
import datetime as dt

import pandas as pd

STATUS = {"proposed", "adopted", "effective", "repealed", "interim", "unknown"}
FIELDS = ["policy_id", "jurisdiction", "title", "status", "event_date", "observed_at", "summary", "figures", "source", "source_type", "url", "reviewed"]


def read(path):
    d = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(d.columns) != FIELDS:
        raise ValueError(f"columns must be {FIELDS}")
    errors = []
    for r in d.to_dict("records"):
        if r["status"] not in STATUS:
            errors.append(f"{r['policy_id']}: unknown status {r['status']!r}")
        if not r["url"].startswith("https://") or not r["summary"].strip() or not r["title"].strip():
            errors.append(f"{r['policy_id']}: needs a title, a summary and an https address")
        if r["reviewed"] not in ("yes", "no"):
            errors.append(f"{r['policy_id']}: reviewed must be yes or no")
        if not r["source"].strip() or r["source_type"] not in ("primary", "secondary"):
            errors.append(f"{r['policy_id']}: needs a source, marked primary or secondary")
        for f in ("event_date", "observed_at"):
            try:
                day = dt.date.fromisoformat(r[f]) if r[f] or f == "observed_at" else None
            except ValueError:
                errors.append(f"{r['policy_id']}: {f} is not a date")
                continue
            if f == "event_date" and day and r["status"] != "proposed" and r["observed_at"] and r[f] > r["observed_at"]:
                errors.append(f"{r['policy_id']}: {r['status']} but dated after it was observed")
    if d.policy_id.duplicated().any():
        errors.append("duplicate policy_id")
    if errors:
        raise ValueError("; ".join(errors))
    for f in ("event_date", "observed_at"):
        d[f] = pd.to_datetime(d[f].where(d[f] != ""), errors="raise").dt.date
    return d.assign(reviewed=d.reviewed == "yes")
