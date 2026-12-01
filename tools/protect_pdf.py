import fitz
import os

async def run_protect_pdf(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    if not file_paths:
        raise ValueError("At least one input PDF is required.")
    if not isinstance(extra_param, str) or not extra_param.strip():
        raise ValueError("A non-empty protection password is required.")

    input_path = file_paths[0]
    output_filename = f"{orig_filename}_protected_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)
    
    password = extra_param
    with fitz.open(input_path) as doc:
        doc.save(
            output_path,
            encryption=fitz.PDF_ENCRYPT_AES_256,
            owner_pw=password,
            user_pw=password,
            permissions=fitz.PDF_PERM_ACCESSIBILITY | fitz.PDF_PERM_PRINT,
        )

    return output_path
