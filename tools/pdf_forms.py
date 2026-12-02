import json
import os

import fitz


def _parse_options(extra_param: str | None) -> dict:
    if not extra_param:
        return {}
    try:
        options = json.loads(extra_param)
    except json.JSONDecodeError as error:
        raise ValueError("PDF Forms options must be a JSON object.") from error
    if not isinstance(options, dict):
        raise ValueError("PDF Forms options must be a JSON object.")
    return options


def _parse_field_values(value: str) -> dict[str, str]:
    if not isinstance(value, str):
        raise ValueError("PDF form field values must be text.")
    field_values = {}
    for line_number, line in enumerate(value.splitlines(), start=1):
        if not line.strip():
            continue
        if "=" not in line:
            raise ValueError(
                f"Form field line {line_number} must use FieldName=Value format."
            )
        field_name, field_value = line.split("=", 1)
        field_name = field_name.strip()
        if not field_name:
            raise ValueError(f"Form field line {line_number} has no field name.")
        field_values[field_name] = field_value.strip()
    return field_values


async def run_pdf_forms(
    file_paths: list[str],
    temp_dir: str,
    orig_filename: str,
    unique_suffix: str,
    extra_param: str | None = None,
) -> str:
    if not file_paths:
        raise ValueError("A PDF file is required.")
    input_path = file_paths[0]
    if os.path.splitext(input_path)[1].lower() != ".pdf":
        raise ValueError("Only PDF input files are supported.")

    options = _parse_options(extra_param)
    field_values = _parse_field_values(options.get("field_values", ""))
    flatten = options.get("flatten", False)
    if not isinstance(flatten, bool):
        raise ValueError("The PDF Forms flatten option must be true or false.")
    if not field_values and not flatten:
        raise ValueError("Enter form field values or choose to flatten the form.")

    output_path = os.path.join(
        temp_dir, f"{orig_filename}_forms_{unique_suffix}.pdf"
    )
    with fitz.open(input_path) as document:
        widgets_found = False
        updated_fields = set()
        for page in document:
            widgets = page.widgets()
            if widgets is None:
                continue
            for widget in widgets:
                widgets_found = True
                field_name = widget.field_name
                if field_name in field_values:
                    widget.field_value = field_values[field_name]
                    widget.update()
                    updated_fields.add(field_name)

        if not widgets_found:
            raise ValueError("No interactive form fields were found in this PDF.")
        missing_fields = set(field_values) - updated_fields
        if missing_fields:
            missing_names = ", ".join(sorted(missing_fields))
            raise ValueError(f"PDF form fields not found: {missing_names}.")
        if flatten:
            document.bake(annots=False, widgets=True)
        document.save(output_path, garbage=4, deflate=True, clean=True)

    return output_path
