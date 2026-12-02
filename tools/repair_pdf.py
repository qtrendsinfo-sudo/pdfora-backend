import logging
import os

import fitz
from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError


logger = logging.getLogger(__name__)


def _rebuild_with_pymupdf(input_path: str, output_path: str) -> int:
    with fitz.open(input_path) as document:
        if document.page_count == 0:
            raise ValueError("The PDF contains no recoverable pages.")
        page_count = document.page_count
        document.save(
            output_path,
            garbage=4,
            deflate=True,
            clean=True,
        )
    return page_count


def _recover_pages_with_pypdf(input_path: str, output_path: str) -> int:
    try:
        reader = PdfReader(input_path, strict=False)
        page_count = len(reader.pages)
    except (PdfReadError, OSError, ValueError) as error:
        raise ValueError(f"Could not recover PDF pages: {error}") from error

    writer = PdfWriter()
    recovered_pages = 0
    skipped_pages = []
    for page_index in range(page_count):
        try:
            writer.add_page(reader.pages[page_index])
        except (PdfReadError, IndexError, KeyError, TypeError, ValueError) as error:
            skipped_pages.append(page_index + 1)
            logger.warning(
                "Could not recover page %s from %s: %s",
                page_index + 1,
                os.path.basename(input_path),
                error,
            )
        else:
            recovered_pages += 1

    if recovered_pages == 0:
        raise ValueError("No readable pages could be recovered from the PDF.")

    with open(output_path, "wb") as output_file:
        writer.write(output_file)
    if skipped_pages:
        logger.warning(
            "Recovered %s of %s pages from %s; skipped pages: %s",
            recovered_pages,
            page_count,
            os.path.basename(input_path),
            skipped_pages,
        )
    return recovered_pages


async def run_repair_pdf(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    *,
    strategy: str = "recover_pages",
) -> str:
    if not file_paths:
        raise ValueError("A PDF file is required.")
    if not isinstance(strategy, str) or strategy not in (
        "rebuild",
        "recover_pages",
    ):
        raise ValueError("Unsupported PDF repair strategy.")

    input_path = file_paths[0]
    if os.path.splitext(input_path)[1].lower() != ".pdf":
        raise ValueError("Only PDF input files are supported.")

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_repaired_{unique_suffix}.pdf"
    )
    try:
        _rebuild_with_pymupdf(input_path, output_path)
        return output_path
    except (OSError, RuntimeError, ValueError) as error:
        if strategy == "rebuild":
            raise ValueError(f"Could not rebuild the PDF: {error}") from error
        logger.warning(
            "Standard PDF rebuild failed for %s; trying page recovery: %s",
            os.path.basename(input_path),
            error,
        )
        if os.path.exists(output_path):
            os.remove(output_path)

    _recover_pages_with_pypdf(input_path, output_path)
    return output_path
