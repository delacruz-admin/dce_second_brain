"""Backend integration tests — end-to-end flows across services.

Tests the full request lifecycle for each major feature: ingest, query,
lint, search, and logs. Uses moto for AWS mocking and unittest.mock for
Bedrock responses.

Requirements: 1.1, 1.5, 2.1, 3.1, 5.1, 6.1
"""

import base64
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

import boto3
import pytest
from moto import mock_aws

# Ensure the functions directory is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from conftest import (
    TEST_USER_ID,
    RAW_BUCKET,
    WIKI_BUCKET,
    METADATA_TABLE,
    MODEL_ID,
    ENV_VARS,
    create_aws_resources,
    apigw_event,
    build_multipart_body,
    make_bedrock_response,
    make_bedrock_client_with_responses,
    seed_wiki_page,
    seed_log_entry,
)


# ------------------------------------------------------------------
# 1. Ingest flow integration test
# ------------------------------------------------------------------


class TestIngestFlow:
    """End-to-end: upload → ingest → verify pages in S3 + metadata in DynamoDB."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_upload_then_ingest_creates_wiki_pages_and_log(self):
        """Upload a file, trigger ingest with mocked Bedrock, verify full output."""
        s3_client, table = create_aws_resources()

        # --- Step 1: Upload a .txt file ---
        file_content = b"Andrej Karpathy is an AI researcher who worked on neural networks at Tesla."
        boundary = "IntegrationBoundary"
        body_bytes = build_multipart_body("research-notes.txt", file_content, boundary)
        body_b64 = base64.b64encode(body_bytes).decode("utf-8")

        upload_event = apigw_event(
            body=body_b64,
            headers={"content-type": f"multipart/form-data; boundary=----{boundary}"},
            is_base64_encoded=True,
            http_method="POST",
        )

        from functions.ingest.handler import upload_handler

        upload_result = upload_handler(upload_event, None)

        assert upload_result["statusCode"] == 200
        upload_body = json.loads(upload_result["body"])
        source_id = upload_body["sourceId"]
        assert upload_body["filename"] == "research-notes.txt"

        # Verify file landed in S3
        raw_key = f"{TEST_USER_ID}/raw/{source_id}_research-notes.txt"
        raw_obj = s3_client.get_object(Bucket=RAW_BUCKET, Key=raw_key)
        assert raw_obj["Body"].read() == file_content

        # Verify upload metadata in DynamoDB
        upload_item = table.get_item(
            Key={"PK": f"USER#{TEST_USER_ID}", "SK": f"UPLOAD#{source_id}"}
        )["Item"]
        assert upload_item["filename"] == "research-notes.txt"
        assert upload_item["ingested"] is False

        # --- Step 2: Trigger ingest with mocked Bedrock ---
        bedrock_responses = [
            # generate_source_page response
            json.dumps({
                "summary": "A document about AI researcher Andrej Karpathy and neural networks.",
                "title": "Research Notes",
                "entities": [{"name": "Andrej Karpathy", "context": "AI researcher at Tesla."}],
                "concepts": [{"name": "Neural Networks", "context": "Core ML topic."}],
                "confidence": "high",
            }),
            # create_or_update_entity_page response
            "# Andrej Karpathy\n\nAI researcher known for work at Tesla and OpenAI.",
            # create_or_update_concept_page response
            "# Neural Networks\n\nA fundamental concept in machine learning.",
        ]

        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                return make_bedrock_client_with_responses(bedrock_responses)
            return original_boto3_client(service, **kwargs)

        ingest_event = apigw_event(
            path_parameters={"sourceId": source_id},
            http_method="POST",
        )

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.ingest.handler import ingest_handler
            ingest_result = ingest_handler(ingest_event, None)

        assert ingest_result["statusCode"] == 200
        ingest_body = json.loads(ingest_result["body"])
        assert len(ingest_body["pagesCreated"]) >= 1

        # --- Step 3: Verify wiki pages in S3 ---
        source_page_key = f"{TEST_USER_ID}/wiki/sources/research-notes.md"
        source_obj = s3_client.get_object(Bucket=WIKI_BUCKET, Key=source_page_key)
        source_content = source_obj["Body"].read().decode("utf-8")
        assert "Research Notes" in source_content

        # --- Step 4: Verify page metadata in DynamoDB ---
        source_meta = table.get_item(
            Key={"PK": f"USER#{TEST_USER_ID}", "SK": "PAGE#source#research-notes"}
        )["Item"]
        assert source_meta["pageType"] == "source"
        assert source_meta["slug"] == "research-notes"

        # --- Step 5: Verify log entry was created ---
        from boto3.dynamodb.conditions import Key

        log_resp = table.query(
            KeyConditionExpression=(
                Key("PK").eq(f"USER#{TEST_USER_ID}")
                & Key("SK").begins_with("LOG#")
            ),
        )
        log_items = log_resp["Items"]
        assert len(log_items) >= 1
        ingest_logs = [i for i in log_items if i.get("operationType") == "ingest"]
        assert len(ingest_logs) >= 1
        assert "sourceFile" in ingest_logs[0].get("summary", {})


# ------------------------------------------------------------------
# 2. Query flow integration test
# ------------------------------------------------------------------


class TestQueryFlow:
    """End-to-end: seed wiki → get index → get page → query with Bedrock → verify citations."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_index_then_page_then_query(self):
        """Seed data, call get_index, get_page, and query_handler in sequence."""
        s3_client, table = create_aws_resources()

        # Seed wiki pages
        seed_wiki_page(
            s3_client, table, "andrej-karpathy", "entity",
            "---\ntitle: Andrej Karpathy\ntype: entity\n---\n\n# Andrej Karpathy\n\nAI researcher at Tesla.",
            title="Andrej Karpathy",
        )
        seed_wiki_page(
            s3_client, table, "neural-networks", "concept",
            "---\ntitle: Neural Networks\ntype: concept\n---\n\n# Neural Networks\n\nFundamental ML concept.",
            title="Neural Networks",
        )
        seed_wiki_page(
            s3_client, table, "lecture-notes", "source",
            "---\ntitle: Lecture Notes\ntype: source\n---\n\n# Lecture Notes\n\nNotes from a lecture.",
            title="Lecture Notes",
        )
        seed_wiki_page(
            s3_client, table, "ai-comparison", "synthesis",
            "---\ntitle: AI Comparison\ntype: synthesis\n---\n\n# AI Comparison\n\nComparing approaches.",
            title="AI Comparison",
        )

        # --- Step 1: get_index_handler → verify categorized response ---
        index_event = apigw_event()

        from functions.query.handler import get_index_handler

        index_result = get_index_handler(index_event, None)

        assert index_result["statusCode"] == 200
        index_body = json.loads(index_result["body"])
        assert len(index_body["sources"]) == 1
        assert len(index_body["entities"]) == 1
        assert len(index_body["concepts"]) == 1
        assert len(index_body["synthesis"]) == 1

        # --- Step 2: get_page_handler → verify content returned ---
        page_event = apigw_event(
            path_parameters={"type": "entity", "slug": "andrej-karpathy"},
        )

        from functions.query.handler import get_page_handler

        page_result = get_page_handler(page_event, None)

        assert page_result["statusCode"] == 200
        page_body = json.loads(page_result["body"])
        assert "Andrej Karpathy" in page_body["content"]
        assert page_body["metadata"]["pageType"] == "entity"
        assert page_body["metadata"]["slug"] == "andrej-karpathy"

        # --- Step 3: query_handler with mocked Bedrock → verify answer + citations ---
        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                mock_client = MagicMock()
                mock_body = MagicMock()
                mock_body.read.return_value = json.dumps({
                    "results": [{
                        "outputText": (
                            "Andrej Karpathy is an AI researcher. "
                            "He is known for his work on [[neural-networks]] at Tesla."
                        )
                    }]
                }).encode("utf-8")
                mock_client.invoke_model.return_value = {"body": mock_body}
                return mock_client
            return original_boto3_client(service, **kwargs)

        query_event = apigw_event(
            body=json.dumps({"question": "Who is Andrej Karpathy?"}),
            http_method="POST",
        )

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.query.handler import query_handler
            query_result = query_handler(query_event, None)

        assert query_result["statusCode"] == 200
        query_body = json.loads(query_result["body"])

        assert "answer" in query_body
        assert len(query_body["answer"]) > 0

        assert "citations" in query_body
        assert len(query_body["citations"]) >= 1
        citation_slugs = [c["slug"] for c in query_body["citations"]]
        assert "andrej-karpathy" in citation_slugs


# ------------------------------------------------------------------
# 3. Lint flow integration test
# ------------------------------------------------------------------


class TestLintFlow:
    """End-to-end: seed wiki with known issues → lint → verify report + log."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_lint_detects_orphans_broken_links_and_stale_pages(self):
        """Seed wiki with an orphan, a broken link, and a stale page, then lint."""
        s3_client, table = create_aws_resources()

        stale_date = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()

        # page-a links to page-b (page-b is NOT orphan)
        seed_wiki_page(
            s3_client, table, "page-a", "entity",
            "# Page A\n\nLinks to [[page-b]] and [[nonexistent-page]].",
        )
        # page-b links back to page-a (page-a is NOT orphan)
        seed_wiki_page(
            s3_client, table, "page-b", "entity",
            "# Page B\n\nLinks to [[page-a]].",
        )
        # orphan-page has no incoming links from any other page
        seed_wiki_page(
            s3_client, table, "orphan-page", "concept",
            "# Orphan Page\n\nNo one links here.",
        )
        # stale-page was updated 100 days ago
        seed_wiki_page(
            s3_client, table, "stale-page", "entity",
            "# Stale Page\n\nThis is old content.",
            updated_at=stale_date,
        )

        # Mock Bedrock to return no contradictions
        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                mock_client = MagicMock()
                mock_body = MagicMock()
                mock_body.read.return_value = json.dumps({
                    "results": [{
                        "outputText": json.dumps({
                            "hasContradictions": False,
                            "contradictions": [],
                        })
                    }]
                }).encode("utf-8")
                mock_client.invoke_model.return_value = {"body": mock_body}
                return mock_client
            return original_boto3_client(service, **kwargs)

        lint_event = apigw_event(http_method="POST")

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.lint.handler import lint_handler
            lint_result = lint_handler(lint_event, None)

        assert lint_result["statusCode"] == 200
        lint_body = json.loads(lint_result["body"])

        # Verify orphan detection
        orphan_slugs = [o["slug"] for o in lint_body["orphans"]]
        assert "orphan-page" in orphan_slugs
        # stale-page also has no incoming links, so it's an orphan too
        assert "stale-page" in orphan_slugs

        # Verify broken link detection
        broken_targets = [b["brokenLink"] for b in lint_body["brokenLinks"]]
        assert "nonexistent-page" in broken_targets

        # Verify stale page detection
        stale_slugs = [s["slug"] for s in lint_body["stale"]]
        assert "stale-page" in stale_slugs
        assert "page-a" not in stale_slugs

        # Verify log entry was created
        from boto3.dynamodb.conditions import Key

        log_resp = table.query(
            KeyConditionExpression=(
                Key("PK").eq(f"USER#{TEST_USER_ID}")
                & Key("SK").begins_with("LOG#")
            ),
        )
        lint_logs = [i for i in log_resp["Items"] if i.get("operationType") == "lint"]
        assert len(lint_logs) >= 1
        summary = lint_logs[0].get("summary", {})
        assert "orphanCount" in summary
        assert "brokenLinkCount" in summary
        assert "staleCount" in summary


# ------------------------------------------------------------------
# 4. Search flow integration test
# ------------------------------------------------------------------


class TestSearchFlow:
    """End-to-end: seed DynamoDB with pages → search → verify results match."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_search_returns_matching_pages(self):
        """Seed pages with GSI1 entries, search by prefix, verify correct results."""
        s3_client, table = create_aws_resources()

        seed_wiki_page(
            s3_client, table, "neural-networks", "concept",
            "# Neural Networks\n\nML concept.",
            title="Neural Networks",
        )
        seed_wiki_page(
            s3_client, table, "natural-language", "concept",
            "# Natural Language\n\nNLP concept.",
            title="Natural Language",
        )
        seed_wiki_page(
            s3_client, table, "andrej-karpathy", "entity",
            "# Andrej Karpathy\n\nAI researcher.",
            title="Andrej Karpathy",
        )

        # Search for pages starting with "n" — should match neural-networks and natural-language
        search_event = apigw_event(
            query_string_parameters={"q": "n"},
        )

        from functions.query.handler import search_handler

        search_result = search_handler(search_event, None)

        assert search_result["statusCode"] == 200
        search_body = json.loads(search_result["body"])
        result_slugs = [r["slug"] for r in search_body["results"]]

        assert "neural-networks" in result_slugs
        assert "natural-language" in result_slugs
        assert "andrej-karpathy" not in result_slugs

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_search_empty_query_returns_400(self):
        """Search with empty query returns validation error."""
        create_aws_resources()

        search_event = apigw_event(
            query_string_parameters={"q": ""},
        )

        from functions.query.handler import search_handler

        result = search_handler(search_event, None)

        assert result["statusCode"] == 400
        body = json.loads(result["body"])
        assert body["error"] == "VALIDATION_ERROR"


# ------------------------------------------------------------------
# 5. Logs flow integration test
# ------------------------------------------------------------------


class TestLogsFlow:
    """End-to-end: seed log entries → get_logs → verify order and pagination."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_logs_reverse_chronological_with_pagination(self):
        """Seed log entries, verify reverse chronological order and pagination."""
        _, table = create_aws_resources()

        # Seed 5 log entries with distinct timestamps
        timestamps = [
            f"2025-01-{10 + i:02d}T10:00:00+00:00"
            for i in range(5)
        ]
        for i, ts in enumerate(timestamps):
            seed_log_entry(
                table,
                operation="ingest",
                summary={"sourceFile": f"doc-{i}.txt", "pagesCreated": [f"page-{i}"]},
                timestamp=ts,
            )

        # --- Page 1: limit=2 ---
        logs_event = apigw_event(
            query_string_parameters={"limit": "2"},
        )

        from functions.query.handler import get_logs_handler

        result1 = get_logs_handler(logs_event, None)

        assert result1["statusCode"] == 200
        body1 = json.loads(result1["body"])

        assert len(body1["entries"]) == 2
        assert "nextToken" in body1

        # Verify reverse chronological order
        ts0 = body1["entries"][0]["timestamp"]
        ts1 = body1["entries"][1]["timestamp"]
        assert ts0 >= ts1, f"Expected {ts0} >= {ts1}"

        # --- Page 2: use nextToken ---
        logs_event2 = apigw_event(
            query_string_parameters={"limit": "2", "nextToken": body1["nextToken"]},
        )

        result2 = get_logs_handler(logs_event2, None)

        assert result2["statusCode"] == 200
        body2 = json.loads(result2["body"])

        assert len(body2["entries"]) == 2

        # Page 2 entries should be older than page 1 entries
        assert body2["entries"][0]["timestamp"] < body1["entries"][-1]["timestamp"]

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_logs_filter_by_operation_type(self):
        """Seed mixed log entries, filter by type, verify only matching entries returned."""
        _, table = create_aws_resources()

        seed_log_entry(table, "ingest", {"sourceFile": "a.txt"}, "2025-01-10T10:00:00+00:00")
        seed_log_entry(table, "lint", {"pagesScanned": "5"}, "2025-01-11T10:00:00+00:00")
        seed_log_entry(table, "ingest", {"sourceFile": "b.txt"}, "2025-01-12T10:00:00+00:00")

        logs_event = apigw_event(
            query_string_parameters={"type": "lint"},
        )

        from functions.query.handler import get_logs_handler

        result = get_logs_handler(logs_event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        # All returned entries should be lint operations
        for entry in body["entries"]:
            assert entry["operationType"] == "lint"
