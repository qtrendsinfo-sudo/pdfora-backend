import fitz
import os

_COMPRESSION_PROFILES = {
    "low": {"dpi_threshold": 240, "dpi_target": 180, "quality": 85},
    "medium": {"dpi_threshold": 180, "dpi_target": 144, "quality": 70},
    "high": {"dpi_threshold": 120, "dpi_target": 96, "quality": 50},
}


async def run_compress(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    compression_level: str = "medium",
) -> str:
    if compression_level not in _COMPRESSION_PROFILES:
        raise ValueError("Compression level must be low, medium, or high.")

    input_path = file_paths[0]
    output_filename = f"{orig_filename}_compressed_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)

    with fitz.open(input_path) as doc:
        doc.rewrite_images(**_COMPRESSION_PROFILES[compression_level])
        doc.save(
            output_path,
            garbage=4,
            deflate=True,
            deflate_images=True,
            deflate_fonts=True,
        )

    return output_path
