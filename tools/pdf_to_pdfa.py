import glob
import os
import re
import shutil
import subprocess
import tempfile


_CONFORMANCE_LEVELS = {
    "pdfa1b": ("PDF/A-1b", "1"),
    "1b": ("PDF/A-1b", "1"),
    "pdfa2b": ("PDF/A-2b", "2"),
    "2b": ("PDF/A-2b", "2"),
    "pdfa3b": ("PDF/A-3b", "3"),
    "3b": ("PDF/A-3b", "3"),
}


def _conformance_details(value: str) -> tuple[str, str]:
    if not isinstance(value, str):
        raise ValueError(
            "PDF/A conformance must be PDF/A-1b, PDF/A-2b, or PDF/A-3b."
        )
    key = re.sub(r"[^a-z0-9]", "", value.lower())
    try:
        return _CONFORMANCE_LEVELS[key]
    except KeyError as error:
        raise ValueError(
            "PDF/A conformance must be PDF/A-1b, PDF/A-2b, or PDF/A-3b."
        ) from error


def normalize_pdfa_conformance(value: str) -> str:
    return _conformance_details(value)[0]


def _find_ghostscript() -> str:
    executable = (
        shutil.which("gs")
        or shutil.which("gswin64c")
        or shutil.which("gswin32c")
    )
    if executable is None:
        raise RuntimeError("Ghostscript is required for PDF/A conversion.")
    return executable


def _find_srgb_profile() -> str:
    profiles = glob.glob("/usr/share/color/icc/**/*.icc", recursive=True)
    for profile in profiles:
        if "srgb" in os.path.basename(profile).lower():
            return profile
    raise RuntimeError(
        "An sRGB ICC profile is required for PDF/A conversion."
    )


def _postscript_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdfa_definition(profile_path: str) -> str:
    escaped_profile = _postscript_literal(profile_path)
    return f"""%!
/ICCProfile ({escaped_profile}) def
[/_objdef {{icc_PDFA}} /type /stream /OBJ pdfmark
[{{icc_PDFA}} << /N 3 >> /PUT pdfmark
[{{icc_PDFA}} ICCProfile (r) file /PUT pdfmark
[/_objdef {{OutputIntent_PDFA}} /type /dict /OBJ pdfmark
[{{OutputIntent_PDFA}} <<
  /Type /OutputIntent
  /S /GTS_PDFA1
  /DestOutputProfile {{icc_PDFA}}
  /OutputConditionIdentifier (sRGB IEC61966-2.1)
  /Info (sRGB IEC61966-2.1)
>> /PUT pdfmark
[{{Catalog}} << /OutputIntents [ {{OutputIntent_PDFA}} ] >> /PUT pdfmark
"""


async def run_pdf_to_pdfa(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    *,
    conformance: str = "PDF/A-2b",
) -> str:
    if not file_paths:
        raise ValueError("A PDF file is required.")
    canonical_conformance, pdfa_level = _conformance_details(conformance)

    input_path = file_paths[0]
    if os.path.splitext(input_path)[1].lower() != ".pdf":
        raise ValueError("Only PDF input files are supported.")

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_pdfa_{unique_suffix}.pdf"
    )
    ghostscript = _find_ghostscript()
    profile_path = _find_srgb_profile()

    with tempfile.TemporaryDirectory(dir=temp_dir) as work_dir:
        definition_path = os.path.join(work_dir, "pdfa_def.ps")
        with open(definition_path, "w", encoding="ascii") as definition_file:
            definition_file.write(_pdfa_definition(profile_path))

        result = subprocess.run(
            [
                ghostscript,
                f"-dPDFA={pdfa_level}",
                "-dPDFACompatibilityPolicy=1",
                "-dBATCH",
                "-dNOPAUSE",
                "-dSAFER",
                f"--permit-file-read={profile_path}",
                "-sDEVICE=pdfwrite",
                "-sColorConversionStrategy=RGB",
                "-sProcessColorModel=DeviceRGB",
                f"-sOutputFile={output_path}",
                definition_path,
                input_path,
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )

    if result.returncode != 0:
        stderr = result.stderr.strip()
        if os.path.exists(output_path):
            os.remove(output_path)
        raise RuntimeError(
            f"Ghostscript failed to create {canonical_conformance} "
            f"(exit code {result.returncode}); stderr: "
            f"{stderr or 'No stderr output.'}"
        )
    if not os.path.isfile(output_path):
        raise RuntimeError(
            f"Ghostscript returned success but created no "
            f"{canonical_conformance} output file."
        )
    return output_path
