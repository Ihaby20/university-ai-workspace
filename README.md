# University AI Workspace

A Streamlit study workspace with Azure model chat, attachments, settings, memories, usage and downloadable files.

## Start
Install Python 3.11 or newer, then run `pip install -r requirements.txt` and `streamlit run app.py`.

In Settings, enter your Azure endpoint, API key and exact deployment names. The API version is optional for Azure OpenAI v1. Select Chat to start.

## Files and tools
Upload images, text and code files, PDFs, DOCX, XLSX and PPTX. PDF text is extracted from all pages and visuals are rendered for the first 12 pages. Split longer PDFs to analyze later page visuals. Image interpretation depends on the selected model.

The app uses the Azure Responses API for model tool calls. The model can use structured tools to summarize CSV/XLSX tables and create downloadable PDF, DOCX, XLSX, PPTX, CSV and text/code files. These tools do not provide a general shell or execute arbitrary code. Other uploaded formats are retained for download, with a notice when their contents cannot be interpreted. Tool calling requires a compatible Azure deployment.

## Phone and desktop
Open the same hosted app on either device. Each browser session starts with a separate workspace. Use Download workspace to save a JSON backup, then Restore workspace on the other device to transfer history and preferences. Download again after making changes. There is no automatic cloud sync. Backups can contain your conversations and attachments.

Connection details remain in the current session and must be entered again when starting a new session. Backups do not include the Azure API key.

Azure model requests can incur charges.
