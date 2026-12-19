"""Read attachments and format Azure chat-completion inputs."""
import base64
import csv
import io
import json
import zipfile
import xml.etree.ElementTree as ET

IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}
TEXT_TYPES = {"txt", "csv", "tsv", "md", "html", "htm", "xml", "json", "jsonl", "yaml", "yml",
              "py", "js", "ts", "tsx", "jsx", "css", "sql", "log", "tex", "r", "ipynb", "sh", "java", "c", "cpp", "h"}
PDF_IMAGE_LIMIT = 12

def extension(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""

def pdf_pages(data):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    text = "\n\n".join(f"Page {i + 1}\n{page.extract_text() or ''}" for i, page in enumerate(reader.pages))
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    images = []
    try:
        for i in range(min(len(pdf), PDF_IMAGE_LIMIT)):
            page = pdf[i]
            try:
                width, height = page.get_size()
                bitmap = page.render(scale=min(2, 1400 / max(width, height)))
                try:
                    output = io.BytesIO()
                    bitmap.to_pil().save(output, format="PNG")
                    images.append({"mime": "image/png", "data": base64.b64encode(output.getvalue()).decode("ascii")})
                finally:
                    bitmap.close()
            finally:
                page.close()
        count = len(pdf)
    finally:
        pdf.close()
    return text, images, count

def read_file(file):
    name = file.name
    data = file.getvalue()
    ext = extension(name)
    result = {"name": name, "raw": base64.b64encode(data).decode("ascii")}
    if ext in TEXT_TYPES:
        result["text"] = data.decode("utf-8-sig", errors="replace")
        if ext in ("csv", "tsv"):
            result["table"] = list(csv.reader(io.StringIO(result["text"]), delimiter="\t" if ext == "tsv" else ","))
    elif ext == "pdf":
        text, images, count = pdf_pages(data)
        result.update(text=text, images=images)
        if count > PDF_IMAGE_LIMIT:
            result["note"] = f"All extracted text included. Visuals cover the first {PDF_IMAGE_LIMIT} of {count} pages. Split the PDF to inspect later visuals."
    elif ext == "docx":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        result["text"] = "\n".join("".join(p.itertext()) for p in root.findall(".//w:p", ns))
    elif ext == "xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            sheets = {}
            for sheet in workbook:
                sheets[sheet.title] = [[str(v) if v is not None else "" for v in row] for row in sheet.values]
            result["sheets"] = sheets
            result["text"] = "\n\n".join(name + "\n" + "\n".join("\t".join(row) for row in rows)
                                                  for name, rows in sheets.items())
        finally:
            workbook.close()
    elif ext == "pptx":
        from pptx import Presentation
        deck = Presentation(io.BytesIO(data))
        result["text"] = "\n\n".join(f"Slide {i + 1}\n" + "\n".join(shape.text for shape in slide.shapes if shape.has_text_frame)
                                              for i, slide in enumerate(deck.slides))
    elif ext in IMAGE_TYPES:
        # Convert animated GIFs to a single PNG frame for image input.
        if ext == "gif":
            from PIL import Image
            output = io.BytesIO()
            with Image.open(io.BytesIO(data)) as image:
                image.convert("RGB").save(output, format="PNG")
            result["image"] = base64.b64encode(output.getvalue()).decode("ascii")
            result["mime"] = "image/png"
        else:
            result["image"] = result["raw"]
            result["mime"] = IMAGE_TYPES[ext]
    else:
        result["note"] = "This format is stored for download, but its contents cannot be interpreted by this app."
    return result

def format_messages(rows, instructions, memories):
    result = []
    system = instructions.strip()
    if memories:
        system += "\nSaved study notes about the user:\n" + "\n".join(memories)
    system += "\nUse the available workspace tools to analyze tables and create downloadable files when requested. Ask for clarification if a file cannot be interpreted."
    result.append({"role": "system", "content": system.strip()})
    for row in rows:
        text = row["content"] or ""
        images = []
        for f in json.loads(row["files"]):
            if f.get("generated"):
                text += "\nGenerated file: " + f["name"]
                continue
            text += "\n\nAttachment: " + f["name"]
            if "text" in f:
                text += "\n" + f["text"]
            if f.get("note"):
                text += "\n" + f["note"]
            image_data = list(f.get("images", []))
            if "image" in f:
                mime = f.get("mime") or IMAGE_TYPES.get(extension(f["name"]))
                if mime:
                    image_data.append({"mime": mime, "data": f["image"]})
            for image in image_data:
                images.append({"type": "image_url", "image_url": {"url": "data:" + image["mime"] + ";base64," + image["data"]}})
        content = ([{"type": "text", "text": text or "Please examine the attached image."}, *images] if images else text)
        result.append({"role": row["role"], "content": content})
    return result
