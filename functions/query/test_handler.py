"""Unit tests for Query Service handlers.

Tests index retrieval, page retrieval, search, query, and logs pagination
using moto for S3/DynamoDB mocking and MagicMock for Bedrock.

Requirements: 4.1, 4.2, 4.5, 5.1, 5.2, 5.3, 10.3
"""

import json
import os
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import boto3
import pytest
from moto import mock_aws


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

TEST_USER_ID = "test-user-query-456"
RAW_BUCKET = "test-raw-bucket"
WIKI_BUCKET = "test-wiki-bucket"
METADATA_TABLE = "test-metadata-table"
MODEL_ID = "amazon.nova-lite-v1:0"

ENV_VARS = {
    "RAW_BUCKET": RAW_BUCKET,
    "WIKI_BUCKET": WIKI_BUCKET,
    "METADATA_TABLE": METADATA_TABLE,
    "MODEL_ID": MODEL_ID,
    "AWS_DEFAULT_REGION": "us-east-1",
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_SECURITY_TOKEN": "testing",
    "AWS_SESSION_TOKEN": "testing",
}


def _apigw_event(
    body=None,
    path_parameters=None,
    query_string_parameters=None,
    headers=None,
    http_method="GET",
):
    """Build a minimal API Gateway proxy event with Cognito authorizer claims."""
    return {
        "httpMethod": http_method,
        "requestContext": {
            "authorizer": {
                "claims": {
                    "sub": TEST_USER_ID,
                }
            }
        },
        "pathParameters": path_parameters or {},
        "queryStringParameters": query_string_parameters,
        "headers": headers or {},
        "body": body,
        "isBase64Encoded": False,
    }


def _create_aws_resources():
    """Create mocked S3 buckets and DynamoDB table with GSI1. Returns (s3_client, ddb_table)."""
    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket=RAW_BUCKET)
    s3.create_bucket(Bucket=WIKI_BUCKET)

    dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
    table = dynamodb.create_table(
        TableName=METADATA_TABLE,
        KeySchema=[
            {"AttributeName": "PK", "KeyType": "HASH"},
            {"AttributeName": "SK", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[
            {"AttributeName": "PK", "AttributeType": "S"},
            {"AttributeName": "SK", "AttributeType": "S"},
            {"AttributeName": "GSI1SK", "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "GSI1",
                "KeySchema": [
                    {"AttributeName": "PK", "KeyType": "HASH"},
                    {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    return s3, table


def _seed_page(table, s3, page_type, slug, title, confidence="medium"):
    """Seed a wiki page in both DynamoDB and S3."""
    from functions.shared.wiki_engine import TYPE_TO_PLURAL

    type_plural = TYPE_TO_PLURAL.get(page_type, page_type)
    s3_key = f"{TEST_USER_ID}/wiki/{type_plural}/{slug}.md"
    now = datetime.now(timezone.utc).isoformat()

    md_content = f"---\ntitle: {title}\ntype: {page_type}\n---\n\n# {title}\n\nContent about {title}."
    s3.put_object(Bucket=WIKI_BUCKET, Key=s3_key, Body=md_content.encode())

    table.put_item(Item={
        "PK": f"USER#{TEST_USER_ID}",
        "SK": f"PAGE#{page_type}#{slug}",
        "GSI1SK": f"TITLE#{slug}",
        "title": title,
        "pageType": page_type,
        "slug": slug,
        "s3Key": s3_key,
        "sources": [],
        "related": [],
        "confidence": confidence,
        "createdAt": now,
        "updatedAt": now,
    })


def _seed_log_entry(table, operation, summary, timestamp=None):
    """Seed a log entry in DynamoDB."""
    import uuid

    ts = timestamp or datetime.now(timezone.utc).isoformat()
    entry_id = str(uuid.uuid4())

    table.put_item(Item={
        "PK": f"USER#{TEST_USER_ID}",
        "SK": f"LOG#{ts}#{entry_id}",
        "operationType": operation,
        "timestamp": ts,
        "userId": TEST_USER_ID,
        "summary": summary,
    })


# ------------------------------------------------------------------
# get_index_handler tests
# ------------------------------------------------------------------


class TestGetIndexHandler:
    """Tests for get_index_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_get_index_returns_categorized_pages(self):
        """Seed pages of different types, verify response groups them correctly."""
        s3, table = _create_aws_resources()

        _seed_page(table, s3, "source", "lecture-notes", "Lecture Notes")
        _seed_page(table, s3, "entity", "andrej-karpathy", "Andrej Karpathy")
        _seed_page(table, s3, "concept", "neural-networks", "Neural Networks")
        _seed_page(table, s3, "synthesis", "ai-comparison", "AI Comparison")

        event = _apigw_event()

        from functions.query.handler import get_index_handler

        result = get_index_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        assert len(body["sources"]) == 1
        assert body["sources"][0]["slug"] == "lecture-notes"

        assert len(body["entities"]) == 1
        assert body["entities"][0]["slug"] == "andrej-karpathy"

        assert len(body["concepts"]) == 1
        assert body["concepts"][0]["slug"] == "neural-networks"

        assert len(body["synthesis"]) == 1
        assert body["synthesis"][0]["slug"] == "ai-comparison"


# ------------------------------------------------------------------
# get_page_handler tests
# ------------------------------------------------------------------


class TestGetPageHandler:
    """Tests for get_page_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_get_page_returns_content_and_metadata(self):
        """Seed S3 with markdown and DynamoDB with metadata, verify response."""
        s3, table = _create_aws_resources()

        _seed_page(table, s3, "entity", "andrej-karpathy", "Andrej Karpathy", "high")

        event = _apigw_event(
            path_parameters={"type": "entity", "slug": "andrej-karpathy"},
        )

        from functions.query.handler import get_page_handler

        result = get_page_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        assert "content" in body
        assert "Andrej Karpathy" in body["content"]

        assert "metadata" in body
        assert body["metadata"]["title"] == "Andrej Karpathy"
        assert body["metadata"]["pageType"] == "entity"
        assert body["metadata"]["slug"] == "andrej-karpathy"
        assert body["metadata"]["confidence"] == "high"

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_get_page_not_found(self):
        """Request non-existent page returns 404."""
        _create_aws_resources()

        event = _apigw_event(
            path_parameters={"type": "entity", "slug": "nonexistent-page"},
        )

        from functions.query.handler import get_page_handler

        result = get_page_handler(event, None)

        assert result["statusCode"] == 404
        body = json.loads(result["body"])
        assert body["error"] == "NOT_FOUND"


# ------------------------------------------------------------------
# search_handler tests
# ------------------------------------------------------------------


class TestSearchHandler:
    """Tests for search_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_search_by_title_prefix(self):
        """Seed DynamoDB with GSI1 entries, search by prefix, verify matching results."""
        s3, table = _create_aws_resources()

        _seed_page(table, s3, "entity", "andrej-karpathy", "Andrej Karpathy")
        _seed_page(table, s3, "concept", "neural-networks", "Neural Networks")
        _seed_page(table, s3, "concept", "natural-language", "Natural Language")

        # Search for pages starting with "n" (should match neural-networks and natural-language)
        event = _apigw_event(
            query_string_parameters={"q": "n"},
        )

        from functions.query.handler import search_handler

        result = search_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])
        slugs = [r["slug"] for r in body["results"]]
        assert "neural-networks" in slugs
        assert "natural-language" in slugs
        # andrej-karpathy should NOT match prefix "n"
        assert "andrej-karpathy" not in slugs


# ------------------------------------------------------------------
# query_handler tests
# ------------------------------------------------------------------


class TestQueryHandler:
    """Tests for query_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_query_returns_answer_with_citations(self):
        """Seed wiki data, mock Bedrock response, verify answer and citations."""
        s3, table = _create_aws_resources()

        _seed_page(table, s3, "entity", "andrej-karpathy", "Andrej Karpathy")
        _seed_page(table, s3, "concept", "neural-networks", "Neural Networks")

        # Mock Bedrock client
        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                mock_client = MagicMock()
                mock_body = MagicMock()
                mock_body.read.return_value = json.dumps({
                    "results": [{
                        "outputText": "Andrej Karpathy is known for his work on [[neural-networks]]."
                    }]
                }).encode("utf-8")
                mock_client.invoke_model.return_value = {"body": mock_body}
                return mock_client
            return original_boto3_client(service, **kwargs)

        body = json.dumps({"question": "Who is Andrej Karpathy?"})
        event = _apigw_event(body=body, http_method="POST")

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.query.handler import query_handler
            result = query_handler(event, None)

        assert result["statusCode"] == 200
        resp_body = json.loads(result["body"])

        assert "answer" in resp_body
        assert len(resp_body["answer"]) > 0

        assert "citations" in resp_body
        assert len(resp_body["citations"]) >= 1
        citation_slugs = [c["slug"] for c in resp_body["citations"]]
        # The question mentions "Andrej" and "Karpathy" which should match the entity
        assert "andrej-karpathy" in citation_slugs


# ------------------------------------------------------------------
# get_logs_handler tests
# ------------------------------------------------------------------


class TestGetLogsHandler:
    """Tests for get_logs_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_get_logs_pagination(self):
        """Seed multiple log entries, verify pagination with limit and nextToken."""
        _, table = _create_aws_resources()

        # Seed 5 log entries with distinct timestamps
        # Use string values in summary to avoid DynamoDB Decimal serialization issues
        for i in range(5):
            _seed_log_entry(
                table,
                operation="ingest",
                summary={"sourceFile": f"doc-{i}.txt", "pagesCreated": [f"page-{i}"]},
                timestamp=f"2025-01-{15 + i:02d}T10:00:00+00:00",
            )

        # Request first page with limit=2
        event = _apigw_event(
            query_string_parameters={"limit": "2"},
        )

        from functions.query.handler import get_logs_handler

        result = get_logs_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        assert len(body["entries"]) == 2
        assert "nextToken" in body

        # Verify reverse chronological order (most recent first)
        ts0 = body["entries"][0]["timestamp"]
        ts1 = body["entries"][1]["timestamp"]
        assert ts0 >= ts1

        # Request second page using nextToken
        event2 = _apigw_event(
            query_string_parameters={"limit": "2", "nextToken": body["nextToken"]},
        )

        result2 = get_logs_handler(event2, None)

        assert result2["statusCode"] == 200
        body2 = json.loads(result2["body"])
        assert len(body2["entries"]) == 2

        # Entries from page 2 should be older than page 1
        assert body2["entries"][0]["timestamp"] < body["entries"][-1]["timestamp"]
