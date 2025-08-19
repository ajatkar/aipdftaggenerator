import logging
import streamlit as st
import requests
import tempfile
import os
import json

# -------------------------------------------------
# Setup logging
# -------------------------------------------------
LOG_FILE = "app1.log"
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)



FASTAPI_URL = "http://localhost:8000/analyze_pdfs"

st.title("📂 Investment PDF Analyzer")
st.write("Upload multiple PDF files to analyze their investment content.")

# File uploader
uploaded_files = st.file_uploader("Choose PDF files", type=["pdf"], accept_multiple_files=True)

if uploaded_files and st.button("Analyze PDFs"):
    results = []
    temp_files = []

    try:
        files_to_send = []
        for uploaded_file in uploaded_files:
            # Save uploaded file to temp file
            tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
            tmp.write(uploaded_file.read())
            tmp.flush()
            tmp.close()  # ✅ close immediately so Windows doesn’t lock it
            temp_files.append(tmp.name)

            # ✅ Read into memory and close
            with open(tmp.name, "rb") as f:
                file_bytes = f.read()
                files_to_send.append(
                    ("files", (os.path.basename(uploaded_file.name), file_bytes, "application/pdf"))
                )

        # Call FastAPI backend
        response = requests.post(FASTAPI_URL, files=files_to_send)

        if response.status_code == 200:
            results = response.json()
        else:
            st.error(f"Error from backend: {response.text}")

    finally:
        # ✅ Cleanup temp files
        for tmp in temp_files:
            if os.path.exists(tmp):
                os.unlink(tmp)

    # Show results
    if results:
        st.subheader("📊 Analysis Results")
        for result in results:
            st.write(f"**File:** {result['filename']}")
            try:
                text = result["analysis"]

                # Remove the unwanted line
                text = text.split("Let me know")[0].strip()

                investment_tags = []
                keywords = []

                lines = text.splitlines()
                current_section = None

                for line in lines:
                    line = line.strip()
                    if line.startswith("**Investment Tags"):
                        current_section = "tags"
                    elif line.startswith("**Keywords"):
                        current_section = "keywords"
                    elif line.startswith("*"):
                        item = line.lstrip("* ").strip()
                        if current_section == "tags":
                            investment_tags.append(item)
                        elif current_section == "keywords":
                            keywords.append(item)

                st.write("Investment Tags:", investment_tags)
                st.write("Keywords:", keywords)
                #st.write(result["analysis"])
                #st.write("amol")
                analysis = json.loads(result["analysis"])
                if analysis.get("investmenttag"):
                    st.success("✅ This is a investmentrelated document")
                    st.success("Document Tags: ", analysis.get("investmenttag", []))
                    st.write("**Keywords:**", analysis.get("keywords", []))
                else:
                    st.warning("⚠️ Uploaded document is not a investmentrelated document")
                    st.write("🔤 Hindi Translation:")
                    st.write(analysis.get("translation", ""))
            except Exception as e:
                logger.error(f"❌ Error processing : {e}", exc_info=True)
                st.error("Could not parse backend response")
                st.text(result["analysis"])
