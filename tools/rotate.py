import fitz
import os

async def run_rotate(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    rotation_degrees: int = 0,
) -> str:
    if type(rotation_degrees) is not int or rotation_degrees not in (0, 90, 180, 270):
        raise ValueError("Rotation must be one of 0, 90, 180, or 270 degrees.")
    if not file_paths:
        raise ValueError("At least one input PDF is required.")

    input_path = file_paths[0]
    output_filename = f"{orig_filename}_rotated_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)

    with fitz.open(input_path) as doc:
        for page in doc:
            page.set_rotation((page.rotation + rotation_degrees) % 360)
        doc.save(output_path)

    return output_path
