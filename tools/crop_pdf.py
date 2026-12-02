import json
import math
import os

import fitz

from tools.page_selection import parse_page_selection


def _parse_options(extra_param: str | None) -> dict:
    if not extra_param:
        return {}
    try:
        options = json.loads(extra_param)
    except json.JSONDecodeError as error:
        raise ValueError("Crop PDF options must be a JSON object.") from error
    if not isinstance(options, dict):
        raise ValueError("Crop PDF options must be a JSON object.")
    return options


def _parse_margin(margins: dict, side: str) -> float:
    value = margins.get(side, 0)
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
        or value >= 100
    ):
        raise ValueError(f"The {side} crop margin must be from 0 to less than 100%.")
    return float(value)


async def run_crop_pdf(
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
    margins = options.get("margins", {})
    page_range = options.get("page_range", "")
    if not isinstance(margins, dict):
        raise ValueError("Crop margins must be an object.")
    if not isinstance(page_range, str):
        raise ValueError("Crop page_range must be a string.")
    top = _parse_margin(margins, "top")
    bottom = _parse_margin(margins, "bottom")
    left = _parse_margin(margins, "left")
    right = _parse_margin(margins, "right")
    if top + bottom >= 100 or left + right >= 100:
        raise ValueError("Opposing crop margins must add up to less than 100%.")

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_cropped_{unique_suffix}.pdf"
    )
    with fitz.open(input_path) as document:
        page_range = "" if page_range.strip().lower() == "all" else page_range
        selected_pages = parse_page_selection(
            page_range,
            document.page_count,
            blank_means_all=True,
        )
        for page_index in selected_pages:
            page = document.load_page(page_index)
            crop_box = page.cropbox
            x_inset = crop_box.width * left / 100
            x_outset = crop_box.width * right / 100
            y_inset = crop_box.height * top / 100
            y_outset = crop_box.height * bottom / 100
            page.set_cropbox(
                fitz.Rect(
                    crop_box.x0 + x_inset,
                    crop_box.y0 + y_inset,
                    crop_box.x1 - x_outset,
                    crop_box.y1 - y_outset,
                )
            )
        document.save(output_path, garbage=4, deflate=True, clean=True)

    return output_path
