import io
import os
import zipfile
from pypdf import PdfReader, PdfWriter
from tools.page_selection import parse_page_selection

async def run_split(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    input_path = file_paths[0]
    reader = PdfReader(input_path)
    zip_name = f"{orig_filename}_split_{unique_suffix}.zip"
    zip_path = os.path.join(temp_dir, zip_name)

    selected_pages = parse_page_selection(
        extra_param,
        len(reader.pages),
        blank_means_all=True,
    )

    with zipfile.ZipFile(zip_path, 'w') as zf:
        for i in sorted(selected_pages):
            writer = PdfWriter()
            writer.add_page(reader.pages[i])
            part_name = f"{orig_filename}_page_{i + 1}.pdf"
            part_bytes = io.BytesIO()
            writer.write(part_bytes)
            zf.writestr(part_name, part_bytes.getvalue())

    return zip_path
