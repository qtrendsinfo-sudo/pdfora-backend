import fitz
import os
from tools.page_selection import parse_page_selection

async def run_remove_pages(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    input_path = file_paths[0]
    output_filename = f"{orig_filename}_pages_removed_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)
    
    with fitz.open(input_path) as doc:
        pages_to_remove = parse_page_selection(extra_param, len(doc))
        if len(pages_to_remove) >= len(doc):
            raise ValueError("At least one page must remain in the document.")
        if pages_to_remove:
            doc.delete_pages(sorted(pages_to_remove))
        doc.save(output_path, garbage=4, deflate=True)

    return output_path
