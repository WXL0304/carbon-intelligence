"""Dated retirements and cancellations from the Berkeley registry files (CC BY 4.0).

Issuance rows are left out: registries list buffer and converted credits differently, so they do not
match the main database. Names of credit holders and beneficiaries are not imported.
"""
import re

import pandas as pd

# sheet: (registry, event, id column, id prefix, date column, quantity column, reason column)
SHEETS = {
    "ACR Retirements": ("ACR", "retired", "Project Id", "", "Status Effective (GMT)", "Quantity of Credits", "Retirement Reason"),
    "ACR Cancelations": ("ACR", "cancelled", "Project Id", "", "Status Effective (GMT)", "Quantity of Credits", "Cancellation Reason"),
    "ART Retirements": ("ART", "retired", "Project Id", "", "Status Effective (GMT)", "Quantity of Credits", "Retirement Reason"),
    "ART Cancelations": ("ART", "cancelled", "Project Id", "", "Status Effective (GMT)", "Quantity of Credits", "Cancellation Reason"),
    "CAR Retirements": ("CAR", "retired", "Project ID", "", "Status Effective", "Quantity of Offset Credits", "Retirement Reason"),
    "CAR Cancellations": ("CAR", "cancelled", "Project ID", "", "Status Effective", "Quantity of Offset Credits", "Cancellation Reason"),
    "Gold Retirements": ("GOLD", "retired", "GSID", "GS", "Retirement Date", "Quantity", "Use Case"),
    "Isometric Retirement Batches": ("ISO", "retired", "Project ID", "ISO", "Retired At", "Size Credits", None),
    "Verra VCS Retirements": ("VCS", "retired", "Project ID", "VCS", "Retirement Date", "Retirement QTY", "Retirement Reason"),
    "Verra VCS Cancellations": ("VCS", "cancelled", "Project ID", "VCS", "Cancellation Date", "Cancellation QTY", "Cancellation Reason"),
}


def clean(sheet, raw):
    """Rows of one sheet as project, event, date, quantity and reason, added up per day."""
    registry, event, pid, prefix, date, qty, reason = SHEETS[sheet]
    raw = raw.rename(columns=lambda c: re.sub(r"\s+", " ", str(c)).strip())
    missing = [c for c in (pid, date, qty, reason) if c and c not in raw.columns]
    if missing:
        raise ValueError(f"{sheet}: missing columns {missing}")
    raw = raw[raw[pid].notna()]
    d = pd.DataFrame({
        "project_id": prefix + raw[pid].astype(str).str.replace(r"\.0$", "", regex=True),
        "registry": registry, "event": event,
        "event_date": pd.to_datetime(raw[date], errors="coerce").dt.date,
        "quantity": pd.to_numeric(raw[qty], errors="coerce"),
        "reason": raw[reason].fillna("").astype(str) if reason else "",
    })
    if d.quantity.isna().any() or (d.quantity < 0).any():
        raise ValueError(f"{sheet}: a quantity is missing or negative")
    return d.groupby(["project_id", "registry", "event", "event_date", "reason"], dropna=False, as_index=False).quantity.sum()


def read(path):
    book = pd.ExcelFile(path, engine="calamine")
    missing = [s for s in SHEETS if s not in book.sheet_names]
    if missing:
        raise ValueError(f"missing sheets: {missing}")
    return pd.concat([clean(s, book.parse(s)) for s in SHEETS], ignore_index=True)


def meta(path):
    text = " ".join(str(v) for v in pd.read_excel(path, sheet_name="READ FIRST", header=None, engine="calamine").stack())
    m = re.search(r"Version: (\d{4}-\d{2})", text)
    if not m:
        raise ValueError("version not found")
    return "v" + m.group(1), (pd.Timestamp(m.group(1)) + pd.offsets.MonthEnd(0)).date()
