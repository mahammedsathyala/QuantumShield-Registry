"""Generate a formatted, formula-driven Excel workbook showing VRO-wise,
Village-wise, and Landowner-wise land holdings from QuantumShield Registry.

Usage:
    cd backend
    python scripts/export_vro_village_excel.py
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from app.models.gov_models import GovPropertyRegistration, GovUser
from app.models.models import LandRecord

NAVY = "0B1F44"
BLUE = "1D4ED8"
SLATE_BG = "F1F5F9"
ALT_BG = "F8FAFC"
TOTAL_BG = "DBEAFE"
WARN_BG = "FEF3C7"
RED_BG = "FEE2E2"
GREEN_BG = "DCFCE7"
BORDER_COLOR = "CBD5E1"

thin_side = Side(border_style="thin", color=BORDER_COLOR)
med_navy = Side(border_style="medium", color=NAVY)
cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
total_border = Border(left=thin_side, right=thin_side, top=med_navy, bottom=med_navy)

title_font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
sub_font = Font(name="Calibri", size=9, italic=True, color="DBEAFE")
header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
data_font = Font(name="Calibri", size=10, color="0F172A")
bold_font = Font(name="Calibri", size=10, bold=True, color="0F172A")
navy_fill = PatternFill("solid", fgColor=NAVY)
blue_fill = PatternFill("solid", fgColor=BLUE)
alt_fill = PatternFill("solid", fgColor=ALT_BG)
total_fill = PatternFill("solid", fgColor=TOTAL_BG)


def _area_to_sq_yards_formula(area_col: str, unit_col: str, row: int) -> str:
    a = f"{area_col}{row}"
    u = f"LOWER(TRIM({unit_col}{row}))"
    return (
        f'=IF({u}="sq. yards",{a},'
        f'IF({u}="acres",{a}*4840,'
        f'IF({u}="hectares",{a}*11959.9005,'
        f'IF({u}="sq. meters",{a}*1.19599,'
        f'IF({u}="guntas",{a}*121,'
        f'IF({u}="cents",{a}*48.4,'
        f'IF({u}="sq. feet",{a}/9,0)))))))'
    )


def _area_to_sq_yards_py(val: str, unit: str) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return 0.0
    u = (unit or "").strip().lower()
    factors = {
        "sq. yards": 1.0,
        "acres": 4840.0,
        "hectares": 11959.9005,
        "sq. meters": 1.19599,
        "guntas": 121.0,
        "cents": 48.4,
        "sq. feet": 1.0 / 9.0,
    }
    return num * factors.get(u, 0.0)


def _write_banner(ws, title: str, subtitle: str, num_cols: int) -> None:
    last_col = get_column_letter(num_cols)
    ws.merge_cells(f"A1:{last_col}1")
    ws.merge_cells(f"A2:{last_col}2")
    ws["A1"] = title
    ws["A1"].font = title_font
    ws["A1"].fill = navy_fill
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 30

    ws["A2"] = subtitle
    ws["A2"].font = sub_font
    ws["A2"].fill = navy_fill
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20

    for c in range(1, num_cols + 1):
        ws.cell(row=1, column=c).fill = navy_fill
        ws.cell(row=2, column=c).fill = navy_fill


def _write_headers(ws, headers: list[str], row_idx: int = 4) -> None:
    ws.row_dimensions[row_idx].height = 28
    for idx, text in enumerate(headers, start=1):
        cell = ws.cell(row=row_idx, column=idx, value=text)
        cell.font = header_font
        cell.fill = blue_fill
        cell.border = cell_border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _auto_fit_columns(ws, widths: list[int]) -> None:
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def generate_workbook(output_path: Path) -> Path:
    app = create_app()
    with app.app_context():
        users = GovUser.query.order_by(GovUser.id.asc()).all()
        vro_by_village: dict[tuple[str, str, str], tuple[str, str]] = {}
        for u in users:
            if u.role and u.role.code == "VRO" and u.district and u.mandal and u.village:
                key = (u.district.strip().lower(), u.mandal.strip().lower(), u.village.strip().lower())
                vro_by_village[key] = (u.employee_code, u.full_name)

        gov_props = GovPropertyRegistration.query.order_by(
            GovPropertyRegistration.district.asc(),
            GovPropertyRegistration.mandal.asc(),
            GovPropertyRegistration.village.asc(),
            GovPropertyRegistration.application_id.asc(),
        ).all()

        land_records = LandRecord.query.order_by(
            LandRecord.district.asc(),
            LandRecord.mandal.asc(),
            LandRecord.village.asc(),
            LandRecord.registry_id.asc(),
        ).all()

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")

        wb = Workbook()

        # ─────────────────────────────────────────────────────────────
        # Sheet 1: VRO Village Summary (Executive View)
        # ─────────────────────────────────────────────────────────────
        ws_sum = wb.active
        ws_sum.title = "VRO Village Summary"
        ws_sum.views.sheetView[0].showGridLines = True

        sum_headers = [
            "State",
            "District",
            "Mandal",
            "Village",
            "Assigned VRO ID",
            "VRO Officer Name",
            "Total Parcels",
            "Unique Owners",
            "Approved",
            "Pending / Review",
            "Rejected",
            "Duplicate Suspects",
            "Total Land (Sq. Yards)",
            "Total Land (Acres)",
        ]
        _write_banner(
            ws_sum,
            "QuantumShield Registry — VRO & Village Land Summary",
            f"Generated: {timestamp} | Live local SQLite snapshot (synthetic demo records) | Unit conversion: 1 Acre = 4,840 Sq. Yards",
            len(sum_headers),
        )
        _write_headers(ws_sum, sum_headers, row_idx=4)

        # Unique village buckets from gov_props AND assigned VROs
        village_keys: dict[tuple[str, str, str], dict] = {}
        for p in gov_props:
            vk = (p.district.strip().lower(), p.mandal.strip().lower(), p.village.strip().lower())
            if vk not in village_keys:
                vro_id, vro_name = vro_by_village.get(vk, ("Unassigned", "No VRO Assigned"))
                village_keys[vk] = {
                    "state": p.state,
                    "district": p.district,
                    "mandal": p.mandal,
                    "village": p.village,
                    "vro_id": vro_id,
                    "vro_name": vro_name,
                    "owners": set(),
                }
            village_keys[vk]["owners"].add(p.owner_full_name.strip().lower())

        for vk, (vro_id, vro_name) in vro_by_village.items():
            if vk not in village_keys:
                d, m, v = vk
                village_keys[vk] = {
                    "state": "Telangana",
                    "district": d.title(),
                    "mandal": m.title(),
                    "village": v.title(),
                    "vro_id": vro_id,
                    "vro_name": vro_name,
                    "owners": set(),
                }

        last_app_row = 4 + len(gov_props)
        app_sheet = "'All Gov Applications'"

        row_ptr = 5
        for idx, vk in enumerate(sorted(village_keys.keys())):
            info = village_keys[vk]
            r = row_ptr
            fill = alt_fill if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")

            ws_sum.cell(r, 1, info["state"])
            ws_sum.cell(r, 2, info["district"])
            ws_sum.cell(r, 3, info["mandal"])
            ws_sum.cell(r, 4, info["village"])
            ws_sum.cell(r, 5, info["vro_id"])
            ws_sum.cell(r, 6, info["vro_name"])

            # Live dynamic Excel formulas pointing to 'All Gov Applications'
            if gov_props:
                cond = (
                    f"{app_sheet}!$B$5:$B${last_app_row},B{r},"
                    f"{app_sheet}!$C$5:$C${last_app_row},C{r},"
                    f"{app_sheet}!$D$5:$D${last_app_row},D{r}"
                )
                ws_sum.cell(r, 7, f"=COUNTIFS({cond})")
                ws_sum.cell(r, 8, len(info["owners"]))
                ws_sum.cell(r, 9, f'=COUNTIFS({cond},{app_sheet}!$L$5:$L${last_app_row},"APPROVED_DISTRICT")')
                ws_sum.cell(
                    r,
                    10,
                    f'=G{r}-I{r}-K{r}',
                )
                ws_sum.cell(r, 11, f'=COUNTIFS({cond},{app_sheet}!$L$5:$L${last_app_row},"REJECTED_DISTRICT")')
                ws_sum.cell(r, 12, f'=COUNTIFS({cond},{app_sheet}!$M$5:$M${last_app_row},"YES")')
                ws_sum.cell(r, 13, f"=SUMIFS({app_sheet}!$J$5:$J${last_app_row},{cond})")
                ws_sum.cell(r, 14, f"=M{r}/4840")
            else:
                for c in range(7, 15):
                    ws_sum.cell(r, c, 0)

            for c in range(1, len(sum_headers) + 1):
                cell = ws_sum.cell(r, c)
                cell.font = bold_font if c in {4, 5} else data_font
                cell.fill = fill
                cell.border = cell_border
                if c in {7, 8, 9, 10, 11, 12}:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                    cell.number_format = "#,##0"
                elif c == 13:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "#,##0.00"
                elif c == 14:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "0.0000"
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            ws_sum.row_dimensions[r].height = 22
            row_ptr += 1

        # Totals Row
        tot_r = row_ptr
        ws_sum.merge_cells(f"A{tot_r}:F{tot_r}")
        ws_sum.cell(tot_r, 1, "TOTAL (All Listed Villages in Gov Applications)")
        ws_sum.cell(tot_r, 1).alignment = Alignment(horizontal="right", vertical="center")
        for c in range(7, 15):
            col_ltr = get_column_letter(c)
            if c == 14:
                ws_sum.cell(tot_r, c, f"=M{tot_r}/4840")
                ws_sum.cell(tot_r, c).number_format = "0.0000"
            elif c == 13:
                ws_sum.cell(tot_r, c, f"=SUM({col_ltr}5:{col_ltr}{tot_r-1})")
                ws_sum.cell(tot_r, c).number_format = "#,##0.00"
            else:
                ws_sum.cell(tot_r, c, f"=SUM({col_ltr}5:{col_ltr}{tot_r-1})")
                ws_sum.cell(tot_r, c).number_format = "#,##0"
            ws_sum.cell(tot_r, c).alignment = Alignment(horizontal="right" if c >= 13 else "center", vertical="center")

        for c in range(1, len(sum_headers) + 1):
            cell = ws_sum.cell(tot_r, c)
            cell.font = bold_font
            cell.fill = total_fill
            cell.border = total_border
        ws_sum.row_dimensions[tot_r].height = 24

        # Add clean footnote about duplicate suspects & owner counts
        note_r = tot_r + 2
        ws_sum.merge_cells(f"A{note_r}:N{note_r}")
        ws_sum.cell(
            note_r,
            1,
            "Note: Total Land (Sq. Yards) sums all parcel rows in 'All Gov Applications' (including flagged duplicate suspects & rejected rows so nothing is hidden). Filter 'All Gov Applications' by Status or Duplicate='NO' for net approved area. 'Unique Owners' reflects distinct owner names per village.",
        )
        ws_sum.cell(note_r, 1).font = Font(name="Calibri", size=9, italic=True, color="475569")
        ws_sum.cell(note_r, 1).alignment = Alignment(wrap_text=True, vertical="center")
        ws_sum.row_dimensions[note_r].height = 28

        # Embedded Bar Chart: Total Land (Sq. Yards) by Village
        if row_ptr > 5:
            chart = BarChart()
            chart.type = "col"
            chart.title = "Total Registered Land by Village (Sq. Yards)"
            chart.y_axis.title = "Sq. Yards"
            chart.x_axis.title = "Village"
            data_ref = Reference(ws_sum, min_col=13, min_row=4, max_row=row_ptr - 1)
            cats_ref = Reference(ws_sum, min_col=4, min_row=5, max_row=row_ptr - 1)
            chart.add_data(data_ref, titles_from_data=True)
            chart.set_categories(cats_ref)
            chart.series[0].graphicalProperties.solidFill = BLUE
            chart.legend = None
            chart.width = 20
            chart.height = 10
            ws_sum.add_chart(chart, f"A{note_r + 2}")

        ws_sum.freeze_panes = "A5"
        _auto_fit_columns(ws_sum, [13, 15, 18, 15, 16, 26, 13, 13, 11, 15, 11, 16, 20, 17])

        # ─────────────────────────────────────────────────────────────
        # Sheet 2: Landowner Summary (Owner-wise per Village)
        # ─────────────────────────────────────────────────────────────
        ws_own = wb.create_sheet("Landowner Summary")
        own_headers = [
            "District",
            "Mandal",
            "Village",
            "Assigned VRO ID",
            "Owner Full Name",
            "Parcels Owned",
            "Survey Numbers",
            "Total Land (Sq. Yards)",
            "Total Land (Acres)",
            "Has Duplicate Flag",
        ]
        _write_banner(
            ws_own,
            "Landowner-Wise Land Holdings (Under Each VRO / Village)",
            "Shows how many parcels and how much total land each landowner holds in a given village.",
            len(own_headers),
        )
        _write_headers(ws_own, own_headers, row_idx=4)

        owner_buckets: dict[tuple[str, str, str, str], dict] = {}
        for p in gov_props:
            ok = (p.district.strip().lower(), p.mandal.strip().lower(), p.village.strip().lower(), p.owner_full_name.strip().lower())
            vk = ok[:3]
            if ok not in owner_buckets:
                vro_id, _ = vro_by_village.get(vk, ("Unassigned", ""))
                owner_buckets[ok] = {
                    "district": p.district,
                    "mandal": p.mandal,
                    "village": p.village,
                    "vro_id": vro_id,
                    "owner": p.owner_full_name,
                    "surveys": [],
                    "has_dup": False,
                }
            owner_buckets[ok]["surveys"].append(p.survey_number)
            if p.is_duplicate_suspect:
                owner_buckets[ok]["has_dup"] = True

        orow = 5
        for idx, ok in enumerate(sorted(owner_buckets.keys())):
            info = owner_buckets[ok]
            fill = alt_fill if idx % 2 == 1 else PatternFill("solid", fgColor="FFFFFF")
            ws_own.cell(orow, 1, info["district"])
            ws_own.cell(orow, 2, info["mandal"])
            ws_own.cell(orow, 3, info["village"])
            ws_own.cell(orow, 4, info["vro_id"])
            ws_own.cell(orow, 5, info["owner"])
            ws_own.cell(
                orow,
                6,
                f"=COUNTIFS({app_sheet}!$B$5:$B${last_app_row},A{orow},"
                f"{app_sheet}!$C$5:$C${last_app_row},B{orow},"
                f"{app_sheet}!$D$5:$D${last_app_row},C{orow},"
                f"{app_sheet}!$F$5:$F${last_app_row},E{orow})",
            )
            ws_own.cell(orow, 7, ", ".join(info["surveys"]))
            ws_own.cell(
                orow,
                8,
                f"=SUMIFS({app_sheet}!$J$5:$J${last_app_row},"
                f"{app_sheet}!$B$5:$B${last_app_row},A{orow},"
                f"{app_sheet}!$C$5:$C${last_app_row},B{orow},"
                f"{app_sheet}!$D$5:$D${last_app_row},C{orow},"
                f"{app_sheet}!$F$5:$F${last_app_row},E{orow})",
            )
            ws_own.cell(orow, 9, f"=H{orow}/4840")
            ws_own.cell(orow, 10, "YES" if info["has_dup"] else "NO")

            for c in range(1, len(own_headers) + 1):
                cell = ws_own.cell(orow, c)
                cell.font = bold_font if c in {4, 5} else data_font
                cell.fill = PatternFill("solid", fgColor=RED_BG) if (c == 10 and info["has_dup"]) else fill
                cell.border = cell_border
                if c == 6:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                    cell.number_format = "#,##0"
                elif c == 8:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "#,##0.00"
                elif c == 9:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "0.0000"
                elif c == 10:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            ws_own.row_dimensions[orow].height = 22
            orow += 1

        ws_own.auto_filter.ref = f"A4:J{max(4, orow - 1)}"
        ws_own.freeze_panes = "A5"
        _auto_fit_columns(ws_own, [15, 18, 15, 16, 26, 13, 18, 20, 17, 17])

        # ─────────────────────────────────────────────────────────────
        # Sheet 3: All Gov Applications (Formula Source Table)
        # ─────────────────────────────────────────────────────────────
        ws_app = wb.create_sheet("All Gov Applications")
        app_headers = [
            "Application ID",
            "District",
            "Mandal",
            "Village",
            "Assigned VRO ID",
            "Owner Full Name",
            "Survey No",
            "Original Area",
            "Unit",
            "Area (Sq. Yards)",
            "Area (Acres)",
            "Workflow Status",
            "Duplicate Suspect",
            "Linked ML-DSA-65 ID",
        ]
        _write_banner(
            ws_app,
            "All Government Property Applications (Source Data)",
            "Live export from table `gov_property_registrations`. Area (Sq. Yards) & Area (Acres) are calculated via Excel formulas.",
            len(app_headers),
        )
        _write_headers(ws_app, app_headers, row_idx=4)

        for idx, p in enumerate(gov_props, start=5):
            vk = (p.district.strip().lower(), p.mandal.strip().lower(), p.village.strip().lower())
            vro_id, _ = vro_by_village.get(vk, ("Unassigned", ""))
            fill = alt_fill if idx % 2 == 0 else PatternFill("solid", fgColor="FFFFFF")
            try:
                area_num = float(p.land_area)
            except (TypeError, ValueError):
                area_num = 0.0

            ws_app.cell(idx, 1, p.application_id)
            ws_app.cell(idx, 2, p.district)
            ws_app.cell(idx, 3, p.mandal)
            ws_app.cell(idx, 4, p.village)
            ws_app.cell(idx, 5, vro_id)
            ws_app.cell(idx, 6, p.owner_full_name)
            ws_app.cell(idx, 7, p.survey_number)
            ws_app.cell(idx, 8, area_num)
            ws_app.cell(idx, 9, p.land_unit)
            ws_app.cell(idx, 10, _area_to_sq_yards_formula("H", "I", idx))
            ws_app.cell(idx, 11, f"=J{idx}/4840")
            ws_app.cell(idx, 12, p.workflow_status)
            ws_app.cell(idx, 13, "YES" if p.is_duplicate_suspect else "NO")
            ws_app.cell(idx, 14, p.linked_registry_id or "—")

            for c in range(1, len(app_headers) + 1):
                cell = ws_app.cell(idx, c)
                cell.font = bold_font if c == 1 else data_font
                cell.border = cell_border
                if c == 12:
                    if p.workflow_status == "APPROVED_DISTRICT":
                        cell.fill = PatternFill("solid", fgColor=GREEN_BG)
                    elif p.workflow_status == "REJECTED_DISTRICT":
                        cell.fill = PatternFill("solid", fgColor=RED_BG)
                    else:
                        cell.fill = PatternFill("solid", fgColor=WARN_BG)
                elif c == 13 and p.is_duplicate_suspect:
                    cell.fill = PatternFill("solid", fgColor=RED_BG)
                else:
                    cell.fill = fill

                if c in {8, 10}:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "#,##0.00"
                elif c == 11:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "0.0000"
                elif c in {12, 13}:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            ws_app.row_dimensions[idx].height = 21

        ws_app.auto_filter.ref = f"A4:N{max(4, last_app_row)}"
        ws_app.freeze_panes = "A5"
        _auto_fit_columns(ws_app, [18, 15, 18, 14, 15, 25, 11, 13, 12, 17, 14, 24, 15, 20])

        # ─────────────────────────────────────────────────────────────
        # Sheet 4: Signed PQC Land Records (`land_records` table)
        # ─────────────────────────────────────────────────────────────
        ws_pqc = wb.create_sheet("Signed PQC Land Records")
        pqc_headers = [
            "Registry ID",
            "District",
            "Mandal",
            "Village",
            "Survey No",
            "Owner Full Name",
            "Original Area",
            "Unit",
            "Area (Sq. Yards)",
            "Area (Acres)",
            "Verification Status",
        ]
        _write_banner(
            ws_pqc,
            "Verified ML-DSA-65 Signed Land Records (`land_records`)",
            "Kept separate from 'All Gov Applications' to prevent double counting.",
            len(pqc_headers),
        )
        _write_headers(ws_pqc, pqc_headers, row_idx=4)

        for idx, rec in enumerate(land_records, start=5):
            fill = alt_fill if idx % 2 == 0 else PatternFill("solid", fgColor="FFFFFF")
            try:
                area_num = float(rec.land_area)
            except (TypeError, ValueError):
                area_num = 0.0
            ws_pqc.cell(idx, 1, rec.registry_id)
            ws_pqc.cell(idx, 2, rec.district)
            ws_pqc.cell(idx, 3, rec.mandal)
            ws_pqc.cell(idx, 4, rec.village)
            ws_pqc.cell(idx, 5, rec.survey_number)
            ws_pqc.cell(idx, 6, rec.owner_full_name)
            ws_pqc.cell(idx, 7, area_num)
            ws_pqc.cell(idx, 8, rec.land_unit)
            ws_pqc.cell(idx, 9, _area_to_sq_yards_formula("G", "H", idx))
            ws_pqc.cell(idx, 10, f"=I{idx}/4840")
            ws_pqc.cell(idx, 11, rec.verification_status)

            for c in range(1, len(pqc_headers) + 1):
                cell = ws_pqc.cell(idx, c)
                cell.font = bold_font if c == 1 else data_font
                cell.fill = PatternFill("solid", fgColor=GREEN_BG) if (c == 11 and rec.verification_status == "VERIFIED") else fill
                cell.border = cell_border
                if c in {7, 9}:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "#,##0.00"
                elif c == 10:
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                    cell.number_format = "0.0000"
                elif c == 11:
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                else:
                    cell.alignment = Alignment(horizontal="left", vertical="center")
            ws_pqc.row_dimensions[idx].height = 21

        pqc_last = 4 + len(land_records)
        if land_records:
            ptot = pqc_last + 1
            ws_pqc.merge_cells(f"A{ptot}:H{ptot}")
            ws_pqc.cell(ptot, 1, "TOTAL (Verified PQC Land Records)")
            ws_pqc.cell(ptot, 1).alignment = Alignment(horizontal="right", vertical="center")
            ws_pqc.cell(ptot, 9, f"=SUM(I5:I{pqc_last})")
            ws_pqc.cell(ptot, 10, f"=I{ptot}/4840")
            ws_pqc.cell(ptot, 9).number_format = "#,##0.00"
            ws_pqc.cell(ptot, 10).number_format = "0.0000"
            ws_pqc.cell(ptot, 9).alignment = Alignment(horizontal="right", vertical="center")
            ws_pqc.cell(ptot, 10).alignment = Alignment(horizontal="right", vertical="center")
            for c in range(1, len(pqc_headers) + 1):
                cell = ws_pqc.cell(ptot, c)
                cell.font = bold_font
                cell.fill = total_fill
                cell.border = total_border
            ws_pqc.row_dimensions[ptot].height = 24

        ws_pqc.auto_filter.ref = f"A4:K{max(4, pqc_last)}"
        ws_pqc.freeze_panes = "A5"
        _auto_fit_columns(ws_pqc, [20, 18, 18, 15, 11, 28, 13, 12, 17, 14, 18])

        output_path.parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)

        # Print exact Python-verified summary totals for cross-checking
        print("SAVED:", output_path)
        for vk in sorted(village_keys.keys()):
            info = village_keys[vk]
            sq = sum(
                _area_to_sq_yards_py(p.land_area, p.land_unit)
                for p in gov_props
                if (p.district.strip().lower(), p.mandal.strip().lower(), p.village.strip().lower()) == vk
            )
            cnt = sum(
                1
                for p in gov_props
                if (p.district.strip().lower(), p.mandal.strip().lower(), p.village.strip().lower()) == vk
            )
            print(f"  {info['village']} ({info['vro_id']}): parcels={cnt}, unique_owners={len(info['owners'])}, sq_yards={sq:.2f}, acres={sq/4840:.4f}")
    return output_path


if __name__ == "__main__":
    out = BACKEND_DIR.parent / "reports" / "QuantumShield_VRO_Village_Land_Report.xlsx"
    generate_workbook(out)
