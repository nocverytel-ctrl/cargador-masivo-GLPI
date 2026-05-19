"""
excel_parser.py
Reads an .xlsx report and extracts site rows classified by row background color.
Uses openpyxl to read both values and fill colors.
"""

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
import io
from typing import List, Optional
from datetime import date
import re

# Target ARGB colors (uppercase, 8 chars with alpha)
COLOR_GREEN  = {"FF92D050", "92D050"}
COLOR_YELLOW = {"FFFFFF00", "FFFF00"}
COLOR_RED    = {"FFFF0000", "FF0000"}
COLOR_BLUE   = {"FF00B0F0", "00B0F0"}

def _norm_argb(argb: Optional[str]) -> Optional[str]:
    if not argb:
        return None
    argb = argb.upper().strip()
    if argb in ("00000000", "FF000000", "FFFFFFFF", "FFFFFF"):
        return None
    return argb

def _classify_color(argb: str) -> Optional[str]:
    """Return 'green', 'yellow', 'red', 'blue', or None."""
    if not argb:
        return None
    rgb6 = argb[-6:] if len(argb) >= 6 else argb
    for c in COLOR_GREEN:
        if argb == c or argb.endswith(c[-6:]) or rgb6 == c[-6:]:
            return "green"
    for c in COLOR_YELLOW:
        if argb == c or argb.endswith(c[-6:]) or rgb6 == c[-6:]:
            return "yellow"
    for c in COLOR_RED:
        if argb == c or argb.endswith(c[-6:]) or rgb6 == c[-6:]:
            return "red"
    for c in COLOR_BLUE:
        if argb == c or argb.endswith(c[-6:]) or rgb6 == c[-6:]:
            return "blue"
    return None

def _get_row_color(ws, row_idx: int) -> Optional[str]:
    """Scan columns A–Z in given row and return first recognized color."""
    for col in range(1, 27):
        cell = ws.cell(row=row_idx, column=col)
        fill = cell.fill
        if fill and fill.fill_type not in (None, "none"):
            fg = fill.fgColor
            if fg:
                argb = _norm_argb(fg.rgb if fg.type == "rgb" else None)
                if argb:
                    color = _classify_color(argb)
                    if color:
                        return color
    return None

def _extract_date_from_filename(filename: str) -> str:
    m = re.search(r"(\d{2})_(\d{2})_(\d{4})", filename)
    if m:
        return f"{m.group(1)}/{m.group(2)}/{m.group(3)}"
    today = date.today()
    return today.strftime("%d/%m/%Y")

def parse_excel(file_bytes: bytes, filename: str = "") -> dict:
    """
    Returns:
    {
        "date": "DD/MM/YYYY",
        "green":  [ {site, prediag, diag, diag_orig}, ... ],
        "yellow": [ ... ],
        "red":    [ ... ],
        "stats":  { green, yellow, red, no_color, other, total_rows }
    }
    """
    wb = load_workbook(io.BytesIO(file_bytes), data_only=True)
    sheet_name = "Hoja1" if "Hoja1" in wb.sheetnames else wb.sheetnames[0]
    ws = wb[sheet_name]

    result = {"green": [], "yellow": [], "red": []}
    stats  = {"green": 0, "yellow": 0, "red": 0, "no_color": 0, "other": 0, "total_rows": 0}

    uid_counter = 0

    for row_idx, row in enumerate(ws.iter_rows(min_row=2), start=2):
        # Column B (index 1) = site name
        site_cell = ws.cell(row=row_idx, column=2)
        site = str(site_cell.value or "").strip()
        if not site:
            continue

        stats["total_rows"] += 1

        # Columns E and F = prediag / diag (0-indexed: col 4, col 5)
        prediag = str(ws.cell(row=row_idx, column=5).value or "").strip()
        diag    = str(ws.cell(row=row_idx, column=6).value or "").strip()

        color = _get_row_color(ws, row_idx)

        if color is None:
            stats["no_color"] += 1
            continue
        if color == "blue":
            stats["other"] += 1
            continue
        if color not in ("green", "yellow", "red"):
            stats["other"] += 1
            continue

        uid_counter += 1
        entry = {
            "uid": f"uid_{uid_counter}",
            "site": site,
            "prediag": prediag,
            "diag": diag,
            "diag_orig": diag,  # kept for comment template matching
            "color": color,
        }
        result[color].append(entry)
        stats[color] += 1

    result["date"] = _extract_date_from_filename(filename)
    result["stats"] = stats
    result["sheet_used"] = sheet_name
    return result
