"""Shared fixtures for backend integration tests.

Provides reusable AWS resource setup, API Gateway event builders,
and Bedrock mock helpers used across all integration test modules.
"""

import base64
import json
import os
import uuid
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock

import boto3
import pytest
from moto import mock_aws


# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------

TEST_USER_ID = "integration-test-user-001"
RAW_BUCKET = "test-raw-bucket"
WIKI_BUCKET = "test-wiki-bucket"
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


# ------------------------------------------------------------------
# AWS resource helpers
# ------------------------------------------------------------------

def create_aws_resources():
    """Create mocked S3 buckets and DynamoDB table with GSI1.

    Returns:
        Tuple of (s3_client, ddb_table).
    """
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


# ------------------------------------------------------------------
# API Gateway event builder
# ------------------------------------------------------------------

def apigw_event(
    body=None,
    path_parameters=None,
    query_string_parameters=None,
    headers=None,
    is_base64_encoded=False,
    http_method="GET",
    user_id=None,
):
    """Build an API Gateway proxy event with Cognito authorizer claims."""
    return {
        "httpMethod": http_method,
        "requestContext": {
            "authorizer": {
                "claims": {
                    "sub": user_id or TEST_USER_ID,
                }
            }
        },
        "pathParameters": path_parameters or {},
        "queryStringParameters": query_string_parameters,
        "headers": headers or {},
        "body": body,
        "isBase64Encoded": is_base64_encoded,
    }


# ------------------------------------------------------------------
# Multipart body builder
# ------------------------------------------------------------------

def build_multipart_body(filename: str, file_content: bytes, boundary: str = "TestBoundary"):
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


# ------------------------------------------------------------------
# Bedrock mock helpers
# ------------------------------------------------------------------

def make_bedrock_response(text: str) -> dict:
    """Create a mock Bedrock invoke_model return value."""
    body = MagicMock()
    body.read.return_value = json.dumps(
        {"results": [{"outputText": text}]}
    ).encode("utf-8")
    return {"body": body}


def make_bedrock_client_with_responses(responses: list[str]):
    """Create a mock Bedrock client that returns responses in order.

    Args:
        responses: List of text strings to return sequentially.

    Returns:
        A MagicMock bedrock-runtime client.
    """
    call_count = {"n": 0}
    mock_client = MagicMock()

    def invoke_side_effect(**kwargs):
        idx = min(call_count["n"], len(responses) - 1)
        call_count["n"] += 1
        return make_bedrock_response(responses[idx])

    mock_client.invoke_model.side_effect = invoke_side_effect
    return mock_client


# ------------------------------------------------------------------
# Wiki page seeding helpers
# ------------------------------------------------------------------

def seed_wiki_page(s3_client, table, slug, page_type, content,
                   updated_at=None, related=None, title=None):
    """Seed a wiki page in both S3 and DynamoDB."""
    from functions.shared.wiki_engine import TYPE_TO_PLURAL

    type_plural = TYPE_TO_PLURAL.get(page_type, page_type)
    s3_key = f"{TEST_USER_ID}/wiki/{type_plural}/{slug}.md"
    now = datetime.now(timezone.utc).isoformat()
    if updated_at is None:
        updated_at = now

    s3_client.put_object(
        Bucket=WIKI_BUCKET,
        Key=s3_key,
        Body=content.encode("utf-8"),
    )

    display_title = title or slug.replace("-", " ").title()

    table.put_item(Item={
        "PK": f"USER#{TEST_USER_ID}",
        "SK": f"PAGE#{page_type}#{slug}",
        "GSI1SK": f"TITLE#{slug}",
        "title": display_title,
        "pageType": page_type,
        "slug": slug,
        "s3Key": s3_key,
        "sources": [],
        "related": related or [],
        "confidence": "medium",
        "createdAt": now,
        "updatedAt": updated_at,
    })


def seed_log_entry(table, operation, summary, timestamp=None):
    """Seed a log entry in DynamoDB."""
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
