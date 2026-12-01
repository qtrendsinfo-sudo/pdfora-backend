import io
import os
import re
import zipfile
from pypdf import PdfReader, PdfWriter

async def run_split(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    input_path = file_paths[0]
    reader = PdfReader(input_path)
    zip_name = f"{orig_filename}_split_{unique_suffix}.zip"
    zip_path = os.path.join(temp_dir, zip_name)

    selected_pages = set()
    if extra_param and extra_param.strip():
        for page_range in extra_param.split(","):
            match = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", page_range)
            if not match:
                raise ValueError("Enter pages as numbers or ranges, e.g. 1 or 1-3.")
            start = int(match.group(1))
            end = int(match.group(2) or start)
            if start < 1 or end < start or end > len(reader.pages):
                raise ValueError(
                    f"Page range {page_range.strip()!r} is outside the document."
                )
            selected_pages.update(range(start - 1, end))
    else:
        selected_pages.update(range(len(reader.pages)))

    with zipfile.ZipFile(zip_path, 'w') as zf:
        for i in sorted(selected_pages):
            writer = PdfWriter()
            writer.add_page(reader.pages[i])
            part_name = f"{orig_filename}_page_{i + 1}.pdf"
            part_bytes = io.BytesIO()
            writer.write(part_bytes)
            zf.writestr(part_name, part_bytes.getvalue())

    return zip_path
