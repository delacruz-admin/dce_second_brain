"""Unit tests for Ingest Service handlers.

Tests upload, ingest, and save-synthesis flows using moto for S3/DynamoDB
mocking and MagicMock for Bedrock.

Requirements: 2.1, 2.4, 2.5, 2.6, 3.1, 5.5
"""

import base64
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

TEST_USER_ID = "test-user-abc-123"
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
    is_base64_encoded=False,
    http_method="POST",
):
    """Build a minimal API Gateway proxy event with Cognito authorizer claims."""
    event = {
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
        "isBase64Encoded": is_base64_encoded,
    }
    return event


def _multipart_body(filename: str, file_content: bytes, boundary: str = "----TestBoundary"):
    """Build a multipart/form-data body with a single file part."""
    parts = []
    parts.append(f"------{boundary}\r\n".encode())
    parts.append(
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'.encode()
    )
    parts.append(b"Content-Type: application/octet-stream\r\n")
    parts.append(b"\r\n")
    parts.append(file_content)
    parts.append(f"\r\n------{boundary}--\r\n".encode())
    return b"".join(parts)


def _create_aws_resources():
    """Create mocked S3 buckets and DynamoDB table. Returns (s3_client, ddb_table)."""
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


def _mock_bedrock_response(text):
    """Create a mock Bedrock response body returning the given text."""
    mock_body = MagicMock()
    mock_body.read.return_value = json.dumps(
        {"results": [{"outputText": text}]}
    ).encode("utf-8")
    return {"body": mock_body}


# ------------------------------------------------------------------
# Upload handler tests
# ------------------------------------------------------------------


class TestUploadHandler:
    """Tests for upload_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_upload_valid_file(self):
        """Valid .txt file upload creates S3 object and DynamoDB record."""
        _create_aws_resources()

        file_content = b"Hello, this is a test document."
        boundary = "TestBoundary"
        body_bytes = _multipart_body("notes.txt", file_content, boundary)
        body_b64 = base64.b64encode(body_bytes).decode("utf-8")

        event = _apigw_event(
            body=body_b64,
            headers={"content-type": f"multipart/form-data; boundary=----{boundary}"},
            is_base64_encoded=True,
        )

        from functions.ingest.handler import upload_handler

        result = upload_handler(event, None)

        assert result["statusCode"] == 200
        resp_body = json.loads(result["body"])
        assert "sourceId" in resp_body
        assert resp_body["filename"] == "notes.txt"
        assert "uploadedAt" in resp_body

        # Verify S3 object was created
        s3 = boto3.client("s3", region_name="us-east-1")
        source_id = resp_body["sourceId"]
        s3_key = f"{TEST_USER_ID}/raw/{source_id}_notes.txt"
        obj = s3.get_object(Bucket=RAW_BUCKET, Key=s3_key)
        assert obj["Body"].read() == file_content

        # Verify DynamoDB record
        ddb = boto3.resource("dynamodb", region_name="us-east-1")
        table = ddb.Table(METADATA_TABLE)
        item = table.get_item(
            Key={"PK": f"USER#{TEST_USER_ID}", "SK": f"UPLOAD#{source_id}"}
        )["Item"]
        assert item["filename"] == "notes.txt"
        assert item["sourceId"] == source_id

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_upload_invalid_format(self):
        """Upload a .png file returns 400 with VALIDATION_ERROR."""
        _create_aws_resources()

        file_content = b"\x89PNG\r\n\x1a\n fake png data"
        boundary = "TestBoundary"
        body_bytes = _multipart_body("image.png", file_content, boundary)
        body_b64 = base64.b64encode(body_bytes).decode("utf-8")

        event = _apigw_event(
            body=body_b64,
            headers={"content-type": f"multipart/form-data; boundary=----{boundary}"},
            is_base64_encoded=True,
        )

        from functions.ingest.handler import upload_handler

        result = upload_handler(event, None)

        assert result["statusCode"] == 400
        resp_body = json.loads(result["body"])
        assert resp_body["error"] == "VALIDATION_ERROR"
        assert "Unsupported" in resp_body["message"]

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_upload_oversized_file(self):
        """Upload a file > 10MB returns 413 with FILE_TOO_LARGE."""
        _create_aws_resources()

        # Create a file just over 10 MB
        file_content = b"x" * (10 * 1024 * 1024 + 1)
        boundary = "TestBoundary"
        body_bytes = _multipart_body("big.txt", file_content, boundary)
        body_b64 = base64.b64encode(body_bytes).decode("utf-8")

        event = _apigw_event(
            body=body_b64,
            headers={"content-type": f"multipart/form-data; boundary=----{boundary}"},
            is_base64_encoded=True,
        )

        from functions.ingest.handler import upload_handler

        result = upload_handler(event, None)

        assert result["statusCode"] == 413
        resp_body = json.loads(result["body"])
        assert resp_body["error"] == "FILE_TOO_LARGE"


# ------------------------------------------------------------------
# Ingest handler tests
# ------------------------------------------------------------------


class TestIngestHandler:
    """Tests for ingest_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_ingest_creates_pages(self):
        """Ingest with mocked Bedrock creates source + entity/concept pages."""
        s3_client, table = _create_aws_resources()

        # Seed an upload record and raw file
        source_id = "src-test-001"
        raw_key = f"{TEST_USER_ID}/raw/{source_id}_doc.txt"
        raw_content = "Document about neural networks by Andrej Karpathy."

        s3_client.put_object(Bucket=RAW_BUCKET, Key=raw_key, Body=raw_content.encode())
        table.put_item(Item={
            "PK": f"USER#{TEST_USER_ID}",
            "SK": f"UPLOAD#{source_id}",
            "sourceId": source_id,
            "filename": "doc.txt",
            "s3Key": raw_key,
            "uploadedAt": datetime.now(timezone.utc).isoformat(),
            "ingested": False,
        })

        # Mock Bedrock responses: generate_source_page, entity page, concept page
        llm_source_response = json.dumps({
            "summary": "A document about neural networks.",
            "title": "Neural Networks Doc",
            "entities": [{"name": "Andrej Karpathy", "context": "AI researcher."}],
            "concepts": [{"name": "Neural Networks", "context": "Core topic."}],
            "confidence": "high",
        })

        mock_bedrock_body = MagicMock()
        # The handler creates a new bedrock client each time; we need to mock boto3.client
        # to return our mock for bedrock-runtime
        def _make_bedrock_response(text):
            body = MagicMock()
            body.read.return_value = json.dumps(
                {"results": [{"outputText": text}]}
            ).encode("utf-8")
            return {"body": body}

        call_count = {"n": 0}
        responses = [
            llm_source_response,  # generate_source_page
            "# Andrej Karpathy\n\nAI researcher.",  # entity page
            "# Neural Networks\n\nCore ML concept.",  # concept page
        ]

        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                mock_client = MagicMock()
                def invoke_side_effect(**kw):
                    idx = min(call_count["n"], len(responses) - 1)
                    call_count["n"] += 1
                    return _make_bedrock_response(responses[idx])
                mock_client.invoke_model.side_effect = invoke_side_effect
                return mock_client
            return original_boto3_client(service, **kwargs)

        event = _apigw_event(
            path_parameters={"sourceId": source_id},
        )

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.ingest.handler import ingest_handler
            result = ingest_handler(event, None)

        assert result["statusCode"] == 200
        resp_body = json.loads(result["body"])
        assert "pagesCreated" in resp_body
        assert len(resp_body["pagesCreated"]) >= 1  # At least the source page

        # Verify source page exists in S3
        s3 = boto3.client("s3", region_name="us-east-1")
        source_page_key = f"{TEST_USER_ID}/wiki/sources/neural-networks-doc.md"
        obj = s3.get_object(Bucket=WIKI_BUCKET, Key=source_page_key)
        content = obj["Body"].read().decode("utf-8")
        assert "Neural Networks Doc" in content

        # Verify metadata in DynamoDB
        ddb = boto3.resource("dynamodb", region_name="us-east-1")
        tbl = ddb.Table(METADATA_TABLE)
        item = tbl.get_item(
            Key={"PK": f"USER#{TEST_USER_ID}", "SK": "PAGE#source#neural-networks-doc"}
        )["Item"]
        assert item["pageType"] == "source"

        # Verify a log entry was written
        from boto3.dynamodb.conditions import Key
        log_resp = tbl.query(
            KeyConditionExpression=Key("PK").eq(f"USER#{TEST_USER_ID}") & Key("SK").begins_with("LOG#"),
        )
        assert len(log_resp["Items"]) >= 1

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_ingest_missing_source(self):
        """Ingest with non-existent sourceId returns 404."""
        _create_aws_resources()

        event = _apigw_event(
            path_parameters={"sourceId": "src-nonexistent"},
        )

        from functions.ingest.handler import ingest_handler

        result = ingest_handler(event, None)

        assert result["statusCode"] == 404
        resp_body = json.loads(result["body"])
        assert resp_body["error"] == "NOT_FOUND"


# ------------------------------------------------------------------
# Save synthesis handler tests
# ------------------------------------------------------------------


class TestSaveSynthesisHandler:
    """Tests for save_synthesis_handler."""

    @mock_aws
    @patch.dict(os.environ, ENV_VARS)
    def test_save_synthesis(self):
        """Save synthesis with title/content/citations creates page in S3 and DynamoDB."""
        _create_aws_resources()

        # Mock Bedrock client (synthesis doesn't call Bedrock directly,
        # but WikiEngine constructor accepts it)
        original_boto3_client = boto3.client

        def mock_boto3_client(service, **kwargs):
            if service == "bedrock-runtime":
                return MagicMock()
            return original_boto3_client(service, **kwargs)

        body = json.dumps({
            "title": "Transformer Comparison",
            "content": "GPT and BERT differ in their architecture approach.",
            "citations": ["gpt-overview", "bert-overview"],
        })

        event = _apigw_event(body=body)

        with patch("boto3.client", side_effect=mock_boto3_client):
            from functions.ingest.handler import save_synthesis_handler
            result = save_synthesis_handler(event, None)

        assert result["statusCode"] == 200
        resp_body = json.loads(result["body"])
        assert resp_body["pageType"] == "synthesis"
        assert "pageSlug" in resp_body

        slug = resp_body["pageSlug"]

        # Verify synthesis page in S3
        s3 = boto3.client("s3", region_name="us-east-1")
        s3_key = f"{TEST_USER_ID}/wiki/synthesis/{slug}.md"
        obj = s3.get_object(Bucket=WIKI_BUCKET, Key=s3_key)
        content = obj["Body"].read().decode("utf-8")
        assert "Transformer Comparison" in content
        assert "[[gpt-overview]]" in content
        assert "[[bert-overview]]" in content

        # Verify DynamoDB metadata
        ddb = boto3.resource("dynamodb", region_name="us-east-1")
        tbl = ddb.Table(METADATA_TABLE)
        item = tbl.get_item(
            Key={"PK": f"USER#{TEST_USER_ID}", "SK": f"PAGE#synthesis#{slug}"}
        )["Item"]
        assert item["pageType"] == "synthesis"
        assert item["title"] == "Transformer Comparison"
