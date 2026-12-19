import base64
import io
import json
import zipfile
import xml.etree.ElementTree as ET

def read_file(file):
    name = file.name
    data = file.getvalue()
    ext = name.rsplit(".", 1)[-1].lower()
    result = {"name": name}
    if ext in ("txt", "csv", "md"):
        result["text"] = data.decode("utf-8", errors="replace")
    elif ext == "pdf":
        from pypdf import PdfReader
        result["text"] = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
    elif ext == "docx":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        result["text"] = "\n".join("".join(p.itertext()) for p in root.findall(".//w:p", ns))
    elif ext in ("png", "jpg", "jpeg", "webp"):
        result["image"] = base64.b64encode(data).decode()
    else:
        raise ValueError("Unsupported file type")
    return result

def format_messages(rows, instructions, memories):
    result = []
    system = instructions.strip()
    if memories:
        system += "\nSaved study notes about the user:\n" + "\n".join(memories)
    if system.strip():
        result.append({"role": "system", "content": system.strip()})
    for row in rows:
        content = row["content"]
        images = []
        for f in json.loads(row["files"]):
            if "text" in f:
                content += "\n\nAttachment: " + f["name"] + "\n" + f["text"]
            if "image" in f:
                images.append(f["image"])
        msg = {"role": row["role"], "content": content}
        if images:
            msg["images"] = images
        result.append(msg)
    return result
