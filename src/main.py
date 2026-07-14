"""
Local AI Document Organizer

A privacy-first PDF organizer using local LLMs (LM Studio compatible).

Author: Kita Digital
License: MIT
"""

from pathlib import Path
import json
import logging
import shutil
import re
import time

import requests
import fitz  # PyMuPDF
import pikepdf


# ============================================================
# CONFIGURATION
# ============================================================

SOURCE_DIR = Path("./input")
OUTPUT_DIR = Path("./knowledge_base")
BACKUP_DIR = Path("./backup")

LLM_ENDPOINT = "http://localhost:1234/v1/chat/completions"
LLM_MODEL = "local-model"

DRY_RUN = True
KEEP_ORIGINALS = True
WRITE_METADATA = True

REQUEST_TIMEOUT = 120


VALID_CATEGORIES = {
    "projects",
    "research",
    "education",
    "law",
    "archive",
    "private",
    "uncategorized",
}


# ============================================================
# LOGGING
# ============================================================

Path("logs").mkdir(exist_ok=True)

logging.basicConfig(
    filename="logs/organizer.log",
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)


# ============================================================
# SECURITY HELPERS
# ============================================================

def sanitize_filename(name: str) -> str:
    """
    Removes dangerous characters from filenames.
    """

    name = Path(name).name

    name = re.sub(
        r"[^a-zA-Z0-9äöüÄÖÜß_\-\. ]",
        "",
        name
    )

    name = name.replace(" ", "_")

    if not name.lower().endswith(".pdf"):
        name += ".pdf"

    return name[:120]


def validate_category(category: str) -> str:

    if category in VALID_CATEGORIES:
        return category

    return "uncategorized"


# ============================================================
# PDF HANDLING
# ============================================================

def extract_text(pdf_path: Path) -> str:

    try:
        doc = fitz.open(pdf_path)

        text = ""

        for page in doc:
            text += page.get_text()

        doc.close()

        return text.strip()

    except Exception as e:
        logger.error(
            f"PDF reading failed {pdf_path}: {e}"
        )

        return ""


# ============================================================
# LLM
# ============================================================

def ask_llm(text: str) -> dict:

    prompt = f"""
You are a document classification assistant.

Return ONLY valid JSON.

Schema:

{{
"category": "projects|research|education|law|archive|private|uncategorized",
"title": "filename_without_path.pdf",
"summary": "maximum 200 characters"
}}

Document:

{text[:3000]}
"""


    payload = {
        "model": LLM_MODEL,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.1
    }


    for attempt in range(3):

        try:

            response = requests.post(
                LLM_ENDPOINT,
                json=payload,
                timeout=REQUEST_TIMEOUT
            )

            response.raise_for_status()

            data = response.json()

            content = (
                data["choices"][0]
                ["message"]
                ["content"]
            )


            start = content.find("{")
            end = content.rfind("}") + 1

            json_text = content[start:end]

            result = json.loads(json_text)


            return {
                "category": validate_category(
                    result.get(
                        "category",
                        "uncategorized"
                    )
                ),

                "title": sanitize_filename(
                    result.get(
                        "title",
                        "unknown.pdf"
                    )
                ),

                "summary": result.get(
                    "summary",
                    ""
                )[:200]
            }


        except Exception as e:

            logger.warning(
                f"LLM attempt {attempt+1} failed: {e}"
            )

            time.sleep(2)


    return {
        "category": "uncategorized",
        "title": "unknown.pdf",
        "summary": ""
    }


# ============================================================
# METADATA
# ============================================================

def write_metadata(
        pdf_path: Path,
        title: str,
        summary: str
):

    try:

        pdf = pikepdf.Pdf.open(
            pdf_path,
            allow_overwriting_input=True
        )

        with pdf.open_metadata() as meta:

            meta["dc:title"] = title

            meta["dc:description"] = summary

            meta["dc:creator"] = (
                "Local AI Document Organizer"
            )


        pdf.save(pdf_path)

        pdf.close()


    except Exception as e:

        logger.error(
            f"Metadata failed {pdf_path}: {e}"
        )


# ============================================================
# FILE OPERATIONS
# ============================================================

def process_file(pdf: Path):

    print()
    print("=" * 60)
    print(f"Processing: {pdf.name}")


    text = extract_text(pdf)


    if not text:

        logger.warning(
            f"No text extracted: {pdf}"
        )


    result = ask_llm(text)


    category = result["category"]

    filename = result["title"]


    destination = (
        OUTPUT_DIR
        /
        category
        /
        filename
    )


    print(
        f"Category: {category}"
    )

    print(
        f"New name: {filename}"
    )


    if DRY_RUN:

        print(
            "DRY RUN - no changes made"
        )

        return


    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )


    if KEEP_ORIGINALS:

        BACKUP_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        shutil.copy2(
            pdf,
            BACKUP_DIR / pdf.name
        )


    shutil.copy2(
        pdf,
        destination
    )


    if WRITE_METADATA:

        write_metadata(
            destination,
            filename,
            result["summary"]
        )


    print(
        f"Saved: {destination}"
    )


    logger.info(
        f"{pdf} -> {destination}"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    SOURCE_DIR.mkdir(
        exist_ok=True
    )

    OUTPUT_DIR.mkdir(
        exist_ok=True
    )


    pdf_files = list(
        SOURCE_DIR.glob("*.pdf")
    )


    if not pdf_files:

        print(
            "No PDF files found."
        )

        return


    print(
        f"Found {len(pdf_files)} PDFs"
    )


    for pdf in pdf_files:

        process_file(pdf)


    print()
    print(
        "Finished."
    )


if __name__ == "__main__":

    main()
