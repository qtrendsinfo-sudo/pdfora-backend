import difflib
import json
import os
import textwrap
from html import escape

import fitz


def _parse_mode(extra_param: str | None) -> str:
    if not extra_param:
        return "text"
    try:
        options = json.loads(extra_param)
    except json.JSONDecodeError as error:
        raise ValueError("Compare PDF options must be a JSON object.") from error
    if not isinstance(options, dict):
        raise ValueError("Compare PDF options must be a JSON object.")
    mode = options.get("mode", "text")
    if mode not in ("text", "visual"):
        raise ValueError("Comparison mode must be text or visual.")
    return mode


def _wrapped_diff_lines(base_text: str, target_text: str) -> list[tuple[str, str]]:
    diff = list(
        difflib.unified_diff(
            base_text.splitlines(),
            target_text.splitlines(),
            fromfile="Base",
            tofile="Target",
            lineterm="",
        )
    )
    if not diff:
        return [("neutral", "No text differences found.")]

    rendered = []
    for line in diff:
        if line.startswith("+++") or line.startswith("---"):
            style = "heading"
        elif line.startswith("+"):
            style = "added"
        elif line.startswith("-"):
            style = "removed"
        else:
            style = "neutral"
        wrapped = textwrap.wrap(
            line.replace("\t", "    "),
            width=100,
            subsequent_indent="  ",
            break_long_words=True,
            break_on_hyphens=False,
        )
        rendered.extend((style, part) for part in (wrapped or [" "]))
    return rendered


def _add_text_report_page(
    output_document: fitz.Document,
    page_number: int,
    part_number: int,
    part_count: int,
    lines: list[tuple[str, str]],
) -> None:
    page = output_document.new_page(width=595, height=842)
    page.insert_text(
        (36, 36),
        f"Text comparison - page {page_number} (part {part_number}/{part_count})",
        fontsize=14,
        fontname="helv",
        color=(0.12, 0.12, 0.16),
    )
    html_lines = [
        f'<div class="{style}">{escape(line) or "&nbsp;"}</div>'
        for style, line in lines
    ]
    spare_height, _scale = page.insert_htmlbox(
        fitz.Rect(36, 56, 559, 806),
        "".join(html_lines),
        css=(
            "body { font-family: sans-serif; font-size: 9pt; line-height: 1.25; }"
            ".added { color: #16783c; }"
            ".removed { color: #b42318; }"
            ".heading { color: #344054; font-weight: bold; }"
            ".neutral { color: #344054; }"
        ),
        scale_low=0.65,
    )
    if spare_height < 0:
        raise ValueError("The text comparison report could not fit on the page.")


def _add_visual_page(
    output_document: fitz.Document,
    base_document: fitz.Document,
    target_document: fitz.Document,
    page_index: int,
) -> None:
    page = output_document.new_page(width=842, height=595)
    page_number = page_index + 1
    page.insert_text(
        (30, 34),
        f"Visual comparison - page {page_number}",
        fontsize=15,
        fontname="helv",
        color=(0.12, 0.12, 0.16),
    )
    panel_top = 62
    panel_bottom = 562
    panel_width = 380
    panels = [
        (base_document, fitz.Rect(30, panel_top, 30 + panel_width, panel_bottom), "Base"),
        (
            target_document,
            fitz.Rect(432, panel_top, 432 + panel_width, panel_bottom),
            "Target",
        ),
    ]
    for document, panel, label in panels:
        page.insert_text(
            (panel.x0, 52),
            label,
            fontsize=10,
            fontname="helv",
            color=(0.3, 0.3, 0.35),
        )
        if page_index >= document.page_count:
            page.insert_textbox(
                panel,
                "No corresponding page",
                fontsize=12,
                fontname="helv",
                color=(0.45, 0.45, 0.5),
                align=fitz.TEXT_ALIGN_CENTER,
            )
            continue

        source_page = document.load_page(page_index)
        pixmap = source_page.get_pixmap(dpi=96, alpha=False)
        scale = min(panel.width / pixmap.width, panel.height / pixmap.height)
        image_width = pixmap.width * scale
        image_height = pixmap.height * scale
        image_rect = fitz.Rect(
            panel.x0 + (panel.width - image_width) / 2,
            panel.y0 + (panel.height - image_height) / 2,
            panel.x0 + (panel.width + image_width) / 2,
            panel.y0 + (panel.height + image_height) / 2,
        )
        page.insert_image(image_rect, stream=pixmap.tobytes("png"))


async def run_compare_pdf(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    extra_param: str | None = None,
) -> str:
    if len(file_paths) != 2:
        raise ValueError("Compare PDF requires exactly two input PDF files.")
    if any(os.path.splitext(path)[1].lower() != ".pdf" for path in file_paths):
        raise ValueError("Compare PDF accepts only PDF input files.")
    mode = _parse_mode(extra_param)
    output_path = os.path.join(
        temp_dir, f"{orig_filename}_comparison_{unique_suffix}.pdf"
    )

    with (
        fitz.open(file_paths[0]) as base_document,
        fitz.open(file_paths[1]) as target_document,
        fitz.open() as output_document,
    ):
        page_count = max(base_document.page_count, target_document.page_count)
        if mode == "visual":
            for page_index in range(page_count):
                _add_visual_page(
                    output_document,
                    base_document,
                    target_document,
                    page_index,
                )
        else:
            for page_index in range(page_count):
                base_text = (
                    base_document.load_page(page_index).get_text()
                    if page_index < base_document.page_count
                    else "[No corresponding Base page]"
                )
                target_text = (
                    target_document.load_page(page_index).get_text()
                    if page_index < target_document.page_count
                    else "[No corresponding Target page]"
                )
                lines = _wrapped_diff_lines(base_text, target_text)
                chunk_size = 35
                chunks = [
                    lines[index : index + chunk_size]
                    for index in range(0, len(lines), chunk_size)
                ]
                for part_index, chunk in enumerate(chunks, start=1):
                    _add_text_report_page(
                        output_document,
                        page_index + 1,
                        part_index,
                        len(chunks),
                        chunk,
                    )

        if output_document.page_count == 0:
            raise ValueError("The input PDFs do not contain any pages.")
        output_document.save(output_path, garbage=4, deflate=True, clean=True)

    return output_path
