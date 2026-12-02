import json
import os

import fitz

from tools.page_selection import parse_page_selection


POSITIONS = {
    "bottom_center": fitz.TEXT_ALIGN_CENTER,
    "bottom_right": fitz.TEXT_ALIGN_RIGHT,
    "bottom_left": fitz.TEXT_ALIGN_LEFT,
    "top_right": fitz.TEXT_ALIGN_RIGHT,
}
FORMATS = {"number", "page_x", "x_of_y"}


def _parse_options(extra_param: str | None) -> dict:
    if not extra_param:
        return {}
    try:
        options = json.loads(extra_param)
    except json.JSONDecodeError as error:
        raise ValueError("Page Numbers options must be a JSON object.") from error
    if not isinstance(options, dict):
        raise ValueError("Page Numbers options must be a JSON object.")
    return options


async def run_page_number(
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
    position = options.get("position", "bottom_center")
    number_format = options.get("format", "number")
    start_number = options.get("start_number", 1)
    page_range = options.get("page_range", "")
    if not isinstance(position, str) or position not in POSITIONS:
        raise ValueError(
            "Page number position must be bottom_center, bottom_right, "
            "bottom_left, or top_right."
        )
    if not isinstance(number_format, str) or number_format not in FORMATS:
        raise ValueError("Page number format must be number, page_x, or x_of_y.")
    if isinstance(start_number, bool) or not isinstance(start_number, int) or start_number < 1:
        raise ValueError("The starting page number must be a positive integer.")
    if not isinstance(page_range, str):
        raise ValueError("Page number page_range must be a string.")

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_numbered_{unique_suffix}.pdf"
    )
    with fitz.open(input_path) as document:
        page_range = "" if page_range.strip().lower() == "all" else page_range
        selected_pages = parse_page_selection(
            page_range,
            document.page_count,
            blank_means_all=True,
        )
        for selected_index, page_index in enumerate(selected_pages):
            page = document.load_page(page_index)
            page_number = start_number + selected_index
            if number_format == "number":
                label = str(page_number)
            elif number_format == "page_x":
                label = f"Page {page_number}"
            else:
                label = f"{page_number} of {document.page_count}"

            page_rect = page.rect
            if position == "top_right":
                text_rect = fitz.Rect(
                    page_rect.x1 - 230,
                    page_rect.y0 + 18,
                    page_rect.x1 - 24,
                    page_rect.y0 + 38,
                )
            else:
                text_rect = fitz.Rect(
                    page_rect.x0 + 24,
                    page_rect.y1 - 38,
                    page_rect.x1 - 24,
                    page_rect.y1 - 18,
                )
            page.insert_textbox(
                text_rect,
                label,
                fontsize=10,
                fontname="helv",
                color=(0.2, 0.2, 0.2),
                align=POSITIONS[position],
            )

        document.save(output_path, garbage=4, deflate=True, clean=True)
    return output_path
