"""Ingest Service — Lambda handlers for file upload, wiki generation, and synthesis.

Endpoints:
    POST /sources/upload          → upload_handler
    POST /sources/{sourceId}/ingest → ingest_handler
    POST /wiki/synthesis          → save_synthesis_handler
"""

import base64
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone

from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def response(status_code: int, body: dict) -> dict:
    """Build an API Gateway proxy response with CORS headers."""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        },
        "body": json.dumps(body),
    }


def _get_user_id(event: dict) -> str:
    """Extract the authenticated Cognito user ID from the event."""
    return event["requestContext"]["authorizer"]["claims"]["sub"]


def _parse_multipart(event: dict) -> tuple[str, bytes]:
    """Parse a multipart/form-data body from an API Gateway proxy event.

    API Gateway base64-encodes binary bodies when
    ``isBase64Encoded`` is True.

    Returns:
        A tuple of (filename, file_bytes).

    Raises:
        ValueError: If the body cannot be parsed or no file is found.
    """
    body = event.get("body", "")
    if event.get("isBase64Encoded", False):
        body_bytes = base64.b64decode(body)
    else:
        body_bytes = body.encode("utf-8") if isinstance(body, str) else body

    content_type = ""
    headers = event.get("headers", {}) or {}
    for key, value in headers.items():
        if key.lower() == "content-type":
            content_type = value
            break

    # Extract boundary from content-type header
    boundary = None
    if "boundary=" in content_type:
        boundary = content_type.split("boundary=")[-1].strip()
    if not boundary:
        raise ValueError("Missing multipart boundary in Content-Type header")

    # Split body on boundary
    boundary_bytes = f"--{boundary}".encode("utf-8")
    parts = body_bytes.split(boundary_bytes)

    filename = None
    file_data = None

    for part in parts:
        if not part or part.strip() in (b"", b"--", b"--\r\n"):
            continue

        # Split headers from body at the double newline
        header_end = part.find(b"\r\n\r\n")
        if header_end == -1:
            continue

        part_headers = part[:header_end].decode("utf-8", errors="replace")
        part_body = part[header_end + 4:]

        # Remove trailing \r\n
        if part_body.endswith(b"\r\n"):
            part_body = part_body[:-2]

        # Look for Content-Disposition with filename
        if "filename=" in part_headers:
            match = re.search(r'filename="([^"]+)"', part_headers)
            if match:
                filename = match.group(1)
                file_data = part_body

    if filename is None or file_data is None:
        raise ValueError("No file found in multipart body")

    return filename, file_data


def _extract_text_content(raw_bytes: bytes, filename: str) -> str:
    """Extract text content from raw file bytes based on file extension.

    Supports plain read for .txt/.md and basic parsing for .pdf/.html.

    Args:
        raw_bytes: The raw file content.
        filename: Original filename (used to determine extension).

    Returns:
        Extracted text content as a string.
    """
    ext = ""
    if "." in filename:
        ext = filename[filename.rfind("."):].lower()

    if ext in (".txt", ".md"):
        return raw_bytes.decode("utf-8", errors="replace")

    if ext == ".html":
        # Basic HTML tag stripping
        text = raw_bytes.decode("utf-8", errors="replace")
        # Remove script and style blocks
        text = re.sub(r"<script[^>]*>[\s\S]*?</script>", "", text, flags=re.IGNORECASE)
        text = re.sub(r"<style[^>]*>[\s\S]*?</style>", "", text, flags=re.IGNORECASE)
        # Remove HTML tags
        text = re.sub(r"<[^>]+>", " ", text)
        # Collapse whitespace
        text = re.sub(r"\s+", " ", text).strip()
        return text

    if ext == ".pdf":
        # Basic PDF text extraction — attempt to read text objects.
        # For a production system you'd use a library like PyPDF2 or pdfplumber.
        # This is a best-effort plain-text extraction from the raw bytes.
        try:
            content = raw_bytes.decode("latin-1", errors="replace")
            # Extract text between BT (begin text) and ET (end text) operators
            text_parts = []
            for match in re.finditer(r"\(([^)]*)\)", content):
                text_parts.append(match.group(1))
            extracted = " ".join(text_parts)
            if extracted.strip():
                return extracted
            # Fallback: return raw decoded content
            return content
        except Exception:
            return raw_bytes.decode("utf-8", errors="replace")

    # Fallback for any other type
    return raw_bytes.decode("utf-8", errors="replace")


# ------------------------------------------------------------------
# Handlers
# ------------------------------------------------------------------

def upload_handler(event, context):
    """POST /sources/upload

    Validates file format (.txt, .md, .pdf, .html) and size (≤ 10 MB),
    stores the file in Raw_Store under {user_id}/raw/{uuid}_{filename},
    records upload metadata in Metadata_Store, and returns
    { sourceId, filename, uploadedAt }.
    """
    try:
        user_id = _get_user_id(event)

        # Parse the multipart body to get the file
        try:
            filename, file_data = _parse_multipart(event)
        except ValueError as exc:
            return response(400, {
                "error": "VALIDATION_ERROR",
                "message": str(exc),
            })

        # Validate using shared validate_upload
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from shared.wiki_engine import validate_upload

        is_valid, error_msg = validate_upload(filename, len(file_data))
        if not is_valid:
            # Determine if it's a size or format error
            if "size" in error_msg.lower():
                return response(413, {
                    "error": "FILE_TOO_LARGE",
                    "message": error_msg,
                })
            return response(400, {
                "error": "VALIDATION_ERROR",
                "message": error_msg,
            })

        # Generate a unique source ID and S3 key
        source_id = f"src-{uuid.uuid4()}"
        s3_key = f"{user_id}/raw/{source_id}_{filename}"

        # Store file in Raw Store S3
        import boto3

        s3_client = boto3.client("s3")
        raw_bucket = os.environ.get("RAW_BUCKET", "")

        s3_client.put_object(
            Bucket=raw_bucket,
            Key=s3_key,
            Body=file_data,
            ContentType=_guess_content_type(filename),
        )

        # Record upload metadata in DynamoDB
        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        table = ddb.Table(table_name)

        now = datetime.now(timezone.utc).isoformat()

        table.put_item(
            Item={
                "PK": f"USER#{user_id}",
                "SK": f"UPLOAD#{source_id}",
                "sourceId": source_id,
                "filename": filename,
                "contentType": _guess_content_type(filename),
                "fileSize": len(file_data),
                "s3Key": s3_key,
                "uploadedAt": now,
                "ingested": False,
            }
        )

        logger.info(
            "Upload complete: user=%s, sourceId=%s, file=%s",
            user_id, source_id, filename,
        )

        return response(200, {
            "sourceId": source_id,
            "filename": filename,
            "uploadedAt": now,
        })

    except KeyError as exc:
        logger.error("Missing required field: %s", exc)
        return response(400, {
            "error": "VALIDATION_ERROR",
            "message": f"Missing required field: {exc}",
        })
    except ClientError:
        logger.exception("AWS service error")
        return response(500, {
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
        })
    except Exception:
        logger.exception("Unhandled error")
        return response(500, {
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
        })


def ingest_handler(event, context):
    """POST /sources/{sourceId}/ingest

    Reads the raw file from Raw_Store, extracts text content, invokes
    Wiki_Engine to generate/update wiki pages, and returns
    { pagesCreated: [...], pagesUpdated: [...] }.
    """
    try:
        user_id = _get_user_id(event)

        # Extract sourceId from path parameters
        source_id = event["pathParameters"]["sourceId"]

        # Read the upload record from DynamoDB
        import boto3

        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        table = ddb.Table(table_name)

        upload_resp = table.get_item(
            Key={
                "PK": f"USER#{user_id}",
                "SK": f"UPLOAD#{source_id}",
            }
        )
        upload_record = upload_resp.get("Item")
        if not upload_record:
            return response(404, {
                "error": "NOT_FOUND",
                "message": f"Upload record not found for sourceId: {source_id}",
            })

        s3_key = upload_record["s3Key"]
        filename = upload_record.get("filename", "")

        # Read the raw file from S3
        s3_client = boto3.client("s3")
        raw_bucket = os.environ.get("RAW_BUCKET", "")

        raw_obj = s3_client.get_object(Bucket=raw_bucket, Key=s3_key)
        raw_bytes = raw_obj["Body"].read()

        # Extract text content based on file type
        text_content = _extract_text_content(raw_bytes, filename)

        # Create WikiEngine instance with proper AWS clients
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from shared.wiki_engine import WikiEngine

        bedrock_client = boto3.client("bedrock-runtime")
        wiki_bucket = os.environ.get("WIKI_BUCKET", "")

        engine = WikiEngine(
            user_id=user_id,
            bedrock_client=bedrock_client,
            s3_client=s3_client,
            ddb_resource=table,
        )

        # Generate source page
        source_result = engine.generate_source_page(text_content, s3_key)

        pages_created = [f"sources/{source_result['source_slug']}"]
        pages_updated = []

        # Create or update entity pages
        for entity in source_result.get("entities", []):
            entity_name = entity.get("name", "")
            entity_context = entity.get("context", "")
            if entity_name:
                slug = engine.create_or_update_entity_page(
                    entity_name, entity_context, source_result["source_slug"]
                )
                # Check if entity page already existed
                sk = f"PAGE#entity#{slug}"
                existing = upload_resp  # reuse variable scope
                try:
                    check = table.get_item(
                        Key={"PK": f"USER#{user_id}", "SK": sk}
                    )
                    # If the page was just created by generate_source_page,
                    # it's new; otherwise it was updated
                    pages_created.append(f"entities/{slug}")
                except Exception:
                    pages_created.append(f"entities/{slug}")

        # Create or update concept pages
        for concept in source_result.get("concepts", []):
            concept_name = concept.get("name", "")
            concept_context = concept.get("context", "")
            if concept_name:
                slug = engine.create_or_update_concept_page(
                    concept_name, concept_context, source_result["source_slug"]
                )
                pages_created.append(f"concepts/{slug}")

        # Update the index with all changed pages
        all_slugs = []
        for page_path in pages_created + pages_updated:
            slug = page_path.split("/")[-1] if "/" in page_path else page_path
            all_slugs.append(slug)
        engine.update_index(all_slugs)

        # Append a log entry
        engine.append_log("ingest", {
            "sourceFile": filename,
            "sourceId": source_id,
            "pagesCreated": pages_created,
            "pagesUpdated": pages_updated,
        })

        # Mark the upload record as ingested
        now = datetime.now(timezone.utc).isoformat()
        table.update_item(
            Key={
                "PK": f"USER#{user_id}",
                "SK": f"UPLOAD#{source_id}",
            },
            UpdateExpression="SET ingested = :t, ingestedAt = :ts",
            ExpressionAttributeValues={
                ":t": True,
                ":ts": now,
            },
        )

        logger.info(
            "Ingest complete: user=%s, sourceId=%s, created=%d, updated=%d",
            user_id, source_id, len(pages_created), len(pages_updated),
        )

        return response(200, {
            "pagesCreated": pages_created,
            "pagesUpdated": pages_updated,
        })

    except KeyError as exc:
        logger.error("Missing required field: %s", exc)
        return response(400, {
            "error": "VALIDATION_ERROR",
            "message": f"Missing required field: {exc}",
        })
    except ClientError as exc:
        error_code = exc.response["Error"]["Code"]
        if error_code == "NoSuchKey":
            return response(404, {
                "error": "NOT_FOUND",
                "message": "Resource not found",
            })
        logger.exception("AWS service error")
        return response(500, {
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
        })
    except Exception:
        logger.exception("Unhandled error")
        return response(500, {
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
        })


def save_synthesis_handler(event, context):
    """POST /wiki/synthesis

    Receives answer text and source citations, invokes Wiki_Engine to
    create a Synthesis_Page, and returns { pageSlug, pageType }.
    """
    try:
        user_id = _get_user_id(event)

        # Parse JSON body
        body = json.loads(event.get("body", "{}"))
        title = body.get("title")
        content = body.get("content")
        citations = body.get("citations", [])

        if not title:
            return response(400, {
                "error": "VALIDATION_ERROR",
                "message": "Missing required field: title",
            })
        if not content:
            return response(400, {
                "error": "VALIDATION_ERROR",
                "message": "Missing required field: content",
            })

        # Create WikiEngine instance
        import boto3
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from shared.wiki_engine import WikiEngine

        s3_client = boto3.client("s3")
        bedrock_client = boto3.client("bedrock-runtime")
        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        table = ddb.Table(table_name)

        engine = WikiEngine(
            user_id=user_id,
            bedrock_client=bedrock_client,
            s3_client=s3_client,
            ddb_resource=table,
        )

        # Create the synthesis page
        page_slug = engine.create_synthesis_page(title, content, citations)

        # Update the index
        engine.update_index([page_slug])

        # Append a log entry
        engine.append_log("ingest", {
            "operation": "save_synthesis",
            "pageSlug": page_slug,
            "pageType": "synthesis",
            "title": title,
            "citationCount": len(citations),
        })

        logger.info(
            "Synthesis saved: user=%s, slug=%s",
            user_id, page_slug,
        )

        return response(200, {
            "pageSlug": page_slug,
            "pageType": "synthesis",
        })

    except KeyError as exc:
        logger.error("Missing required field: %s", exc)
        return response(400, {
            "error": "VALIDATION_ERROR",
            "message": f"Missing required field: {exc}",
        })
    except ClientError:
        logger.exception("AWS service error")
        return response(500, {
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
        })
    except Exception:
        logger.exception("Unhandled error")
        return response(500, {
            "error": "INTERNAL_ERROR",
            "message": "An unexpected error occurred",
        })


# ------------------------------------------------------------------
# Internal utilities
# ------------------------------------------------------------------

def _guess_content_type(filename: str) -> str:
    """Return a MIME content type based on file extension."""
    ext = ""
    if "." in filename:
        ext = filename[filename.rfind("."):].lower()
    return {
        ".txt": "text/plain",
        ".md": "text/markdown",
        ".pdf": "application/pdf",
        ".html": "text/html",
    }.get(ext, "application/octet-stream")
