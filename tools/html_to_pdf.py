import os

import pdfkit


async def run_html_to_pdf(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    extra_param: str | None = None,
) -> str:
    if not file_paths:
        raise ValueError("An HTML file is required.")

    input_path = file_paths[0]
    if os.path.splitext(input_path)[1].lower() not in (".html", ".htm"):
        raise ValueError("Only .html and .htm files are supported.")

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_html_{unique_suffix}.pdf"
    )
    if extra_param is not None:
        pdfkit.from_string(extra_param, output_path)
    else:
        pdfkit.from_file(input_path, output_path)
    return output_path
