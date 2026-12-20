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


def same_id(value):
    """The state lists write ACR808 where the main database has ACR0808."""
    m = re.fullmatch(r"(ACR|CAR)\s*0*(\d+)", str(value).strip())
    if not m:
        return str(value).strip()
    return f"ACR{m[2]:0>4}" if m[1] == "ACR" else f"CAR{m[2]}"


def total(raw, pid, qty):
    raw = raw.rename(columns=lambda c: re.sub(r"\s+", " ", str(c)).strip())
    if pid not in raw.columns or qty not in raw.columns:
        raise ValueError(f"missing columns {pid} or {qty}")
    return pd.to_numeric(raw[qty], errors="coerce").fillna(0).groupby(raw[pid].map(same_id)).sum()


def programs(registry_issued, program_issued):
    """Projects that also have California or Washington offsets, with the credits issued on each side."""
    d = pd.DataFrame({"registry_issued": registry_issued, "program_issued": program_issued})
    d = d[d.program_issued.fillna(0) > 0].fillna(0)
    return d.rename_axis("project_id").reset_index()


def read_programs(path):
    book = pd.ExcelFile(path, engine="calamine")
    issued = pd.concat([total(book.parse("ACR Issuances"), "Project Id", "Total Credits Issued"),
                        total(book.parse("CAR Issuances"), "Project ID", "Total Offset Credits Issued")])
    arb = total(book.parse("ARB Issuances & Retirements"), "OPR Project ID", "ARB Offset Credits Issued")
    wa = total(book.parse("WA Issuances & Retirements"), "OPR Project ID", "Ecology Offset Credits Issued")
    both = arb.add(wa, fill_value=0)
    return programs(issued, both[both.index.isin(issued.index)])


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
