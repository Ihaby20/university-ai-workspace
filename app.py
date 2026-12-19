import json
import base64
import mimetypes
from datetime import datetime, timezone
import streamlit as st
import storage as db
from azure_models import deployments, respond, connection, validate_endpoint
from local_ai import read_file, format_messages

st.set_page_config(page_title="University AI", page_icon="🎓", layout="wide")
prefs = db.pref("settings", {})
models = deployments()
if "chat" not in st.session_state:
    st.session_state.chat = None
if "upload_key" not in st.session_state:
    st.session_state.upload_key = 0

def new_chat():
    st.session_state.chat = None
    st.session_state.upload_key += 1

with st.sidebar:
    st.title("🎓 University AI")
    st.caption("Personal workspace")
    page = st.radio("Workspace", ["Chat", "Usage", "Settings"], label_visibility="collapsed")
    if st.button("＋ New chat", use_container_width=True):
        new_chat()
        st.rerun()
    search = st.text_input("Search conversations")
    chats = db.query("SELECT * FROM chats ORDER BY updated DESC")
    for chat in chats:
        if search and search.casefold() not in chat["title"].casefold():
            contents = db.query("SELECT content FROM messages WHERE chat_id=?", (chat["id"],))
            if not any(search.casefold() in r["content"].casefold() for r in contents):
                continue
        if st.button(chat["title"], key=chat["id"], use_container_width=True):
            st.session_state.chat = chat["id"]
            st.session_state.upload_key += 1
            st.rerun()
    st.divider()
    st.caption("Workspace backup")
    st.download_button("Download workspace", db.export_workspace(), "university-ai-workspace.json", "application/json", use_container_width=True)
    backup = st.file_uploader("Restore workspace", type=["json"], key="restore")
    if backup is not None and st.button("Import backup", use_container_width=True):
        try:
            db.import_workspace(backup.getvalue())
            st.success("Workspace imported.")
        except (ValueError, TypeError, KeyError) as exc:
            st.error("Could not import this workspace backup.")
    st.caption("Download a backup before closing the session. Restore it on your other device.")

if page == "Settings":
    st.title("Settings")
    st.subheader("Azure models")
    current = connection()
    st.caption("Connection details entered here are kept in this browser session's server memory.")
    with st.form("azure_connection_form", clear_on_submit=False):
        endpoint = st.text_input("Azure endpoint", current.get("endpoint", ""),
                                 placeholder="https://your-resource.openai.azure.com")
        key = st.text_input("Azure API key", type="password",
                            placeholder="Leave blank to keep the current key")
        sol = st.text_input("GPT 6 Sol deployment name", current.get("sol", ""))
        astra = st.text_input("GPT Astra deployment name", current.get("astra", ""))
        version = st.text_input("API version (optional)", current.get("version", ""),
                                help="Leave blank for the Azure OpenAI v1 API.")
        if st.form_submit_button("Connect Azure models"):
            try:
                endpoint = validate_endpoint(endpoint)
                if not (key.strip() or current.get("key")):
                    raise ValueError("Enter your Azure API key.")
                if not (sol.strip() or astra.strip()):
                    raise ValueError("Enter at least one deployment name.")
                st.session_state.azure_connection = dict(endpoint=endpoint,
                    key=key.strip() or current.get("key"), version=version.strip(),
                    sol=sol.strip(), astra=astra.strip())
                st.success("Connection settings saved for this session. Send a chat message to verify the model.")
            except ValueError as exc:
                st.error(str(exc))
    st.subheader("Workspace preferences")
    with st.form("preferences"):
        default = st.selectbox("Default model", list(models) or ["Unconfigured"],
                               index=list(models).index(prefs["model"]) if prefs.get("model") in models else 0)
        instructions = st.text_area("Custom instructions", prefs.get("instructions", ""))
        language = st.text_input("Preferred language", prefs.get("language", "English"))
        memory = st.checkbox("Include saved memories in requests", prefs.get("memory", False))
        if st.form_submit_button("Save settings"):
            db.save_pref("settings", dict(model=default, instructions=instructions, language=language, memory=memory))
            st.success("Settings saved.")
    st.subheader("Personal memories")
    with st.form("memory"):
        content = st.text_area("Add a memory", max_chars=2000)
        if st.form_submit_button("Save memory") and content.strip():
            db.query("INSERT INTO memories VALUES(?,?)", (db.uid(), content.strip()))
            st.rerun()
    for memory in db.query("SELECT * FROM memories"):
        st.write(memory["content"])
        if st.button("Delete memory", key=memory["id"]):
            db.query("DELETE FROM memories WHERE id=?", (memory["id"],))
            st.rerun()
    st.stop()

if page == "Usage":
    st.title("Usage")
    st.caption("Token counts reported by Azure for completed responses.")
    rows = db.query("SELECT * FROM usage ORDER BY created DESC")
    a,b,c = st.columns(3)
    a.metric("Requests", len(rows))
    b.metric("Input tokens", sum(r["input"] for r in rows))
    c.metric("Output tokens", sum(r["output"] for r in rows))
    if rows:
        st.dataframe(rows, use_container_width=True)
    st.stop()

st.title("What are we learning today?")
st.caption("Your personal workspace for studying, research, and code.")
if not models:
    st.info("Open Settings → Azure models to enter your connection details.")
model = st.selectbox("Model", list(models) or ["Unconfigured"],
                     index=list(models).index(prefs["model"]) if prefs.get("model") in models else 0)
effort = st.selectbox("Thinking effort", ["Model default", "Low", "Medium", "High", "Xhigh"])
chat_id = st.session_state.chat
if chat_id:
    current = db.query("SELECT * FROM chats WHERE id=?", (chat_id,))
    if current:
        with st.expander("Conversation options"):
            title = st.text_input("Title", current[0]["title"], max_chars=100)
            if st.button("Rename") and title.strip():
                db.query("UPDATE chats SET title=? WHERE id=?", (title.strip(), chat_id))
                st.rerun()
            confirmed = st.checkbox("Confirm deletion")
            if st.button("Delete conversation", disabled=not confirmed):
                db.delete_chat(chat_id)
                new_chat()
                st.rerun()
rows = db.query("SELECT * FROM messages WHERE chat_id=? ORDER BY rowid", (chat_id,)) if chat_id else []
for row in rows:
    with st.chat_message(row["role"]):
        st.markdown(row["content"])
        for i, f in enumerate(json.loads(row["files"])):
            st.caption(("Generated file: " if f.get("generated") else "Attachment: ") + f["name"])
            raw = f.get("raw") or f.get("image")
            if raw:
                st.download_button("Download " + f["name"], base64.b64decode(raw), file_name=f["name"],
                    mime=f.get("mime") or mimetypes.guess_type(f["name"])[0] or "application/octet-stream",
                    key=f"download_{row['id']}_{i}")
            if f.get("note"):
                st.caption(f["note"])

files = st.file_uploader("Attachments", accept_multiple_files=True,
                         key="files_" + str(st.session_state.upload_key))
st.caption("Images, PDFs, Office files, spreadsheets and text can be read. Other formats can be stored and downloaded.")

retry = False
if rows and rows[-1]["role"] == "user":
    retry = st.button("Retry response")
prompt = st.chat_input("Ask anything about your studies…", disabled=not bool(models))
if prompt:
    try:
        attachments = [read_file(f) for f in files]
        for attachment in attachments:
            if attachment.get("note"):
                st.warning(attachment["name"] + " — " + attachment["note"])
    except Exception as exc:
        st.error("Could not read an attachment: " + str(exc))
        st.stop()
    if not chat_id:
        chat_id = db.new_chat(prompt[:70])
        st.session_state.chat = chat_id
    db.add_message(chat_id, "user", prompt, attachments)
    with st.chat_message("user"):
        st.markdown(prompt)
if prompt or (retry and models):
    rows = db.query("SELECT * FROM messages WHERE chat_id=? ORDER BY rowid", (chat_id,))
    instructions = prefs.get("instructions", "")
    if prefs.get("language"):
        instructions += "\nRespond in " + prefs["language"] + "."
    memories = [r["content"] for r in db.query("SELECT content FROM memories")] if prefs.get("memory") else []
    messages = format_messages(rows, instructions, memories)
    available = [f for row in rows for f in json.loads(row["files"])]
    generated = []
    def record(inp, out):
        db.query("INSERT INTO usage VALUES(?,?,?,?,?)", (db.uid(), model, inp, out, db.now()))
    try:
        with st.chat_message("assistant"):
            answer = st.write_stream(respond(models[model], messages, effort, record, available, generated))
        if answer or generated:
            db.add_message(chat_id, "assistant", str(answer) if answer else "Your files are ready to download.", generated)
        st.session_state.upload_key += 1
        st.rerun()
    except Exception as exc:
        st.error("Azure request failed (" + type(exc).__name__ + "). Check the deployment and supported model options.")
