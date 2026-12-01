import fitz
import math
import os

async def run_watermark_pdf(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    extra_param: str = None,
    opacity_percent: int = 50,
    position: str = "diagonal",
    rotation_degrees: int = 0,
) -> str:
    if type(opacity_percent) is not int or not 0 <= opacity_percent <= 100:
        raise ValueError("Watermark opacity must be an integer from 0 to 100.")
    if type(rotation_degrees) is not int or rotation_degrees not in (0, 90, 180, 270):
        raise ValueError("Watermark rotation must be an integer of 0, 90, 180, or 270.")
    if position not in ("diagonal", "center", "top", "bottom"):
        raise ValueError("Watermark position must be diagonal, center, top, or bottom.")
    if not file_paths:
        raise ValueError("At least one input PDF is required.")

    input_path = file_paths[0]
    output_filename = f"{orig_filename}_watermarked_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)
    
    watermark_text = (extra_param or "CONFIDENTIAL").strip()
    if not watermark_text:
        raise ValueError("Watermark text cannot be empty.")

    opacity = opacity_percent / 100
    with fitz.open(input_path) as doc:
        for page in doc:
            rect = page.rect
            font_size = min(36, max(12, rect.width * 0.08))
            angle = rotation_degrees + (45 if position == "diagonal" else 0)
            radians = math.radians(angle)
            text_width = fitz.get_text_length(
                watermark_text,
                fontname="helv",
                fontsize=font_size,
            )
            text_height = font_size * 1.2
            rotated_width = (
                abs(math.cos(radians)) * text_width
                + abs(math.sin(radians)) * text_height
            )
            rotated_height = (
                abs(math.sin(radians)) * text_width
                + abs(math.cos(radians)) * text_height
            )
            scale = min(
                1.0,
                rect.width * 0.8 / rotated_width,
                rect.height * 0.8 / rotated_height,
            )
            font_size *= scale
            text_width *= scale
            text_height *= scale
            rotated_height *= scale

            anchor_x = rect.width / 2
            margin = min(font_size, rect.height * 0.05)
            anchor_y = {
                "diagonal": rect.height / 2,
                "center": rect.height / 2,
                "top": rotated_height / 2 + margin,
                "bottom": rect.height - rotated_height / 2 - margin,
            }[position]
            font = fitz.Font("helv")
            baseline = fitz.Point(
                anchor_x - text_width / 2,
                anchor_y + (font.ascender + font.descender) * font_size / 2,
            )
            anchor = fitz.Point(anchor_x, anchor_y)
            rotation_matrix = fitz.Matrix(
                math.cos(radians),
                math.sin(radians),
                -math.sin(radians),
                math.cos(radians),
                0,
                0,
            )

            page.insert_text(
                baseline,
                watermark_text,
                fontsize=font_size,
                color=(0.7, 0.7, 0.7),
                fill_opacity=opacity,
                morph=(anchor, rotation_matrix),
            )
        doc.save(output_path)

    return output_path
