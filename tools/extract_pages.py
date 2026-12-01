import fitz
import os
from tools.page_selection import parse_page_selection

async def run_extract_pages(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    input_path = file_paths[0]
    output_filename = f"{orig_filename}_extracted_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)
    
    with fitz.open(input_path) as doc:
        pages_to_extract = parse_page_selection(
            extra_param,
            len(doc),
            blank_means_all=True,
        )
        if not pages_to_extract:
            raise ValueError("At least one page must be selected for extraction.")

        with fitz.open() as new_doc:
            for page_index in pages_to_extract:
                new_doc.insert_pdf(
                    doc,
                    from_page=page_index,
                    to_page=page_index,
                )
            new_doc.save(output_path, garbage=4, deflate=True)

    return output_path
