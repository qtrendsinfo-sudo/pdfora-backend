import fitz
import json
import os

async def run_organize(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    input_path = file_paths[0]
    output_filename = f"{orig_filename}_organized_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)
    
    with fitz.open(input_path) as doc:
        if extra_param and extra_param.strip():
            try:
                page_order = json.loads(extra_param)
            except json.JSONDecodeError as error:
                raise ValueError("Page order must be a JSON array of page numbers.") from error

            if (
                not isinstance(page_order, list)
                or not page_order
                or any(
                    isinstance(page, bool) or not isinstance(page, int)
                    for page in page_order
                )
                or any(page < 1 or page > len(doc) for page in page_order)
                or len(set(page_order)) != len(page_order)
            ):
                raise ValueError(
                    "Page order must contain unique, valid 1-based page numbers."
                )
            doc.select([page - 1 for page in page_order])

        doc.save(output_path, garbage=4, deflate=True)
    
    return output_path
