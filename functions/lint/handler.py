"""Lint Service — Lambda handler for wiki health checks.

Endpoints:
    POST /wiki/lint → lint_handler
"""

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone, timedelta

from botocore.exceptions import ClientError

logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Ensure shared module is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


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
# Handler
# ------------------------------------------------------------------

def lint_handler(event, context):
    """POST /wiki/lint

    Lists all wiki pages for the user from Metadata_Store, builds a link
    graph from wikilinks in each page, and detects:
      - Orphan pages (no incoming links, excluding index)
      - Broken links (references to non-existent pages)
      - Stale pages (updated > 90 days ago)
      - Contradictions between related pages (via Bedrock)

    Appends a Log_Entry with the lint summary and returns
    { orphans, brokenLinks, contradictions, stale }.
    """
    try:
        user_id = _get_user_id(event)

        import boto3
        from boto3.dynamodb.conditions import Key
        from shared.wiki_engine import WikiEngine

        # Initialize AWS clients
        s3_client = boto3.client("s3")
        bedrock_client = boto3.client("bedrock-runtime")
        ddb = boto3.resource("dynamodb")
        table_name = os.environ.get("METADATA_TABLE", "")
        table = ddb.Table(table_name)
        wiki_bucket = os.environ.get("WIKI_BUCKET", "")
        stale_threshold_days = int(os.environ.get("STALE_THRESHOLD_DAYS", "90"))

        engine = WikiEngine(
            user_id=user_id,
            bedrock_client=bedrock_client,
            s3_client=s3_client,
            ddb_resource=table,
        )

        # ----- Step 1: Query DynamoDB for all page records -----
        pk = f"USER#{user_id}"
        pages = []
        query_kwargs = {
            "KeyConditionExpression": Key("PK").eq(pk) & Key("SK").begins_with("PAGE#"),
        }
        while True:
            resp = table.query(**query_kwargs)
            pages.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            query_kwargs["ExclusiveStartKey"] = last_key

        logger.info("Lint: found %d page records for user %s", len(pages), user_id)

        # Build a lookup of known slugs and page metadata
        # slug -> page metadata dict
        known_slugs = {}
        for page in pages:
            slug = page.get("slug", "")
            if slug:
                known_slugs[slug] = page

        # ----- Step 2: Read each page's content from S3 and extract wikilinks -----
        wikilink_pattern = re.compile(r"\[\[([^\]]+)\]\]")

        # outgoing_links: slug -> set of slugs this page links to
        outgoing_links = {}
        # incoming_links: slug -> set of slugs that link to this page
        incoming_links = {slug: set() for slug in known_slugs}
        # page_contents: slug -> raw markdown content (for contradiction checks)
        page_contents = {}

        for slug, page_meta in known_slugs.items():
            s3_key = page_meta.get("s3Key", "")
            if not s3_key:
                outgoing_links[slug] = set()
                continue

            try:
                obj = s3_client.get_object(Bucket=wiki_bucket, Key=s3_key)
                content = obj["Body"].read().decode("utf-8")
                page_contents[slug] = content
            except Exception:
                logger.warning("Lint: could not read S3 object for slug '%s': %s", slug, s3_key)
                outgoing_links[slug] = set()
                continue

            # Extract wikilinks from content
            matches = wikilink_pattern.findall(content)
            linked_slugs = set(matches)
            outgoing_links[slug] = linked_slugs

            # Record incoming links
            for target_slug in linked_slugs:
                if target_slug in incoming_links:
                    incoming_links[target_slug].add(slug)

        # ----- Step 3: Detect orphan pages -----
        # Orphan = no incoming links from other pages, excluding index page
        orphans = []
        for slug in known_slugs:
            if slug == "index":
                continue
            if not incoming_links.get(slug):
                orphans.append({
                    "slug": slug,
                    "title": known_slugs[slug].get("title", slug),
                    "pageType": known_slugs[slug].get("pageType", ""),
                })

        # ----- Step 4: Detect broken wikilinks -----
        broken_links = []
        for slug, targets in outgoing_links.items():
            for target_slug in targets:
                if target_slug not in known_slugs:
                    broken_links.append({
                        "sourceSlug": slug,
                        "sourceTitle": known_slugs[slug].get("title", slug),
                        "brokenLink": target_slug,
                    })

        # ----- Step 5: Detect stale pages -----
        now = datetime.now(timezone.utc)
        stale_cutoff = now - timedelta(days=stale_threshold_days)
        stale = []
        for slug, page_meta in known_slugs.items():
            updated_at_str = page_meta.get("updatedAt", "")
            if not updated_at_str:
                continue
            try:
                updated_at = datetime.fromisoformat(updated_at_str.replace("Z", "+00:00"))
                if updated_at < stale_cutoff:
                    days_old = (now - updated_at).days
                    stale.append({
                        "slug": slug,
                        "title": page_meta.get("title", slug),
                        "pageType": page_meta.get("pageType", ""),
                        "updatedAt": updated_at_str,
                        "daysSinceUpdate": days_old,
                    })
            except (ValueError, TypeError):
                logger.warning("Lint: could not parse updatedAt for slug '%s': %s", slug, updated_at_str)

        # ----- Step 6: Detect contradictions via Bedrock -----
        contradictions = []
        MAX_CONTRADICTION_PAIRS = 10

        # Build pairs of related pages to compare
        pairs_checked = set()
        pairs_to_check = []

        for slug, page_meta in known_slugs.items():
            related = page_meta.get("related", [])
            for related_ref in related:
                # related entries may be wikilinks like "[[slug]]" or plain slugs
                related_slug = related_ref.strip("[]")
                if related_slug in known_slugs and related_slug != slug:
                    pair_key = tuple(sorted([slug, related_slug]))
                    if pair_key not in pairs_checked:
                        pairs_checked.add(pair_key)
                        pairs_to_check.append(pair_key)
                        if len(pairs_to_check) >= MAX_CONTRADICTION_PAIRS:
                            break
            if len(pairs_to_check) >= MAX_CONTRADICTION_PAIRS:
                break

        for slug_a, slug_b in pairs_to_check:
            content_a = page_contents.get(slug_a, "")
            content_b = page_contents.get(slug_b, "")
            if not content_a or not content_b:
                continue

            # Truncate content to keep Bedrock prompts reasonable
            max_content_len = 2000
            content_a_trimmed = content_a[:max_content_len]
            content_b_trimmed = content_b[:max_content_len]

            try:
                system_prompt = (
                    "You are a knowledge consistency checker. You compare two wiki pages "
                    "and identify factual contradictions between them. Respond with valid JSON only."
                )
                prompt = (
                    "Compare the following two wiki pages and identify any factual contradictions.\n\n"
                    f"PAGE A ({slug_a}):\n{content_a_trimmed}\n\n"
                    f"PAGE B ({slug_b}):\n{content_b_trimmed}\n\n"
                    "Respond with a JSON object:\n"
                    '{"hasContradictions": true/false, "contradictions": ["description of each contradiction"]}\n'
                    "If there are no contradictions, return {\"hasContradictions\": false, \"contradictions\": []}.\n"
                    "Respond ONLY with valid JSON. No markdown fences, no extra text."
                )

                response_text = engine._invoke_bedrock(prompt, system_prompt)

                try:
                    result = json.loads(response_text)
                except json.JSONDecodeError:
                    json_match = re.search(r"\{[\s\S]*\}", response_text)
                    if json_match:
                        result = json.loads(json_match.group())
                    else:
                        result = {"hasContradictions": False, "contradictions": []}

                if result.get("hasContradictions", False):
                    for desc in result.get("contradictions", []):
                        contradictions.append({
                            "pageA": slug_a,
                            "pageB": slug_b,
                            "description": desc,
                        })

            except Exception:
                logger.warning(
                    "Lint: Bedrock contradiction check failed for pair (%s, %s)",
                    slug_a, slug_b,
                )

        # ----- Step 7: Append log entry -----
        lint_summary = {
            "orphanCount": len(orphans),
            "brokenLinkCount": len(broken_links),
            "contradictionCount": len(contradictions),
            "staleCount": len(stale),
            "pagesScanned": len(pages),
        }
        engine.append_log("lint", lint_summary)

        logger.info(
            "Lint complete: user=%s, orphans=%d, broken=%d, contradictions=%d, stale=%d",
            user_id, len(orphans), len(broken_links), len(contradictions), len(stale),
        )

        # ----- Step 8: Return results -----
        return response(200, {
            "orphans": orphans,
            "brokenLinks": broken_links,
            "contradictions": contradictions,
            "stale": stale,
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
