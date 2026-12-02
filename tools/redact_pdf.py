import json
import os
import re

import fitz

from tools.page_selection import parse_page_selection


def _parse_options(extra_param: str | None) -> dict:
    if not extra_param:
        return {}
    try:
        options = json.loads(extra_param)
    except json.JSONDecodeError as error:
        raise ValueError("Redact PDF options must be a JSON object.") from error
    if not isinstance(options, dict):
        raise ValueError("Redact PDF options must be a JSON object.")
    return options


def _parse_fill_color(value: str) -> tuple[float, float, float]:
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise ValueError("Redaction fill color must be a six-digit hex color.")
    return tuple(
        int(value[index : index + 2], 16) / 255
        for index in (1, 3, 5)
    )


async def run_redact_pdf(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    extra_param: str | None = None,
) -> str:
    if not file_paths:
        raise ValueError("A PDF file is required.")
    input_path = file_paths[0]
    if os.path.splitext(input_path)[1].lower() != ".pdf":
        raise ValueError("Only PDF input files are supported.")

    options = _parse_options(extra_param)
    raw_text = options.get("text", "")
    page_range = options.get("page_range", "")
    raw_color = options.get("fill_color", "#000000")
    if not isinstance(raw_text, str):
        raise ValueError("Redaction text must be a string.")
    if not isinstance(page_range, str):
        raise ValueError("Redaction page_range must be a string.")
    terms = [term.strip() for term in re.split(r"[,\r\n]+", raw_text) if term.strip()]
    if not terms:
        raise ValueError("Enter at least one word or phrase to redact.")
    fill_color = _parse_fill_color(raw_color)
    output_path = os.path.join(
        temp_dir, f"{orig_filename}_redacted_{unique_suffix}.pdf"
    )

    with fitz.open(input_path) as document:
        page_range = "" if page_range.strip().lower() == "all" else page_range
        selected_pages = parse_page_selection(
            page_range,
            document.page_count,
            blank_means_all=True,
        )
        total_matches = 0
        for page_index in selected_pages:
            page = document.load_page(page_index)
            rectangles = []
            seen_rectangles = set()
            for term in terms:
                for rectangle in page.search_for(term):
                    key = tuple(round(value, 3) for value in rectangle)
                    if key not in seen_rectangles:
                        rectangles.append(rectangle)
                        seen_rectangles.add(key)
            if rectangles:
                for rectangle in rectangles:
                    page.add_redact_annot(rectangle, fill=fill_color)
                page.apply_redactions()
                total_matches += len(rectangles)

        if total_matches == 0:
            raise ValueError(
                "No matching text was found in the selected page range."
            )
        document.save(output_path, garbage=4, deflate=True, clean=True)

    return output_path
