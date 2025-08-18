import logging
from fastapi import FastAPI, UploadFile, File
from typing import List
import fitz  # PyMuPDF
import os
from groq import Groq

# -------------------------------------------------
# Setup logging
# -------------------------------------------------
LOG_FILE = "app.log"
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger(__name__)

# -------------------------------------------------
# FastAPI app
# -------------------------------------------------
app = FastAPI()

# Initialize Groq client (replace with your actual key)
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

@app.post("/analyze_pdfs")
async def analyze_pdfs(files: List[UploadFile] = File(...)):
    results = []
    for file in files:
        logger.info(f"📂 Processing file: {file.filename}")
        try:
            # Extract text from PDF
            doc = fitz.open(stream=await file.read(), filetype="pdf")
            text = ""
            for page in doc:
                text += page.get_text("text")

            if not text.strip():
                logger.warning(f"⚠️ No text found in {file.filename}")
                results.append({
                    "filename": file.filename,
                    "analysis": '{"investmentrelated": false, "translation": "Empty PDF"}'
                })
                continue

            logger.debug(f"Extracted {len(text)} chars from {file.filename}")

            # Send request to Groq with timeout
            prompt = f"""
            You are a very good investment advisor.
            Task: Decide if this document is investment related only if it contains any data related to stock market.
            If investment related, extract main investment tags in investmenttag json list and keywords in keywords json list.
            If not investment related, translate the content into Hindi.

            Document:
            {text[:3000]}  # limit to avoid very large inputs
            """

            logger.info(f"🔗 Sending request to Groq for {file.filename} (timeout=30s)")

            response = client.chat.completions.create(
                model="gemma2-9b-it",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=800,
                timeout=30  # ⏱️ 30 seconds max
            )

            analysis = response.choices[0].message.content
            logger.debug(f"Groq response for {file.filename}: {analysis[:700]}...")

            results.append({
                "filename": file.filename,
                "analysis": analysis
            })

        except Exception as e:
            logger.error(f"❌ Error processing {file.filename}: {e}", exc_info=True)
            results.append({
                "filename": file.filename,
                "analysis": f"Error: {str(e)}"
            })

    return results
