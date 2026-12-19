"""Structured workspace tools for table analysis and downloadable files."""
import base64
import csv
import io
import json
import math
import mimetypes
import re
import statistics
from xml.sax.saxutils import escape

TOOLS = [
    {"type": "function", "function": {
        "name": "analyze_table",
        "description": "Analyze an uploaded CSV or XLSX table. XLSX can select a sheet by name.",
        "parameters": {"type": "object", "properties": {
            "filename": {"type": "string"}, "sheet": {"type": "string", "description": "Sheet name, or empty for the first sheet"},
            "operation": {"type": "string", "enum": ["preview", "summary"]}
        }, "required": ["filename", "sheet", "operation"], "additionalProperties": False}}},
    {"type": "function", "function": {
        "name": "create_file",
        "description": "Create a downloadable file. Supported extensions include txt, md, csv, json, html, code text, pdf, docx, xlsx and pptx. For xlsx provide CSV text. For pptx separate slides with a line containing --- and use the first line as the title.",
        "parameters": {"type": "object", "properties": {
            "filename": {"type": "string"}, "content": {"type": "string", "description": "File content as text, CSV for spreadsheets, or slide text for presentations"}
        }, "required": ["filename", "content"], "additionalProperties": False}}}
]

def make_file(filename, content):
    name = re.sub(r"[^\w .()-]", "_", filename.replace("\\", "/").split("/")[-1]).strip(" .")
    if not name or "." not in name:
        raise ValueError("A filename with an extension is required.")
    ext = name.rsplit(".", 1)[-1].lower()
    supported = {"pdf", "docx", "xlsx", "pptx", "txt", "md", "csv", "tsv", "json", "html", "xml",
                 "yaml", "yml", "py", "js", "ts", "tsx", "jsx", "css", "sql", "log", "tex", "r",
                 "ipynb", "sh", "java", "c", "cpp", "h"}
    if ext not in supported:
        raise ValueError("This output format is not supported.")
    out = io.BytesIO()
    if ext == "pdf":
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        styles = getSampleStyleSheet()
        story = []
        for line in content.splitlines():
            story.append(Paragraph(escape(line) or "&#160;", styles["BodyText"]))
            story.append(Spacer(1, 4))
        SimpleDocTemplate(out).build(story or [Paragraph(" ", styles["BodyText"])])
    elif ext == "docx":
        from docx import Document
        doc = Document()
        for line in content.splitlines():
            doc.add_paragraph(line)
        doc.save(out)
    elif ext == "xlsx":
        from openpyxl import Workbook
        workbook = Workbook()
        for row in csv.reader(io.StringIO(content)):
            workbook.active.append(row)
        workbook.save(out)
    elif ext == "pptx":
        from pptx import Presentation
        deck = Presentation()
        for part in content.split("\n---\n"):
            lines = part.strip().splitlines()
            slide = deck.slides.add_slide(deck.slide_layouts[1])
            slide.shapes.title.text = lines[0] if lines else "Slide"
            slide.placeholders[1].text = "\n".join(lines[1:])
        deck.save(out)
    else:
        out.write(content.encode("utf-8"))
    data = out.getvalue()
    return {"name": name, "mime": mimetypes.guess_type(name)[0] or "application/octet-stream",
            "raw": base64.b64encode(data).decode("ascii"), "generated": True}

def analyze_table(attachments, filename, sheet, operation):
    found = next((f for f in reversed(attachments) if f["name"] == filename), None)
    if not found:
        raise ValueError("Attachment not found.")
    if "sheets" in found:
        sheets = found["sheets"]
        rows = sheets.get(sheet) if sheet else next(iter(sheets.values()), [])
        if rows is None:
            raise ValueError("Sheet not found.")
    elif "table" in found:
        rows = found["table"]
    elif "text" in found and filename.lower().endswith((".csv", ".tsv")):
        rows = list(csv.reader(io.StringIO(found["text"]), delimiter="\t" if filename.lower().endswith(".tsv") else ","))
    elif found.get("generated") and filename.lower().endswith(".xlsx"):
        from openpyxl import load_workbook
        book = load_workbook(io.BytesIO(base64.b64decode(found["raw"])), read_only=True, data_only=True)
        try:
            ws = book[sheet] if sheet else book.active
            rows = list(ws.values)
        finally:
            book.close()
    else:
        raise ValueError("Only CSV, TSV and XLSX tables can be analyzed.")
    if not rows:
        return {"rows": 0}
    if operation == "preview":
        return {"rows": len(rows) - 1, "preview": rows[:31]}
    if operation != "summary":
        raise ValueError("Unknown operation.")
    columns = []
    for i, header in enumerate(rows[0]):
        values = [str(row[i]).strip() for row in rows[1:] if len(row) > i and row[i] is not None and str(row[i]).strip()]
        numbers = []
        for value in values:
            try:
                n = float(value)
                if math.isfinite(n):
                    numbers.append(n)
            except ValueError:
                pass
        item = {"column": str(header), "nonempty": len(values)}
        if numbers:
            item.update(numeric_count=len(numbers), min=min(numbers), max=max(numbers),
                        mean=statistics.mean(numbers), median=statistics.median(numbers))
        columns.append(item)
    return {"rows": len(rows) - 1, "columns": columns}

def execute(name, arguments, attachments, generated):
    args = json.loads(arguments)
    if name == "analyze_table":
        return analyze_table(attachments + generated, args["filename"], args.get("sheet", ""), args["operation"])
    if name == "create_file":
        file = make_file(args["filename"], args["content"])
        generated.append(file)
        return {"created": file["name"], "download_available": True}
    raise ValueError("Unknown workspace tool.")
