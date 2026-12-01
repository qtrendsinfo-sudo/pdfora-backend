import fitz
import os
import json
import math


def _read_fraction(value: object, field_name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not 0 <= value <= 1
    ):
        raise ValueError(f"{field_name} must be a finite value from 0 to 1.")
    return float(value)


async def run_sign_pdf(file_paths: list[str], temp_dir: str, orig_filename: str, unique_suffix: str, extra_param: str = None) -> str:
    if not file_paths:
        raise ValueError("At least one input PDF is required.")
    if not isinstance(extra_param, str) or not extra_param.strip():
        raise ValueError("A signature payload is required.")

    input_path = file_paths[0]
    output_filename = f"{orig_filename}_signed_{unique_suffix}.pdf"
    output_path = os.path.join(temp_dir, output_filename)
    
    payload = extra_param.strip()
    signature_data = None
    if payload.startswith("{"):
        try:
            signature_data = json.loads(payload)
        except json.JSONDecodeError as error:
            raise ValueError("Signature data must be valid JSON.") from error
        if not isinstance(signature_data, dict) or not isinstance(signature_data.get("strokes"), list):
            raise ValueError("Signature data must contain a strokes list.")
        placement = signature_data.get("placement")
        if placement is not None:
            if not isinstance(placement, dict):
                raise ValueError("Signature placement must be an object.")
            page_number = placement.get("page")
            if (
                isinstance(page_number, bool)
                or not isinstance(page_number, int)
                or page_number < 1
            ):
                raise ValueError("Signature page must be a positive 1-based page number.")
            placement_x = _read_fraction(placement.get("x"), "Signature x")
            placement_y = _read_fraction(placement.get("y"), "Signature y")
            placement_width = _read_fraction(placement.get("width"), "Signature width")
            placement_height = _read_fraction(placement.get("height"), "Signature height")
            if (
                placement_width == 0
                or placement_height == 0
                or placement_x + placement_width > 1
                or placement_y + placement_height > 1
            ):
                raise ValueError("Signature placement must fit within the selected page.")
            stroke_width_ratio = signature_data.get("stroke_width_ratio", 0.01)
            if (
                isinstance(stroke_width_ratio, bool)
                or not isinstance(stroke_width_ratio, (int, float))
                or not math.isfinite(stroke_width_ratio)
                or not 0 < stroke_width_ratio <= 0.1
            ):
                raise ValueError("Signature stroke width ratio must be between 0 and 0.1.")
        else:
            page_number = None
            placement_x = placement_y = 0.0
            placement_width = placement_height = 0.0
            stroke_width_ratio = 0.0

    with fitz.open(input_path) as doc:
        if signature_data is not None:
            if page_number is not None and page_number > len(doc):
                raise ValueError("Signature page is outside the document.")
            page = doc[page_number - 1] if page_number is not None else doc[-1]
            rect = page.rect
            line_width = (
                max(0.5, placement_width * rect.width * stroke_width_ratio)
                if page_number is not None
                else 2.0
            )
            for stroke in signature_data["strokes"]:
                if not isinstance(stroke, list) or not stroke:
                    raise ValueError("Each signature stroke must contain points.")
                points = []
                for point in stroke:
                    if not isinstance(point, list) or len(point) != 2:
                        raise ValueError("Signature points must be [x, y] pairs.")
                    point_x, point_y = point
                    if (
                        isinstance(point_x, bool)
                        or isinstance(point_y, bool)
                        or not isinstance(point_x, (int, float))
                        or not isinstance(point_y, (int, float))
                        or not math.isfinite(point_x)
                        or not math.isfinite(point_y)
                        or not 0 <= point_x <= 1
                        or not 0 <= point_y <= 1
                    ):
                        raise ValueError("Signature coordinates must be finite values from 0 to 1.")
                    if page_number is None:
                        display_x = rect.x0 + point_x * rect.width
                        display_y = rect.y0 + point_y * rect.height
                    else:
                        display_x = rect.x0 + (
                            placement_x + point_x * placement_width
                        ) * rect.width
                        display_y = rect.y0 + (
                            placement_y + point_y * placement_height
                        ) * rect.height
                    pdf_point = fitz.Point(display_x, display_y)
                    if page_number is not None:
                        pdf_point *= page.derotation_matrix
                    points.append(pdf_point)

                if len(points) == 1:
                    radius = line_width / 2 if page_number is not None else 1.2
                    page.draw_circle(
                        points[0],
                        radius,
                        color=(0, 0, 0),
                        width=line_width,
                    )
                else:
                    for start, end in zip(points, points[1:]):
                        page.draw_line(
                            start,
                            end,
                            color=(0, 0, 0),
                            width=line_width,
                        )
        else:
            page = doc[-1]
            page.insert_textbox(
                fitz.Rect(72, page.rect.height - 100, 300, page.rect.height - 50),
                payload,
                fontsize=12,
                color=(0, 0, 1),
            )

        doc.save(output_path)

    return output_path
