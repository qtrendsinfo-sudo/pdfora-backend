import fitz
import os
import json
import math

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

    with fitz.open(input_path) as doc:
        if signature_data is not None:
            page = doc[-1]
            rect = page.rect
            for stroke in signature_data["strokes"]:
                if not isinstance(stroke, list) or not stroke:
                    raise ValueError("Each signature stroke must contain points.")
                points = []
                for point in stroke:
                    if not isinstance(point, list) or len(point) != 2:
                        raise ValueError("Signature points must be [x, y] pairs.")
                    x, y = point
                    if (
                        isinstance(x, bool)
                        or isinstance(y, bool)
                        or not isinstance(x, (int, float))
                        or not isinstance(y, (int, float))
                        or not math.isfinite(x)
                        or not math.isfinite(y)
                        or not 0 <= x <= 1
                        or not 0 <= y <= 1
                    ):
                        raise ValueError("Signature coordinates must be finite values from 0 to 1.")
                    points.append(fitz.Point(rect.x0 + x * rect.width, rect.y0 + y * rect.height))

                if len(points) == 1:
                    page.draw_circle(points[0], 1.2, color=(0, 0, 0), width=1.5)
                else:
                    for start, end in zip(points, points[1:]):
                        page.draw_line(start, end, color=(0, 0, 0), width=2)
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
