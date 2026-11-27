"""Generate the demo data files:
    data/circulars/*.pdf          <- rendered from data/circulars/source/*.txt
    data/control_register.xlsx    <- from CONTROLS below
    data/test_files/*.pdf         <- extra circulars from data/test_files/source/*.txt,
                                     plus edge cases (scanned, duplicate, not a PDF)

Run from the repo root:  python scripts/make_sample_data.py
Safe to re-run: files are overwritten.
"""
import re
import shutil
from pathlib import Path

from fpdf import FPDF
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT / "data" / "circulars" / "source"
PDF_DIR = ROOT / "data" / "circulars"
XLSX_PATH = ROOT / "data" / "control_register.xlsx"
TEST_DIR = ROOT / "data" / "test_files"

SAMPLE_BANNER = "SAMPLE - NOT AN OFFICIAL REGULATORY DOCUMENT - FOR DEMO ONLY"
CLAUSE_HEADING = re.compile(r"^(Section\s+\d+(\(\d+\))?|\d+(\.\d+)*\.?)\s+\S")

# Control register (mock). Owners must match users seeded in backend/app/services/seed.py
CONTROL_HEADERS = ["Control ID", "Control Name", "Description", "Owner", "System", "Frequency", "Linked Policy"]
CONTROLS = [
    ("CTRL-IT-014", "SIEM Alert Escalation",
     "P1/P2 security alerts are auto-escalated from the SIEM to the CISO and SOC lead within 1 hour.",
     "Rahul Verma", "Splunk SIEM", "Continuous", "IS-POL-07"),
    ("CTRL-IT-020", "Security Log Retention",
     "Security logs of production ICT systems are retained in the SIEM for 90 days.",
     "Rahul Verma", "Splunk SIEM", "Continuous", "IS-POL-01"),
    ("CTRL-IT-031", "Annual External VAPT",
     "External VAPT of internet-facing and critical systems is performed once per financial year.",
     "Rahul Verma", "Qualys / external auditor", "Annual", "IS-POL-01"),
    ("CTRL-IT-040", "Cyber Crisis Management Plan Review",
     "The CCMP is reviewed and re-approved by the Board annually and tested through a tabletop exercise.",
     "Meera Shah", "GRC (Archer)", "Annual", "IS-POL-07"),
    ("CTRL-IT-045", "Incident Root Cause Analysis",
     "RCA is completed for every P1 incident within 30 days of closure and tracked in ServiceNow.",
     "Rahul Verma", "ServiceNow", "Per incident", "IS-POL-07"),
    ("CTRL-KYC-005", "Periodic Re-KYC Scheduler",
     "Monthly job flags customers due for KYC updation based on risk category (High: 3 years).",
     "Anita Rao", "Core Banking (Finacle)", "Monthly", "KYC-POL-02"),
    ("CTRL-KYC-011", "V-CIP Recording Storage",
     "V-CIP session recordings are stored with access restricted to KYC Operations and retained for 3 years.",
     "Anita Rao", "V-CIP Platform", "Continuous", "KYC-POL-02"),
    ("CTRL-KYC-016", "Beneficial Owner Identification",
     "Beneficial owners holding more than 25 percent are captured during onboarding of non-individual customers.",
     "Anita Rao", "CRM (Salesforce)", "Per onboarding", "KYC-POL-02"),
    ("CTRL-DP-003", "Consent Capture and Notice",
     "Consent notice describing data and purpose is displayed and consent is logged before data collection.",
     "Suresh Iyer", "Consent Manager", "Per transaction", "DP-POL-03"),
    ("CTRL-DP-009", "Personal Data Breach Response",
     "Suspected personal data breaches are logged and routed to the DPO for investigation.",
     "Suresh Iyer", "ServiceNow", "Per incident", "DP-POL-03"),
    ("CTRL-DP-012", "Data Retention and Purge",
     "Customer records older than the retention period are purged in a quarterly cycle.",
     "Suresh Iyer", "Data Lake", "Quarterly", "DR-POL-05"),
    ("CTRL-TP-002", "Vendor Contract Security Clauses",
     "Legal and Risk verify security, incident notification and audit clauses in technology vendor contracts.",
     "Meera Shah", "GRC (Archer)", "Per contract", "TPR-POL-04"),
]


class CircularPDF(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 9)
        self.set_text_color(200, 0, 0)
        self.cell(0, 6, SAMPLE_BANNER, align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.ln(2)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, f"Sample prepared for the ComplyX demo - page {self.page_no()}", align="C")


def parse_source(path: Path) -> tuple[dict[str, str], list[str]]:
    head, body = path.read_text(encoding="utf-8").split("---", 1)
    meta = {}
    for line in head.strip().splitlines():
        key, value = line.split(":", 1)
        meta[key.strip().lower()] = value.strip()
    return meta, body.strip().splitlines()


def render_pdf(src: Path, out_dir: Path = PDF_DIR) -> Path:
    meta, lines = parse_source(src)
    pdf = CircularPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, f"Regulator: {meta['regulator']}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Ref. No.: {meta['ref']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Date: {meta['date']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 14)
    pdf.multi_cell(0, 7, meta["title"], new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)

    for line in lines:
        line = line.strip()
        if not line:
            pdf.ln(2)
            continue
        is_heading = bool(CLAUSE_HEADING.match(line)) and len(line) < 80
        pdf.set_font("Helvetica", "B" if is_heading else "", 11 if is_heading else 10.5)
        pdf.multi_cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")

    out = out_dir / f"{src.stem}.pdf"
    pdf.output(str(out))
    return out


def build_control_register() -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Control Register"
    ws.append(CONTROL_HEADERS)
    for row in CONTROLS:
        ws.append(list(row))

    header_fill = PatternFill("solid", fgColor="1E2A4A")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
    for col, width in zip("ABCDEFG", (14, 34, 70, 16, 24, 16, 14)):
        ws.column_dimensions[col].width = width
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    wb.save(XLSX_PATH)
    return XLSX_PATH


def build_edge_cases() -> list[Path]:
    """Files that the upload screen must refuse with a clear message."""
    from PIL import Image, ImageDraw  # Pillow is installed with fpdf2

    # 1. Scanned circular: the page is a picture, so there is no text to extract -> 422
    img = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(["SAMPLE - SCANNED CIRCULAR", "Regulator: RBI",
                              "1. REs shall report incidents within 6 hours."]):
        draw.text((100, 120 + i * 60), line, fill="black")
    png = TEST_DIR / "_scan.png"
    img.save(png)
    pdf = FPDF(format="A4")
    pdf.add_page()
    pdf.image(str(png), x=0, y=0, w=210)
    scanned = TEST_DIR / "08_scanned_image_only.pdf"
    pdf.output(str(scanned))
    png.unlink()

    # 2. Same bytes as an existing sample -> 409 duplicate
    dup = TEST_DIR / "09_duplicate_of_01.pdf"
    shutil.copyfile(PDF_DIR / "01_rbi_kyc_amendment.pdf", dup)

    # 3. A text file renamed to .pdf -> 422 unreadable
    fake = TEST_DIR / "10_not_really_a_pdf.pdf"
    fake.write_text("This is plain text, not a PDF.", encoding="utf-8")
    return [scanned, dup, fake]


if __name__ == "__main__":
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    for src in sorted(SRC_DIR.glob("*.txt")):
        print("PDF  ->", render_pdf(src).relative_to(ROOT))
    print("XLSX ->", build_control_register().relative_to(ROOT), f"({len(CONTROLS)} controls)")
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    for src in sorted((TEST_DIR / "source").glob("*.txt")):
        print("TEST ->", render_pdf(src, TEST_DIR).relative_to(ROOT))
    for path in build_edge_cases():
        print("EDGE ->", path.relative_to(ROOT))
