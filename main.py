from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask
from typing import List
import os
import re
import json
import shutil
import mimetypes
import time
import uuid
from supabase import create_client, Client

# Import all tools from tools folder
from tools.merge import run_merge
from tools.split import run_split
from tools.compress import run_compress
from tools.rotate import run_rotate
from tools.organize import run_organize
from tools.remove_pages import run_remove_pages
from tools.extract_pages import run_extract_pages
from tools.pdf_to_word import run_pdf_to_word
from tools.word_to_pdf import run_word_to_pdf
from tools.pdf_to_excel import run_pdf_to_excel
from tools.excel_to_pdf import run_excel_to_pdf
from tools.pdf_to_ppt import run_pdf_to_ppt
from tools.ppt_to_pdf import run_ppt_to_pdf
from tools.pdf_to_jpg import run_pdf_to_jpg
from tools.jpg_to_pdf import run_jpg_to_pdf
from tools.edit_pdf import run_edit_pdf
from tools.ocr_pdf import run_ocr_pdf
from tools.watermark_pdf import run_watermark_pdf
from tools.page_number import run_page_number
from tools.unlock_pdf import run_unlock_pdf
from tools.protect_pdf import run_protect_pdf
from tools.repair_pdf import run_repair_pdf
from tools.sign_pdf import run_sign_pdf
from tools.pdf_to_pdfa import normalize_pdfa_conformance, run_pdf_to_pdfa
from tools.compare_pdf import run_compare_pdf
from tools.crop_pdf import run_crop_pdf
from tools.redact_pdf import run_redact_pdf
from tools.html_to_pdf import run_html_to_pdf
from tools.scan_to_pdf import run_scan_to_pdf
from tools.pdf_forms import run_pdf_forms

app = FastAPI(title="PDFora Backend Master Router", version="2.1")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "X-Original-Size-Bytes"],
)

class RotationOptions(BaseModel):
    rotation: int = Field(default=0, ge=0, le=270, multiple_of=90, strict=True)
    angle: int = Field(default=0, ge=0, le=270, multiple_of=90, strict=True)

class WatermarkOptions(BaseModel):
    opacity_percent: int = Field(default=50, ge=0, le=100, strict=True)

def _parse_rotation_value(value: str, field_name: str) -> int:
    if not re.fullmatch(r"(0|90|180|270)", value):
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} must be an integer of 0, 90, 180, or 270.",
        )
    return int(value)

def _parse_opacity_value(value: str) -> int:
    if not re.fullmatch(r"\d{1,3}", value):
        raise HTTPException(status_code=422, detail="watermark_opacity must be an integer from 0 to 100.")
    return WatermarkOptions(opacity_percent=int(value)).opacity_percent

def _storage_object_key(display_name: str) -> str:
    stem = os.path.splitext(os.path.basename(display_name))[0]
    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem)
    safe_stem = re.sub(r"_+", "_", safe_stem).strip("_-")[:80].rstrip("_-")
    return f"{safe_stem or 'document'}_{uuid.uuid4().hex}"


def _cleanup_temporary_output(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as cleanup_error:
        print(f"Could not remove temporary output {path}: {cleanup_error}")


def _parse_tool_options(extra_param: str | None, tool_label: str) -> dict:
    if not extra_param:
        return {}
    try:
        options = json.loads(extra_param)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=422,
            detail=f"{tool_label} options must be a JSON object.",
        )
    if not isinstance(options, dict):
        raise HTTPException(
            status_code=422,
            detail=f"{tool_label} options must be a JSON object.",
        )
    return options


SUPABASE_URL = "https://pemlhozebqbnteryhyvs.supabase.co"
SUPABASE_KEY = "sb_publishable_b_oey1FVdEkJ3ioSVNNKWQ_yMP-hiU2"

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
BUCKET_NAME = "pdfora_bucket"

TEMP_DIR = "temp_files"
os.makedirs(TEMP_DIR, exist_ok=True)

@app.get("/")
def home():
    return {"status": "PDFora Backend Router Active", "tools_count": 30}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/process-pdf")
async def process_pdf(
    request: Request,
    tool_name: str = Form(...), 
    file: List[UploadFile] = File(...),
    extra_param: str | None = Form(None),
    rotation: int = Form(0, ge=0, le=270, multiple_of=90, description="Clockwise rotation: 0, 90, 180, or 270."),
    angle: int = Form(0, ge=0, le=270, multiple_of=90, description="Legacy alias for rotation."),
    watermark_opacity: int = Form(50, ge=0, le=100, description="Watermark opacity as a percentage from 0 to 100."),
    watermark_position: str = Form("diagonal", description="Watermark placement: diagonal, center, top, or bottom."),
    compression_level: str = Form("medium", description="Image compression strength: low, medium, or high."),
):
    local_input_paths = []
    output_path = None
    try:
        if not file:
            raise HTTPException(status_code=422, detail="At least one input file is required.")

        # Normalize tool name universally (e.g. "Merge PDF" -> "merge_pdf")
        tool = (
            tool_name.lower()
            .strip()
            .replace("pdf/a", "pdfa")
            .replace(" ", "_")
            .replace(".py", "")
        )
        compression_level = compression_level.strip().lower()
        if tool in ("compress", "compress_pdf") and compression_level not in (
            "low",
            "medium",
            "high",
        ):
            raise HTTPException(
                status_code=422,
                detail="compression_level must be low, medium, or high.",
            )
        unique_suffix = uuid.uuid4().hex[:6]

        form_data = await request.form()
        raw_rotation = form_data.get("rotation", "0")
        raw_angle = form_data.get("angle", "0")
        raw_response_mode = form_data.get("response_mode", "stored")
        if not isinstance(raw_response_mode, str) or raw_response_mode not in (
            "stored",
            "direct",
        ):
            raise HTTPException(
                status_code=422,
                detail="response_mode must be stored or direct.",
            )
        if not isinstance(raw_rotation, str) or not isinstance(raw_angle, str):
            raise HTTPException(status_code=422, detail="rotation and angle must be form text values.")
        rotation_options = RotationOptions(
            rotation=_parse_rotation_value(raw_rotation, "rotation"),
            angle=_parse_rotation_value(raw_angle, "angle"),
        )
        raw_opacity = form_data.get("watermark_opacity", "50")
        if not isinstance(raw_opacity, str):
            raise HTTPException(status_code=422, detail="watermark_opacity must be a form text value.")
        opacity_percent = _parse_opacity_value(raw_opacity)
        raw_position = form_data.get("watermark_position", "diagonal")
        if not isinstance(raw_position, str):
            raise HTTPException(
                status_code=422,
                detail="watermark_position must be diagonal, center, top, or bottom.",
            )
        raw_position = raw_position.strip().lower()
        if raw_position not in (
            "diagonal",
            "center",
            "top",
            "bottom",
        ):
            raise HTTPException(
                status_code=422,
                detail="watermark_position must be diagonal, center, top, or bottom.",
            )
        raw_original_filenames = form_data.get("original_filenames")
        if raw_original_filenames is None:
            original_filenames = [
                f.filename or "document.pdf"
                for f in file
            ]
        else:
            try:
                original_filenames = json.loads(raw_original_filenames)
            except (TypeError, json.JSONDecodeError):
                raise HTTPException(
                    status_code=422,
                    detail="original_filenames must be a JSON array of input names.",
                )
            if (
                not isinstance(original_filenames, list)
                or len(original_filenames) != len(file)
                or any(not isinstance(name, str) for name in original_filenames)
            ):
                raise HTTPException(
                    status_code=422,
                    detail="original_filenames must contain one name per uploaded file.",
                )
        display_filenames = []
        for name in original_filenames:
            display_name = os.path.basename(name.replace("\\", "/"))
            if display_name in ("", ".", ".."):
                raise HTTPException(
                    status_code=422,
                    detail="Each input must have a valid display filename.",
                )
            display_filenames.append(display_name)
        if (
            tool in ["rotate", "rotate_pdf"]
            and rotation_options.rotation
            and rotation_options.angle
            and rotation_options.rotation != rotation_options.angle
        ):
            raise HTTPException(status_code=422, detail="rotation and angle must match when both are provided.")
        rotation_degrees = rotation_options.rotation or rotation_options.angle
        if tool == "protect_pdf" and not (extra_param and extra_param.strip()):
            raise HTTPException(status_code=422, detail="A non-empty protection password is required.")
        if tool == "sign_pdf" and not (extra_param and extra_param.strip()):
            raise HTTPException(status_code=422, detail="A signature payload is required.")
        if tool == "watermark_pdf" and extra_param is not None and not extra_param.strip():
            raise HTTPException(status_code=422, detail="Watermark text cannot be empty.")
        
        # Save uploaded files locally
        for f in file:
            original_name = os.path.basename((f.filename or "document.pdf").replace("\\", "/"))
            if original_name in ("", ".", ".."):
                raise HTTPException(status_code=422, detail="Each uploaded file must have a valid filename.")
            temp_p = os.path.join(TEMP_DIR, f"in_{uuid.uuid4().hex[:6]}_{original_name}")
            local_input_paths.append(temp_p)
            with open(temp_p, "wb") as buffer:
                shutil.copyfileobj(f.file, buffer)

        orig_filename = os.path.splitext(display_filenames[0])[0]

        # Route dynamically based on normalized tool name
        if tool in ["merge", "merge_pdf"]:
            output_path = await run_merge(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool in ["split", "split_pdf"]:
            output_path = await run_split(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool in ["compress", "compress_pdf"]:
            output_path = await run_compress(
                local_input_paths,
                TEMP_DIR,
                orig_filename,
                unique_suffix,
                compression_level,
            )
        elif tool in ["rotate", "rotate_pdf"]:
            output_path = await run_rotate(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, rotation_degrees)
        elif tool in ["organize", "organize_pdf"]:
            output_path = await run_organize(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool in ["remove_pages", "remove_page"]:
            output_path = await run_remove_pages(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool in ["extract_pages", "extract_page"]:
            output_path = await run_extract_pages(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "pdf_to_word":
            output_path = await run_pdf_to_word(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool == "word_to_pdf":
            output_path = await run_word_to_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool == "pdf_to_excel":
            output_path = await run_pdf_to_excel(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool == "excel_to_pdf":
            output_path = await run_excel_to_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool == "pdf_to_ppt":
            try:
                ppt_options = json.loads(extra_param) if extra_param else {}
            except json.JSONDecodeError:
                raise HTTPException(
                    status_code=422,
                    detail="PDF to PPT options must be a JSON object.",
                )
            if not isinstance(ppt_options, dict):
                raise HTTPException(
                    status_code=422,
                    detail="PDF to PPT options must be a JSON object.",
                )
            aspect_ratio = ppt_options.get("aspect_ratio", "16:9")
            page_range = ppt_options.get("page_range", "")
            if aspect_ratio not in ("16:9", "4:3"):
                raise HTTPException(
                    status_code=422,
                    detail="aspect_ratio must be 16:9 or 4:3.",
                )
            if not isinstance(page_range, str):
                raise HTTPException(
                    status_code=422,
                    detail="page_range must be a string.",
                )
            output_path = await run_pdf_to_ppt(
                local_input_paths,
                TEMP_DIR,
                orig_filename,
                unique_suffix,
                aspect_ratio=aspect_ratio,
                page_range=page_range,
            )
        elif tool == "ppt_to_pdf":
            output_path = await run_ppt_to_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool in ["pdf_to_jpg", "pdf_to_image"]:
            output_path = await run_pdf_to_jpg(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool in ["jpg_to_pdf", "images_to_pdf", "png_to_pdf"]:
            output_path = await run_jpg_to_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool == "edit_pdf":
            output_path = await run_edit_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool in ["ocr_pdf", "ocr"]:
            ocr_options = _parse_tool_options(extra_param, "OCR PDF")
            language = ocr_options.get("language", "eng")
            page_range = ocr_options.get("page_range", "")
            if not isinstance(language, str) or language not in (
                "eng",
                "spa",
                "fra",
                "deu",
                "ita",
                "por",
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Unsupported OCR language.",
                )
            if not isinstance(page_range, str):
                raise HTTPException(
                    status_code=422,
                    detail="OCR page_range must be a string.",
                )
            output_path = await run_ocr_pdf(
                local_input_paths,
                TEMP_DIR,
                orig_filename,
                unique_suffix,
                language=language,
                page_range=page_range,
            )
        elif tool == "watermark_pdf":
            output_path = await run_watermark_pdf(
                local_input_paths,
                TEMP_DIR,
                orig_filename,
                unique_suffix,
                extra_param,
                opacity_percent,
                raw_position,
                rotation_degrees,
            )
        elif tool in ["page_number", "page_numbers"]:
            output_path = await run_page_number(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "unlock_pdf":
            output_path = await run_unlock_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "protect_pdf":
            output_path = await run_protect_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "repair_pdf":
            repair_options = _parse_tool_options(extra_param, "Repair PDF")
            strategy = repair_options.get("strategy", "recover_pages")
            if not isinstance(strategy, str) or strategy not in (
                "rebuild",
                "recover_pages",
            ):
                raise HTTPException(
                    status_code=422,
                    detail="Repair strategy must be rebuild or recover_pages.",
                )
            output_path = await run_repair_pdf(
                local_input_paths,
                TEMP_DIR,
                orig_filename,
                unique_suffix,
                strategy=strategy,
            )
        elif tool == "sign_pdf":
            output_path = await run_sign_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "pdf_to_pdfa":
            pdfa_options = _parse_tool_options(extra_param, "PDF to PDF/A")
            try:
                conformance = normalize_pdfa_conformance(
                    pdfa_options.get("conformance", "PDF/A-2b")
                )
            except ValueError as error:
                raise HTTPException(
                    status_code=422,
                    detail=str(error),
                ) from error
            output_path = await run_pdf_to_pdfa(
                local_input_paths,
                TEMP_DIR,
                orig_filename,
                unique_suffix,
                conformance=conformance,
            )
        elif tool == "compare_pdf":
            compare_options = _parse_tool_options(extra_param, "Compare PDF")
            comparison_mode = compare_options.get("mode", "text")
            if comparison_mode not in ("text", "visual"):
                raise HTTPException(
                    status_code=422,
                    detail="Comparison mode must be text or visual.",
                )
            output_path = await run_compare_pdf(
                local_input_paths,
                TEMP_DIR,
                orig_filename,
                unique_suffix,
                extra_param,
            )
        elif tool == "crop_pdf":
            output_path = await run_crop_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "redact_pdf":
            output_path = await run_redact_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "html_to_pdf":
            output_path = await run_html_to_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        elif tool == "scan_to_pdf":
            output_path = await run_scan_to_pdf(local_input_paths, TEMP_DIR, orig_filename, unique_suffix)
        elif tool in ["pdf_forms", "pdf_form"]:
            output_path = await run_pdf_forms(local_input_paths, TEMP_DIR, orig_filename, unique_suffix, extra_param)
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported tool name: {tool_name}")

        if not output_path or not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
            raise RuntimeError(f"{tool_name} did not produce a non-empty output file.")

        output_filename = os.path.basename(output_path)
        mime_type = mimetypes.guess_type(output_filename)[0] or "application/octet-stream"
        if raw_response_mode == "direct":
            response_headers = {}
            if tool in ("compress", "compress_pdf"):
                response_headers["X-Original-Size-Bytes"] = str(
                    os.path.getsize(local_input_paths[0])
                )
            response = FileResponse(
                path=output_path,
                filename=output_filename,
                media_type=mime_type,
                headers=response_headers,
                background=BackgroundTask(_cleanup_temporary_output, output_path),
            )
            output_path = None
            return response

        # Supabase Storage response for existing native clients.
        with open(output_path, "rb") as f:
            file_bytes = f.read()

        storage_key = _storage_object_key(output_filename)

        supabase.storage.from_(BUCKET_NAME.strip()).upload(
            path=storage_key,
            file=file_bytes,
            file_options={"content-type": mime_type, "upsert": "true"}
        )

        res = supabase.storage.from_(BUCKET_NAME.strip()).get_public_url(storage_key)
        public_url = res.get("publicUrl") if isinstance(res, dict) else str(res)

        response_data: dict[str, str | int] = {
            "status": "success",
            "tool": tool_name,
            "download_url": public_url,
            "download_name": output_filename,
        }
        if tool in ("compress", "compress_pdf"):
            response_data["original_size_bytes"] = os.path.getsize(
                local_input_paths[0]
            )
            response_data["compressed_size_bytes"] = len(file_bytes)
        return response_data

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        print(f"Error in processing {tool_name}: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        # Local cleanup
        for p in local_input_paths:
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError as cleanup_error:
                    print(f"Could not remove temporary input {p}: {cleanup_error}")
        if output_path and os.path.exists(output_path):
            try:
                os.remove(output_path)
            except OSError as cleanup_error:
                print(f"Could not remove temporary output {output_path}: {cleanup_error}")

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
