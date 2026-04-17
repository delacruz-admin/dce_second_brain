"""Unit tests for Lint Service handler.

Tests lint detection flows using moto for S3/DynamoDB mocking and
MagicMock for Bedrock contradiction checks.

Requirements: 6.1, 6.2, 6.3, 6.5, 6.6, 6.8
"""

import json
import os
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

import boto3
import pytest
from moto import mock_aws


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

TEST_USER_ID = "test-user-lint-123"
WIKI_BUCKET = "test-wiki-bucket"
RAW_BUCKET = "test-raw-bucket"
METADATA_TABLE = "test-metadata-table"
MODEL_ID = "amazon.nova-lite-v1:0"
STALE_THRESHOLD_DAYS = "90"

ENV_VARS = {
    "RAW_BUCKET": RAW_BUCKET,
    "WIKI_BUCKET": WIKI_BUCKET,
    "METADATA_TABLE": METADATA_TABLE,
    "MODEL_ID": MODEL_ID,
    "STALE_THRESHOLD_DAYS": STALE_THRESHOLD_DAYS,
    "AWS_DEFAULT_REGION": "us-east-1",
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_SECURITY_TOKEN": "testing",
    "AWS_SESSION_TOKEN": "testing",
}


def _apigw_event():
    """Build a minimal API Gateway proxy event with Cognito authorizer claims."""
    return {
        "httpMethod": "POST",
        "requestContext": {
            "authorizer": {
                "claims": {
                    "sub": TEST_USER_ID,
                }
            }
        },
        "pathParameters": {},
        "queryStringParameters": None,
        "headers": {},
        "body": None,
    }


def _create_aws_resources():
    """Create mocked S3 buckets and DynamoDB table."""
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


def _seed_wiki_page(s3_client, table, slug, page_type, content, updated_at=None, related=None):
    """Seed a wiki page in S3 and DynamoDB for testing."""
    type_plural_map = {
        "source": "sources",
        "entity": "entities",
        "concept": "concepts",
        "synthesis": "synthesis",
    }
    type_plural = type_plural_map.get(page_type, page_type)
    s3_key = f"{TEST_USER_ID}/wiki/{type_plural}/{slug}.md"

    s3_client.put_object(
        Bucket=WIKI_BUCKET,
        Key=s3_key,
        Body=content.encode("utf-8"),
    )

    now = datetime.now(timezone.utc).isoformat()
    if updated_at is None:
        updated_at = now

    table.put_item(Item={
        "PK": f"USER#{TEST_USER_ID}",
        "SK": f"PAGE#{page_type}#{slug}",
        "GSI1SK": f"TITLE#{slug}",
        "title": slug.replace("-", " ").title(),
        "pageType": page_type,
        "slug": slug,
        "s3Key": s3_key,
        "sources": [],
        "related": related or [],
        "confidence": "medium",
        "createdAt": now,
        "updatedAt": updated_at,
    })


def _mock_bedrock_no_contradictions():
    """Create a mock Bedrock client that returns no contradictions."""
    mock_client = MagicMock()
    body = MagicMock()
    body.read.return_value = json.dumps(
        {"results": [{"outputText": json.dumps({
            "hasContradictions": False,
            "contradictions": [],
        })}]}
    ).encode("utf-8")
    mock_client.invoke_model.return_value = {"body": body}
    return mock_client


# ------------------------------------------------------------------
# Tests
# ------------------------------------------------------------------


class TestLintHandler:
    """Tests for lint_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_lint_detects_orphan_pages(self):
        """Seed wiki with a page that has no incoming links, verify it appears in orphans."""
        s3_client, table = _create_aws_resources()

        # Page A links to Page B, but Page C has no incoming links (orphan)
        _seed_wiki_page(s3_client, table, "page-a", "entity",
                        "# Page A\n\nLinks to [[page-b]].")
        _seed_wiki_page(s3_client, table, "page-b", "entity",
                        "# Page B\n\nLinks to [[page-a]].")
        _seed_wiki_page(s3_client, table, "page-c", "concept",
                        "# Page C\n\nNo one links here.")

        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                return _mock_bedrock_no_contradictions()
            return original_boto3_client(service, **kwargs)

        event = _apigw_event()

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.lint.handler import lint_handler
            result = lint_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        orphan_slugs = [o["slug"] for o in body["orphans"]]
        assert "page-c" in orphan_slugs, (
            f"Expected 'page-c' in orphans, got: {orphan_slugs}"
        )
        # page-a and page-b link to each other, so neither should be orphan
        assert "page-a" not in orphan_slugs or "page-b" not in orphan_slugs

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_lint_detects_broken_links(self):
        """Seed wiki with a page containing [[nonexistent-page]], verify it appears in brokenLinks."""
        s3_client, table = _create_aws_resources()

        _seed_wiki_page(s3_client, table, "page-a", "entity",
                        "# Page A\n\nLinks to [[nonexistent-page]] and [[page-b]].")
        _seed_wiki_page(s3_client, table, "page-b", "entity",
                        "# Page B\n\nLinks to [[page-a]].")

        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                return _mock_bedrock_no_contradictions()
            return original_boto3_client(service, **kwargs)

        event = _apigw_event()

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.lint.handler import lint_handler
            result = lint_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        broken_targets = [b["brokenLink"] for b in body["brokenLinks"]]
        assert "nonexistent-page" in broken_targets, (
            f"Expected 'nonexistent-page' in brokenLinks, got: {broken_targets}"
        )


    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_lint_detects_stale_pages(self):
        """Seed wiki with a page updated 100 days ago, verify it appears in stale."""
        s3_client, table = _create_aws_resources()

        stale_date = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()
        recent_date = datetime.now(timezone.utc).isoformat()

        _seed_wiki_page(s3_client, table, "old-page", "entity",
                        "# Old Page\n\nThis is stale.",
                        updated_at=stale_date)
        _seed_wiki_page(s3_client, table, "new-page", "entity",
                        "# New Page\n\nThis is fresh. Links to [[old-page]].",
                        updated_at=recent_date)

        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                return _mock_bedrock_no_contradictions()
            return original_boto3_client(service, **kwargs)

        event = _apigw_event()

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.lint.handler import lint_handler
            result = lint_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        stale_slugs = [s["slug"] for s in body["stale"]]
        assert "old-page" in stale_slugs, (
            f"Expected 'old-page' in stale, got: {stale_slugs}"
        )
        assert "new-page" not in stale_slugs, (
            f"'new-page' should not be stale, got: {stale_slugs}"
        )

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_lint_creates_log_entry(self):
        """Run lint, verify a LOG# entry was created in DynamoDB."""
        s3_client, table = _create_aws_resources()

        _seed_wiki_page(s3_client, table, "page-a", "entity",
                        "# Page A\n\nSome content.")

        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                return _mock_bedrock_no_contradictions()
            return original_boto3_client(service, **kwargs)

        event = _apigw_event()

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.lint.handler import lint_handler
            result = lint_handler(event, None)

        assert result["statusCode"] == 200

        # Query DynamoDB for log entries
        from boto3.dynamodb.conditions import Key
        ddb = boto3.resource("dynamodb", region_name="us-east-1")
        tbl = ddb.Table(METADATA_TABLE)
        log_resp = tbl.query(
            KeyConditionExpression=(
                Key("PK").eq(f"USER#{TEST_USER_ID}")
                & Key("SK").begins_with("LOG#")
            ),
        )
        log_items = log_resp["Items"]
        assert len(log_items) >= 1, "Expected at least one log entry after lint"

        # Verify the log entry has lint operation type
        lint_logs = [item for item in log_items if item.get("operationType") == "lint"]
        assert len(lint_logs) >= 1, (
            f"Expected a lint log entry, got operations: "
            f"{[item.get('operationType') for item in log_items]}"
        )

        # Verify summary fields
        summary = lint_logs[0].get("summary", {})
        assert "orphanCount" in summary or "pagesScanned" in summary, (
            f"Log summary missing expected fields: {summary}"
        )

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_lint_empty_wiki(self):
        """Run lint on empty wiki, verify empty report."""
        _create_aws_resources()

        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                return _mock_bedrock_no_contradictions()
            return original_boto3_client(service, **kwargs)

        event = _apigw_event()

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.lint.handler import lint_handler
            result = lint_handler(event, None)

        assert result["statusCode"] == 200
        body = json.loads(result["body"])

        assert body["orphans"] == [], f"Expected empty orphans, got: {body['orphans']}"
        assert body["brokenLinks"] == [], f"Expected empty brokenLinks, got: {body['brokenLinks']}"
        assert body["contradictions"] == [], f"Expected empty contradictions, got: {body['contradictions']}"
        assert body["stale"] == [], f"Expected empty stale, got: {body['stale']}"
