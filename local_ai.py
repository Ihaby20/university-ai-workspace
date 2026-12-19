"""Read workspace attachments and format Azure chat-completion inputs."""
import base64
import io
import json
import zipfile
import xml.etree.ElementTree as ET

IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}

def extension(name):
    return name.rsplit(".", 1)[-1].lower()

def read_file(file):
    name = file.name
    data = file.getvalue()
    ext = extension(name)
    result = {"name": name}
    if ext in ("txt", "csv", "md"):
        result["text"] = data.decode("utf-8-sig", errors="replace")
    elif ext == "pdf":
        from pypdf import PdfReader
        result["text"] = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        if not result["text"].strip():
            raise ValueError(f"{name} has no extractable text. Upload screenshots of its pages instead.")
    elif ext == "docx":
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            root = ET.fromstring(archive.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        result["text"] = "\n".join("".join(p.itertext()) for p in root.findall(".//w:p", ns))
    elif ext in IMAGE_TYPES:
        result["image"] = base64.b64encode(data).decode("ascii")
        result["mime"] = IMAGE_TYPES[ext]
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
        text = row["content"] or ""
        images = []
        for f in json.loads(row["files"]):
            if "text" in f:
                text += "\n\nAttachment: " + f["name"] + "\n" + f["text"]
            if "image" in f:
                # Older saved attachments contain only the filename and base64 data.
                mime = f.get("mime") or IMAGE_TYPES.get(extension(f["name"]))
                if not mime:
                    raise ValueError("Unsupported image format: " + f["name"])
                images.append({"type": "image_url", "image_url": {
                    "url": "data:" + mime + ";base64," + f["image"]
                }})
        content = ([{"type": "text", "text": text or "Please examine the attached image."}, *images]
                   if images else text)
        result.append({"role": row["role"], "content": content})
    return result
