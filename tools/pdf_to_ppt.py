import os
import tempfile

import fitz
from pptx import Presentation
from pptx.util import Inches

from tools.page_selection import parse_page_selection


async def run_pdf_to_ppt(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    *,
    aspect_ratio: str = "16:9",
    page_range: str = "",
) -> str:
    if aspect_ratio not in ("16:9", "4:3"):
        raise ValueError("Slide aspect ratio must be 16:9 or 4:3.")

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_{unique_suffix}.pptx"
    )
    slide_width, slide_height = (
        (13.333333, 7.5) if aspect_ratio == "16:9" else (10, 7.5)
    )
    presentation = Presentation()
    presentation.slide_width = Inches(slide_width)
    presentation.slide_height = Inches(slide_height)

    with fitz.open(file_paths[0]) as document:
        selected_pages = parse_page_selection(
            page_range,
            document.page_count,
            blank_means_all=True,
        )
        with tempfile.TemporaryDirectory(dir=temp_dir) as image_dir:
            for page_index in selected_pages:
                pixmap = document.load_page(page_index).get_pixmap()
                image_path = os.path.join(
                    image_dir, f"page_{page_index + 1}.png"
                )
                pixmap.save(image_path)

                scale = min(
                    slide_width / pixmap.width,
                    slide_height / pixmap.height,
                )
                image_width = pixmap.width * scale
                image_height = pixmap.height * scale
                left = (slide_width - image_width) / 2
                top = (slide_height - image_height) / 2
                slide = presentation.slides.add_slide(
                    presentation.slide_layouts[6]
                )
                slide.shapes.add_picture(
                    image_path,
                    Inches(left),
                    Inches(top),
                    width=Inches(image_width),
                    height=Inches(image_height),
                )

    presentation.save(output_path)
    return output_path
