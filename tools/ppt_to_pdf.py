import os
import shutil
import subprocess
import tempfile
from xml.sax.saxutils import escape

import fitz
from pptx import Presentation
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer


def _convert_with_libreoffice(
    file_paths: list[str], output_path: str, temp_dir: str, executable: str
) -> str:
    with tempfile.TemporaryDirectory(dir=temp_dir) as work_dir:
        pdf_paths = []
        for index, file_path in enumerate(file_paths):
            output_dir = os.path.join(work_dir, str(index))
            os.makedirs(output_dir)
            result = subprocess.run(
                [
                    executable,
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    output_dir,
                    file_path,
                ],
                capture_output=True,
                text=True,
                timeout=180,
                check=False,
            )
            converted_path = os.path.join(
                output_dir,
                f"{os.path.splitext(os.path.basename(file_path))[0]}.pdf",
            )
            if result.returncode != 0 or not os.path.isfile(converted_path):
                detail = result.stderr.strip() or result.stdout.strip()
                raise RuntimeError(
                    f"Could not convert {os.path.basename(file_path)} "
                    f"with LibreOffice: {detail or 'conversion failed'}"
                )
            pdf_paths.append(converted_path)

        with fitz.open() as merged_pdf:
            for pdf_path in pdf_paths:
                with fitz.open(pdf_path) as converted_pdf:
                    merged_pdf.insert_pdf(converted_pdf)
            merged_pdf.save(output_path)
    return output_path


def _convert_pptx_text(
    file_paths: list[str], output_path: str
) -> str:
    styles = getSampleStyleSheet()
    story = []
    slide_count = 0
    presentations = [Presentation(file_path) for file_path in file_paths]
    total_slides = sum(len(presentation.slides) for presentation in presentations)
    for presentation in presentations:
        for slide in presentation.slides:
            slide_count += 1
            for shape in slide.shapes:
                if shape.has_text_frame:
                    for paragraph in shape.text_frame.paragraphs:
                        text = paragraph.text.strip()
                        if text:
                            story.append(Paragraph(escape(text), styles["Normal"]))
                            story.append(Spacer(1, 4))
            story.append(Spacer(1, 12))
            if slide_count < total_slides:
                story.append(PageBreak())

    if not slide_count:
        raise ValueError("The selected presentation contains no slides.")

    SimpleDocTemplate(output_path, pagesize=letter).build(story)
    return output_path


async def run_ppt_to_pdf(
    file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str
) -> str:
    if not file_paths:
        raise ValueError("At least one PowerPoint presentation is required.")

    output_path = os.path.join(temp_dir, f"{orig_filename}_{unique_suffix}.pdf")
    office = shutil.which("soffice") or shutil.which("libreoffice")
    has_legacy_ppt = any(
        os.path.splitext(path)[1].lower() == ".ppt" for path in file_paths
    )

    if office:
        return _convert_with_libreoffice(
            file_paths, output_path, temp_dir, office
        )
    if has_legacy_ppt:
        raise RuntimeError(
            "Legacy .ppt conversion requires LibreOffice on the server."
        )
    if any(
        os.path.splitext(path)[1].lower() != ".pptx" for path in file_paths
    ):
        raise ValueError("Only .ppt and .pptx presentation files are supported.")

    return _convert_pptx_text(file_paths, output_path)
