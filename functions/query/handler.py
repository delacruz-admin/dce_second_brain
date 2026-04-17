"""Query Service — Lambda handlers for wiki browsing, search, queries, and logs.

Endpoints:
    GET  /wiki/index              → get_index_handler
    GET  /wiki/pages/{type}/{slug} → get_page_handler
    GET  /wiki/search?q={query}   → search_handler
    POST /wiki/query              → query_handler
    GET  /logs                    → get_logs_handler
"""

import json
import logging
import os
import sys

from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Ensure shared module is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared.wiki_engine import TYPE_TO_PLURAL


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


# ------------------------------------------------------------------
# Handlers
# ------------------------------------------------------------------

def get_index_handler(event, context):
    """GET /wiki/index

    Queries Metadata_Store for all page records for the user, groups by
    type (sources, entities, concepts, synthesis), and returns categorized
    lists.
    """
    try:
        user_id = _get_user_id(event)

        import boto3
        from boto3.dynamodb.conditions import Key

        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        table = ddb.Table(table_name)

        # Query all page records for this user
        pk = f"USER#{user_id}"
        query_kwargs = {
            "KeyConditionExpression": Key("PK").eq(pk) & Key("SK").begins_with("PAGE#"),
        }

        items = []
        while True:
            resp = table.query(**query_kwargs)
            items.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key

        # Group by pageType using the plural directory names
        categorized = {
            "sources": [],
            "entities": [],
            "concepts": [],
            "synthesis": [],
        }

        for item in items:
            page_type = item.get("pageType", "")
            plural = TYPE_TO_PLURAL.get(page_type, page_type)
            entry = {
                "slug": item.get("slug", ""),
                "title": item.get("title", ""),
                "type": page_type,
                "confidence": item.get("confidence", "medium"),
                "updatedAt": item.get("updatedAt", ""),
            }
            if plural in categorized:
                categorized[plural].append(entry)

        logger.info(
            "Index retrieved: user=%s, total_pages=%d",
            user_id, len(items),
        )

        return response(200, categorized)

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


def get_page_handler(event, context):
    """GET /wiki/pages/{type}/{slug}

    Reads markdown from Wiki_Store ({user_id}/wiki/{type_plural}/{slug}.md)
    and returns { content (raw markdown), metadata (from DynamoDB) }.
    """
    try:
        user_id = _get_user_id(event)

        # Extract path parameters
        page_type = event["pathParameters"]["type"]
        slug = event["pathParameters"]["slug"]

        import boto3

        s3_client = boto3.client("s3")
        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        wiki_bucket = os.environ.get("WIKI_BUCKET", "")
        table = ddb.Table(table_name)

        # Build S3 key using TYPE_TO_PLURAL mapping
        type_plural = TYPE_TO_PLURAL.get(page_type, page_type)
        s3_key = f"{user_id}/wiki/{type_plural}/{slug}.md"

        # Read markdown content from S3
        s3_obj = s3_client.get_object(Bucket=wiki_bucket, Key=s3_key)
        content = s3_obj["Body"].read().decode("utf-8")

        # Get metadata from DynamoDB
        metadata_resp = table.get_item(
            Key={
                "PK": f"USER#{user_id}",
                "SK": f"PAGE#{page_type}#{slug}",
            }
        )
        metadata_item = metadata_resp.get("Item", {})

        # Build a clean metadata dict (exclude PK/SK internal keys)
        metadata = {
            "title": metadata_item.get("title", ""),
            "pageType": metadata_item.get("pageType", page_type),
            "slug": metadata_item.get("slug", slug),
            "sources": metadata_item.get("sources", []),
            "related": metadata_item.get("related", []),
            "confidence": metadata_item.get("confidence", "medium"),
            "createdAt": metadata_item.get("createdAt", ""),
            "updatedAt": metadata_item.get("updatedAt", ""),
        }

        logger.info(
            "Page retrieved: user=%s, type=%s, slug=%s",
            user_id, page_type, slug,
        )

        return response(200, {
            "content": content,
            "metadata": metadata,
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


def search_handler(event, context):
    """GET /wiki/search?q={query}

    Queries the Metadata_Store GSI1 to filter pages by title prefix and
    type. Returns { results: [{ slug, title, type, confidence, updatedAt }] }.
    """
    try:
        user_id = _get_user_id(event)

        params = event.get("queryStringParameters") or {}
        q = params.get("q", "").strip()

        if not q:
            return response(400, {
                "error": "VALIDATION_ERROR",
                "message": "Missing required query parameter: q",
            })

        import boto3
        from boto3.dynamodb.conditions import Key

        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        table = ddb.Table(table_name)

        # Query GSI1 with title prefix search (lowercase)
        pk = f"USER#{user_id}"
        gsi1sk_prefix = f"TITLE#{q.lower()}"

        query_kwargs = {
            "IndexName": "GSI1",
            "KeyConditionExpression": Key("PK").eq(pk) & Key("GSI1SK").begins_with(gsi1sk_prefix),
        }

        items = []
        while True:
            resp = table.query(**query_kwargs)
            items.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key

        results = []
        for item in items:
            results.append({
                "slug": item.get("slug", ""),
                "title": item.get("title", ""),
                "type": item.get("pageType", ""),
                "confidence": item.get("confidence", "medium"),
                "updatedAt": item.get("updatedAt", ""),
            })

        logger.info(
            "Search completed: user=%s, query=%s, results=%d",
            user_id, q, len(results),
        )

        return response(200, {"results": results})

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


def query_handler(event, context):
    """POST /wiki/query

    Searches Metadata_Store for relevant pages, reads top-N page contents
    from Wiki_Store, invokes Bedrock with the question + context, and
    returns { answer, citations: [{ slug, title, type }] }.
    """
    try:
        user_id = _get_user_id(event)

        # Parse JSON body
        body = json.loads(event.get("body", "{}"))
        question = body.get("question", "").strip()

        if not question:
            return response(400, {
                "error": "VALIDATION_ERROR",
                "message": "Missing required field: question",
            })

        import boto3
        from boto3.dynamodb.conditions import Key

        s3_client = boto3.client("s3")
        ddb = boto3.resource("dynamodb")
        bedrock_client = boto3.client("bedrock-runtime")
        table_name = os.environ.get("METADATA_TABLE", "")
        wiki_bucket = os.environ.get("WIKI_BUCKET", "")
        model_id = os.environ.get("MODEL_ID", "amazon.nova-lite-v1:0")
        table = ddb.Table(table_name)

        # Query all pages for this user
        pk = f"USER#{user_id}"
        query_kwargs = {
            "KeyConditionExpression": Key("PK").eq(pk) & Key("SK").begins_with("PAGE#"),
        }

        all_pages = []
        while True:
            resp = table.query(**query_kwargs)
            all_pages.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key

        # Filter pages by keyword matching in title
        keywords = question.lower().split()
        scored_pages = []
        for page in all_pages:
            title = page.get("title", "").lower()
            score = sum(1 for kw in keywords if kw in title)
            if score > 0:
                scored_pages.append((score, page))

        # Sort by relevance score descending, take top 5
        scored_pages.sort(key=lambda x: x[0], reverse=True)
        top_pages = [p for _, p in scored_pages[:5]]

        # If no keyword matches, fall back to the most recently updated pages
        if not top_pages:
            sorted_by_date = sorted(
                all_pages,
                key=lambda p: p.get("updatedAt", ""),
                reverse=True,
            )
            top_pages = sorted_by_date[:5]

        # Read page contents from S3
        context_parts = []
        citations = []
        for page in top_pages:
            s3_key = page.get("s3Key", "")
            if not s3_key:
                continue
            try:
                s3_obj = s3_client.get_object(Bucket=wiki_bucket, Key=s3_key)
                page_content = s3_obj["Body"].read().decode("utf-8")
                page_title = page.get("title", "")
                page_slug = page.get("slug", "")
                page_type = page.get("pageType", "")
                context_parts.append(
                    f"## {page_title}\n\n{page_content}"
                )
                citations.append({
                    "slug": page_slug,
                    "title": page_title,
                    "type": page_type,
                })
            except ClientError:
                logger.warning("Could not read page from S3: %s", s3_key)
                continue

        # Build the prompt for Bedrock
        wiki_context = "\n\n---\n\n".join(context_parts) if context_parts else "No relevant wiki pages found."

        system_prompt = (
            "You are a knowledgeable assistant that answers questions based on "
            "the provided wiki context. Cite the relevant wiki pages in your "
            "answer using [[page-name]] notation. If the context does not "
            "contain enough information, say so honestly."
        )

        prompt = (
            f"Based on the following wiki pages, answer this question:\n\n"
            f"Question: {question}\n\n"
            f"Wiki Context:\n{wiki_context}\n\n"
            f"Provide a clear, well-structured answer with citations using "
            f"[[page-name]] notation."
        )

        # Invoke Bedrock
        request_body = json.dumps({
            "inputText": prompt,
            "textGenerationConfig": {
                "maxTokenCount": 4096,
                "temperature": 0.3,
            },
        })

        bedrock_resp = bedrock_client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=request_body,
        )
        response_body = json.loads(bedrock_resp["body"].read())

        # Extract answer text
        answer = ""
        if "results" in response_body and response_body["results"]:
            answer = response_body["results"][0].get("outputText", "")
        elif "outputText" in response_body:
            answer = response_body["outputText"]
        else:
            answer = json.dumps(response_body)

        logger.info(
            "Query completed: user=%s, question_len=%d, citations=%d",
            user_id, len(question), len(citations),
        )

        return response(200, {
            "answer": answer,
            "citations": citations,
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


def get_logs_handler(event, context):
    """GET /logs?limit={n}&nextToken={token}&type={opType}

    Queries Metadata_Store for log entries in reverse chronological order
    with pagination support. Returns { entries: [...], nextToken }.
    """
    try:
        user_id = _get_user_id(event)

        params = event.get("queryStringParameters") or {}
        limit = int(params.get("limit", "20"))
        next_token = params.get("nextToken")
        op_type = params.get("type")

        # Clamp limit to a reasonable range
        limit = max(1, min(limit, 100))

        import boto3
        from boto3.dynamodb.conditions import Key, Attr

        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        table = ddb.Table(table_name)

        pk = f"USER#{user_id}"
        query_kwargs = {
            "KeyConditionExpression": Key("PK").eq(pk) & Key("SK").begins_with("LOG#"),
            "ScanIndexForward": False,  # Reverse chronological order
            "Limit": limit,
        }

        # Filter by operation type if specified
        if op_type:
            query_kwargs["FilterExpression"] = Attr("operationType").eq(op_type)

        # Resume pagination from nextToken
        if next_token:
            try:
                exclusive_start_key = json.loads(next_token)
                query_kwargs["ExclusiveStartKey"] = exclusive_start_key
            except (json.JSONDecodeError, TypeError):
                return response(400, {
                    "error": "VALIDATION_ERROR",
                    "message": "Invalid nextToken format",
                })

        resp = table.query(**query_kwargs)
        items = resp.get("Items", [])

        # Build entries list (exclude internal PK/SK keys)
        entries = []
        for item in items:
            entries.append({
                "operationType": item.get("operationType", ""),
                "timestamp": item.get("timestamp", ""),
                "userId": item.get("userId", ""),
                "summary": item.get("summary", {}),
            })

        # Build nextToken from LastEvaluatedKey if present
        result_next_token = None
        last_key = resp.get("LastEvaluatedKey")
        if last_key:
            result_next_token = json.dumps(last_key)

        logger.info(
            "Logs retrieved: user=%s, count=%d, has_more=%s",
            user_id, len(entries), bool(result_next_token),
        )

        result = {"entries": entries}
        if result_next_token:
            result["nextToken"] = result_next_token

        return response(200, result)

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
