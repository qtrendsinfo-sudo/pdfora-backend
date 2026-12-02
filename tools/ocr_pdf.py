import os
import shutil
import subprocess
import tempfile

import fitz

from tools.page_selection import parse_page_selection


OCR_LANGUAGES = {"eng", "spa", "fra", "deu", "ita", "por"}


def _available_languages(executable: str) -> set[str]:
    result = subprocess.run(
        [executable, "--list-langs"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            f"Could not list installed OCR languages: "
            f"{detail or 'Tesseract returned an error.'}"
        )
    return {
        language.strip()
        for language in result.stdout.splitlines()[1:]
        if language.strip()
    }


async def run_ocr_pdf(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    *,
    language: str = "eng",
    page_range: str = "",
) -> str:
    if not file_paths:
        raise ValueError("A PDF file is required.")
    if not isinstance(language, str) or language not in OCR_LANGUAGES:
        raise ValueError("Unsupported OCR language.")
    if not isinstance(page_range, str):
        raise ValueError("OCR page_range must be a string.")

    input_path = file_paths[0]
    if os.path.splitext(input_path)[1].lower() != ".pdf":
        raise ValueError("Only PDF input files are supported.")

    executable = shutil.which("tesseract")
    if executable is None:
        raise RuntimeError("Tesseract is required for OCR.")
    if language not in _available_languages(executable):
        raise RuntimeError(
            f"The OCR language '{language}' is not installed on the server."
        )

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_ocr_{unique_suffix}.pdf"
    )
    with fitz.open(input_path) as source, fitz.open() as output_document:
        selected_pages = set(
            parse_page_selection(
                page_range,
                source.page_count,
                blank_means_all=True,
            )
        )
        with tempfile.TemporaryDirectory(dir=temp_dir) as work_dir:
            for page_index in range(source.page_count):
                if page_index not in selected_pages:
                    output_document.insert_pdf(
                        source,
                        from_page=page_index,
                        to_page=page_index,
                    )
                    continue

                page = source.load_page(page_index)
                image_path = os.path.join(
                    work_dir, f"page_{page_index + 1}.png"
                )
                output_base = os.path.join(
                    work_dir, f"ocr_{page_index + 1}"
                )
                pixmap = page.get_pixmap(dpi=300, alpha=False)
                pixmap.save(image_path)

                result = subprocess.run(
                    [
                        executable,
                        image_path,
                        output_base,
                        "-l",
                        language,
                        "--dpi",
                        "300",
                        "pdf",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=180,
                    check=False,
                )
                ocr_pdf_path = f"{output_base}.pdf"
                if result.returncode != 0 or not os.path.isfile(ocr_pdf_path):
                    detail = result.stderr.strip() or result.stdout.strip()
                    raise RuntimeError(
                        f"OCR failed on page {page_index + 1}: "
                        f"{detail or 'Tesseract returned no output.'}"
                    )

                with fitz.open(ocr_pdf_path) as ocr_document:
                    output_document.insert_pdf(ocr_document)

        if output_document.page_count == 0:
            raise ValueError("No pages were available for OCR.")
        output_document.save(output_path, garbage=4, deflate=True, clean=True)

    return output_path
