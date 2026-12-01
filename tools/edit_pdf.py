import json
import math
import fitz
import os
import re


def _read_fraction(value: object, field_name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not 0 <= value <= 1
    ):
        raise ValueError(f"{field_name} must be between 0 and 1.")
    return float(value)

async def run_edit_pdf(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    input_path = file_paths[0]
    output_filename = f"{orig_filename}_edited_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)
    
    if not extra_param:
        raise ValueError("Edit settings are required.")

    try:
        settings = json.loads(extra_param)
    except json.JSONDecodeError:
        settings = {
            "page": 1,
            "type": "text",
            "text": extra_param,
            "font_size": 18,
            "color": "#D32F2F",
            "x": 0.1,
            "y": 0.15,
            "width": 0.8,
            "height": 0.2,
        }
    if not isinstance(settings, dict):
        raise ValueError("Edit settings must be a JSON object.")

    page_number = settings.get("page")
    if (
        isinstance(page_number, bool)
        or not isinstance(page_number, int)
        or page_number < 1
    ):
        raise ValueError("Edit page must be a positive 1-based page number.")

    edit_type = settings.get("type")
    if edit_type not in ("text", "highlight", "box"):
        raise ValueError("Edit type must be text, highlight, or box.")

    x = _read_fraction(settings.get("x"), "x")
    y = _read_fraction(settings.get("y"), "y")
    width = _read_fraction(settings.get("width"), "width")
    height = _read_fraction(settings.get("height"), "height")
    if width == 0 or height == 0 or x + width > 1 or y + height > 1:
        raise ValueError("The edit placement must fit within the page.")

    color_value = settings.get("color")
    if not isinstance(color_value, str) or not re.fullmatch(
        r"#[0-9A-Fa-f]{6}",
        color_value,
    ):
        raise ValueError("Edit color must be a six-digit hex color.")
    color = tuple(
        int(color_value[index:index + 2], 16) / 255
        for index in (1, 3, 5)
    )

    font_size = settings.get("font_size", 18)
    if (
        isinstance(font_size, bool)
        or not isinstance(font_size, (int, float))
        or not math.isfinite(font_size)
        or not 6 <= font_size <= 72
    ):
        raise ValueError("Font size must be between 6 and 72 points.")

    text = settings.get("text", "")
    if edit_type == "text" and (
        not isinstance(text, str) or not text.strip()
    ):
        raise ValueError("Text cannot be empty.")

    with fitz.open(input_path) as doc:
        if page_number > len(doc):
            raise ValueError("Edit page is outside the document.")

        page = doc[page_number - 1]
        page_rect = page.rect
        display_rect = fitz.Rect(
            page_rect.x0 + x * page_rect.width,
            page_rect.y0 + y * page_rect.height,
            page_rect.x0 + (x + width) * page_rect.width,
            page_rect.y0 + (y + height) * page_rect.height,
        )
        edit_rect = display_rect * page.derotation_matrix

        if edit_type == "text":
            remaining_height = page.insert_textbox(
                edit_rect,
                text,
                fontsize=font_size,
                color=color,
                fontname="helv",
                overlay=True,
            )
            if remaining_height < 0:
                raise ValueError("Text does not fit in the selected placement.")
        elif edit_type == "highlight":
            annotation = page.add_highlight_annot(edit_rect)
            annotation.set_colors(stroke=color)
            annotation.set_opacity(0.35)
            annotation.update()
        else:
            annotation = page.add_rect_annot(edit_rect)
            annotation.set_colors(stroke=color)
            annotation.set_border(width=2)
            annotation.update()

        doc.save(output_path, garbage=4, deflate=True)

    return output_path
