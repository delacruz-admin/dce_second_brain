"""Unit tests for WikiEngine core helpers and validate_upload."""

import json
import os
import re
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import boto3
import pytest
import yaml
from moto import mock_aws

from functions.shared.wiki_engine import (
    ALLOWED_EXTENSIONS,
    CONFIDENCE_LEVELS,
    DEFAULT_MAX_FILE_SIZE_BYTES,
    PAGE_TYPES,
    TYPE_TO_PLURAL,
    WikiEngine,
    validate_upload,
)


# ------------------------------------------------------------------ #
# validate_upload tests
# ------------------------------------------------------------------ #


class TestValidateUpload:
    """Tests for the module-level validate_upload function."""

    def test_valid_txt_file(self):
        is_valid, err = validate_upload("notes.txt", 1024)
        assert is_valid is True
        assert err == ""

    def test_valid_md_file(self):
        is_valid, err = validate_upload("readme.md", 5 * 1024 * 1024)
        assert is_valid is True
        assert err == ""

    def test_valid_pdf_file(self):
        is_valid, err = validate_upload("paper.pdf", 10 * 1024 * 1024)
        assert is_valid is True
        assert err == ""

    def test_valid_html_file(self):
        is_valid, err = validate_upload("page.html", 100)
        assert is_valid is True
        assert err == ""

    def test_invalid_extension(self):
        is_valid, err = validate_upload("image.png", 1024)
        assert is_valid is False
        assert "Unsupported file format" in err

    def test_no_extension(self):
        is_valid, err = validate_upload("README", 1024)
        assert is_valid is False
        assert "Unsupported file format" in err

    def test_file_too_large(self):
        is_valid, err = validate_upload("big.txt", DEFAULT_MAX_FILE_SIZE_BYTES + 1)
        assert is_valid is False
        assert "exceeds" in err

    def test_file_exactly_at_limit(self):
        is_valid, err = validate_upload("exact.txt", DEFAULT_MAX_FILE_SIZE_BYTES)
        assert is_valid is True
        assert err == ""

    def test_zero_size_file(self):
        is_valid, err = validate_upload("empty.txt", 0)
        assert is_valid is True
        assert err == ""

    def test_custom_max_size_from_env(self):
        with patch.dict(os.environ, {"MAX_FILE_SIZE_BYTES": "500"}):
            is_valid, err = validate_upload("small.txt", 501)
            assert is_valid is False
            assert "exceeds" in err

    def test_case_insensitive_extension(self):
        is_valid, err = validate_upload("NOTES.TXT", 1024)
        assert is_valid is True
        assert err == ""


# ------------------------------------------------------------------ #
# WikiEngine helper tests
# ------------------------------------------------------------------ #


def _make_engine(user_id="test-user-123"):
    """Create a WikiEngine with mock AWS clients."""
    bedrock = MagicMock()
    s3 = MagicMock()
    table = MagicMock()
    engine = WikiEngine(user_id, bedrock, s3, table)
    engine.wiki_bucket = "test-wiki-bucket"
    engine.raw_bucket = "test-raw-bucket"
    return engine


class TestBuildFrontmatter:
    """Tests for WikiEngine._build_frontmatter."""

    def test_returns_all_required_keys(self):
        engine = _make_engine()
        fm = engine._build_frontmatter(
            title="Test Page",
            page_type="entity",
            sources=["raw/file1.txt"],
            related=["[[concept-a]]"],
            confidence="high",
        )
        expected_keys = {"title", "type", "sources", "related", "created", "updated", "confidence"}
        assert set(fm.keys()) == expected_keys

    def test_title_preserved(self):
        engine = _make_engine()
        fm = engine._build_frontmatter("My Title", "source", [], [], "low")
        assert fm["title"] == "My Title"

    def test_type_set_correctly(self):
        engine = _make_engine()
        for pt in PAGE_TYPES:
            fm = engine._build_frontmatter("T", pt, [], [], "medium")
            assert fm["type"] == pt

    def test_sources_and_related_are_lists(self):
        engine = _make_engine()
        fm = engine._build_frontmatter("T", "concept", ["s1"], ["r1", "r2"], "high")
        assert isinstance(fm["sources"], list)
        assert isinstance(fm["related"], list)
        assert fm["sources"] == ["s1"]
        assert fm["related"] == ["r1", "r2"]

    def test_timestamps_are_iso8601(self):
        engine = _make_engine()
        fm = engine._build_frontmatter("T", "source", [], [], "low")
        # Should parse without error
        datetime.fromisoformat(fm["created"])
        datetime.fromisoformat(fm["updated"])

    def test_invalid_page_type_raises(self):
        engine = _make_engine()
        with pytest.raises(ValueError, match="Invalid page type"):
            engine._build_frontmatter("T", "invalid", [], [], "low")

    def test_invalid_confidence_raises(self):
        engine = _make_engine()
        with pytest.raises(ValueError, match="Invalid confidence"):
            engine._build_frontmatter("T", "source", [], [], "extreme")

    def test_confidence_values(self):
        engine = _make_engine()
        for cl in CONFIDENCE_LEVELS:
            fm = engine._build_frontmatter("T", "source", [], [], cl)
            assert fm["confidence"] == cl


class TestToKebabCase:
    """Tests for WikiEngine._to_kebab_case."""

    KEBAB_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_simple_title(self):
        engine = _make_engine()
        assert engine._to_kebab_case("Hello World") == "hello-world"

    def test_already_kebab(self):
        engine = _make_engine()
        assert engine._to_kebab_case("already-kebab") == "already-kebab"

    def test_uppercase(self):
        engine = _make_engine()
        result = engine._to_kebab_case("UPPER CASE")
        assert result == "upper-case"
        assert self.KEBAB_PATTERN.match(result)

    def test_special_characters(self):
        engine = _make_engine()
        result = engine._to_kebab_case("Hello, World! (2024)")
        assert self.KEBAB_PATTERN.match(result)

    def test_consecutive_special_chars(self):
        engine = _make_engine()
        result = engine._to_kebab_case("a---b___c")
        assert self.KEBAB_PATTERN.match(result)
        assert "--" not in result

    def test_leading_trailing_special(self):
        engine = _make_engine()
        result = engine._to_kebab_case("---hello---")
        assert result == "hello"

    def test_numbers_preserved(self):
        engine = _make_engine()
        result = engine._to_kebab_case("Python 3.12 Release")
        assert self.KEBAB_PATTERN.match(result)
        assert "3" in result
        assert "12" in result

    def test_mixed_unicode(self):
        engine = _make_engine()
        result = engine._to_kebab_case("Café Résumé")
        # Non-ASCII replaced with hyphens, result should still match pattern
        assert self.KEBAB_PATTERN.match(result)

    def test_single_word(self):
        engine = _make_engine()
        assert engine._to_kebab_case("hello") == "hello"

    def test_single_char(self):
        engine = _make_engine()
        assert engine._to_kebab_case("a") == "a"


class TestWriteWikiPage:
    """Tests for WikiEngine._write_wiki_page using moto mocks."""

    @mock_aws
    def test_writes_to_s3_and_dynamodb(self):
        # Set up real mocked AWS resources
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-abc", MagicMock(), s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        frontmatter = {
            "title": "Test Entity",
            "type": "entity",
            "sources": ["raw/file.txt"],
            "related": ["[[concept-a]]"],
            "created": "2025-01-15T10:00:00+00:00",
            "updated": "2025-01-15T10:00:00+00:00",
            "confidence": "high",
        }

        engine._write_wiki_page("entity", "test-entity", frontmatter, "# Test Entity\n\nBody text.")

        # Verify S3 object
        obj = s3.get_object(Bucket="test-wiki-bucket", Key="user-abc/wiki/entities/test-entity.md")
        content = obj["Body"].read().decode("utf-8")
        assert content.startswith("---\n")
        assert "title: Test Entity" in content
        assert "# Test Entity" in content

        # Verify DynamoDB item
        item = table.get_item(
            Key={"PK": "USER#user-abc", "SK": "PAGE#entity#test-entity"}
        )["Item"]
        assert item["title"] == "Test Entity"
        assert item["pageType"] == "entity"
        assert item["slug"] == "test-entity"
        assert item["GSI1SK"] == "TITLE#test-entity"
        assert item["s3Key"] == "user-abc/wiki/entities/test-entity.md"

    def test_type_plural_mapping(self):
        """Verify all page types map to correct plural directories."""
        assert TYPE_TO_PLURAL["source"] == "sources"
        assert TYPE_TO_PLURAL["entity"] == "entities"
        assert TYPE_TO_PLURAL["concept"] == "concepts"
        assert TYPE_TO_PLURAL["synthesis"] == "synthesis"

    @mock_aws
    def test_s3_key_structure_for_each_type(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("uid-1", MagicMock(), s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        for page_type, plural in TYPE_TO_PLURAL.items():
            fm = {
                "title": f"Test {page_type}",
                "type": page_type,
                "sources": [],
                "related": [],
                "created": "2025-01-01T00:00:00+00:00",
                "updated": "2025-01-01T00:00:00+00:00",
                "confidence": "medium",
            }
            engine._write_wiki_page(page_type, f"test-{page_type}", fm, "Body")

            expected_key = f"uid-1/wiki/{plural}/test-{page_type}.md"
            obj = s3.get_object(Bucket="test-wiki-bucket", Key=expected_key)
            assert obj is not None


class TestInvokeBedrock:
    """Tests for WikiEngine._invoke_bedrock."""

    def test_successful_invocation(self):
        engine = _make_engine()

        mock_response_body = MagicMock()
        mock_response_body.read.return_value = json.dumps({
            "results": [{"outputText": "Generated text response"}]
        }).encode("utf-8")

        engine.bedrock.invoke_model.return_value = {
            "body": mock_response_body,
        }

        result = engine._invoke_bedrock("What is AI?", "You are a helpful assistant.")
        assert result == "Generated text response"

        engine.bedrock.invoke_model.assert_called_once()
        call_kwargs = engine.bedrock.invoke_model.call_args[1]
        assert call_kwargs["modelId"] == engine.model_id
        body = json.loads(call_kwargs["body"])
        assert body["inputText"] == "What is AI?"

    def test_retry_on_throttling(self):
        from botocore.exceptions import ClientError

        engine = _make_engine()

        throttle_error = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
            "InvokeModel",
        )

        mock_response_body = MagicMock()
        mock_response_body.read.return_value = json.dumps({
            "results": [{"outputText": "Success after retry"}]
        }).encode("utf-8")

        engine.bedrock.invoke_model.side_effect = [
            throttle_error,
            {"body": mock_response_body},
        ]

        with patch("functions.shared.wiki_engine.time.sleep"):
            result = engine._invoke_bedrock("prompt", "system")

        assert result == "Success after retry"
        assert engine.bedrock.invoke_model.call_count == 2

    def test_non_throttling_error_raises_immediately(self):
        from botocore.exceptions import ClientError

        engine = _make_engine()

        error = ClientError(
            {"Error": {"Code": "ValidationException", "Message": "Bad request"}},
            "InvokeModel",
        )
        engine.bedrock.invoke_model.side_effect = error

        with pytest.raises(ClientError):
            engine._invoke_bedrock("prompt", "system")

        assert engine.bedrock.invoke_model.call_count == 1

    def test_exhausted_retries_raises(self):
        from botocore.exceptions import ClientError

        engine = _make_engine()

        throttle_error = ClientError(
            {"Error": {"Code": "ThrottlingException", "Message": "Rate exceeded"}},
            "InvokeModel",
        )
        engine.bedrock.invoke_model.side_effect = [
            throttle_error,
            throttle_error,
            throttle_error,
        ]

        with patch("functions.shared.wiki_engine.time.sleep"):
            with pytest.raises(ClientError):
                engine._invoke_bedrock("prompt", "system")

        assert engine.bedrock.invoke_model.call_count == 3


# ------------------------------------------------------------------ #
# Page generation method tests
# ------------------------------------------------------------------ #


def _mock_bedrock_response(text):
    """Create a mock Bedrock response body returning the given text."""
    mock_body = MagicMock()
    mock_body.read.return_value = json.dumps({
        "results": [{"outputText": text}]
    }).encode("utf-8")
    return {"body": mock_body}


class TestGenerateSourcePage:
    """Tests for WikiEngine.generate_source_page."""

    @mock_aws
    def test_generates_source_page_with_entities_and_concepts(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        bedrock = MagicMock()
        llm_response = json.dumps({
            "summary": "This document discusses neural networks.",
            "title": "Neural Networks Overview",
            "entities": [
                {"name": "Andrej Karpathy", "context": "AI researcher mentioned in the doc."}
            ],
            "concepts": [
                {"name": "Deep Learning", "context": "Core concept discussed."}
            ],
            "confidence": "high",
        })
        bedrock.invoke_model.return_value = _mock_bedrock_response(llm_response)

        engine = WikiEngine("user-1", bedrock, s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        result = engine.generate_source_page(
            "Some raw document content about neural networks.",
            "user-1/raw/uuid_doc.txt",
        )

        assert result["source_slug"] == "neural-networks-overview"
        assert len(result["entities"]) == 1
        assert result["entities"][0]["name"] == "Andrej Karpathy"
        assert len(result["concepts"]) == 1
        assert result["concepts"][0]["name"] == "Deep Learning"

        # Verify page was written to S3
        obj = s3.get_object(
            Bucket="test-wiki-bucket",
            Key="user-1/wiki/sources/neural-networks-overview.md",
        )
        content = obj["Body"].read().decode("utf-8")
        assert "Neural Networks Overview" in content
        assert "[[andrej-karpathy]]" in content
        assert "[[deep-learning]]" in content

        # Verify DynamoDB metadata
        item = table.get_item(
            Key={"PK": "USER#user-1", "SK": "PAGE#source#neural-networks-overview"}
        )["Item"]
        assert item["pageType"] == "source"
        assert item["confidence"] == "high"

    @mock_aws
    def test_handles_malformed_llm_response(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        bedrock = MagicMock()
        # Return non-JSON text
        bedrock.invoke_model.return_value = _mock_bedrock_response(
            "This is just plain text, not JSON."
        )

        engine = WikiEngine("user-2", bedrock, s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        result = engine.generate_source_page("Some content.", "user-2/raw/file.txt")

        # Should fall back to defaults
        assert result["source_slug"] == "untitled-source"
        assert result["entities"] == []
        assert result["concepts"] == []

    @mock_aws
    def test_handles_empty_entities_and_concepts(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        bedrock = MagicMock()
        llm_response = json.dumps({
            "summary": "A simple note.",
            "title": "Simple Note",
            "entities": [],
            "concepts": [],
            "confidence": "low",
        })
        bedrock.invoke_model.return_value = _mock_bedrock_response(llm_response)

        engine = WikiEngine("user-3", bedrock, s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        result = engine.generate_source_page("Short note.", "user-3/raw/note.txt")

        assert result["source_slug"] == "simple-note"
        assert result["entities"] == []
        assert result["concepts"] == []


class TestCreateOrUpdateEntityPage:
    """Tests for WikiEngine.create_or_update_entity_page."""

    @mock_aws
    def test_creates_new_entity_page(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        bedrock = MagicMock()
        bedrock.invoke_model.return_value = _mock_bedrock_response(
            "# Andrej Karpathy\n\nAI researcher and educator."
        )

        engine = WikiEngine("user-1", bedrock, s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        slug = engine.create_or_update_entity_page(
            "Andrej Karpathy",
            "AI researcher mentioned in the lecture notes.",
            "lecture-notes",
        )

        assert slug == "andrej-karpathy"

        # Verify page in S3
        obj = s3.get_object(
            Bucket="test-wiki-bucket",
            Key="user-1/wiki/entities/andrej-karpathy.md",
        )
        content = obj["Body"].read().decode("utf-8")
        assert "Andrej Karpathy" in content

        # Verify DynamoDB metadata
        item = table.get_item(
            Key={"PK": "USER#user-1", "SK": "PAGE#entity#andrej-karpathy"}
        )["Item"]
        assert item["pageType"] == "entity"
        assert "[[lecture-notes]]" in item["related"]

    @mock_aws
    def test_updates_existing_entity_page(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # Seed existing entity page
        existing_content = "---\ntitle: OpenAI\ntype: entity\n---\n\n# OpenAI\n\nAI research lab."
        s3.put_object(
            Bucket="test-wiki-bucket",
            Key="user-1/wiki/entities/openai.md",
            Body=existing_content.encode("utf-8"),
        )
        table.put_item(Item={
            "PK": "USER#user-1",
            "SK": "PAGE#entity#openai",
            "title": "OpenAI",
            "pageType": "entity",
            "slug": "openai",
            "s3Key": "user-1/wiki/entities/openai.md",
            "sources": ["user-1/raw/old-source"],
            "related": ["[[old-ref]]"],
            "confidence": "high",
            "createdAt": "2025-01-01T00:00:00+00:00",
            "updatedAt": "2025-01-01T00:00:00+00:00",
        })

        bedrock = MagicMock()
        bedrock.invoke_model.return_value = _mock_bedrock_response(
            "# OpenAI\n\nAI research lab. Now also known for ChatGPT."
        )

        engine = WikiEngine("user-1", bedrock, s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        slug = engine.create_or_update_entity_page(
            "OpenAI",
            "OpenAI released ChatGPT in 2022.",
            "chatgpt-article",
        )

        assert slug == "openai"

        # Verify Bedrock was called (for merging)
        bedrock.invoke_model.assert_called_once()

        # Verify updated metadata
        item = table.get_item(
            Key={"PK": "USER#user-1", "SK": "PAGE#entity#openai"}
        )["Item"]
        assert "[[chatgpt-article]]" in item["related"]
        # Original creation timestamp should be preserved
        assert item["createdAt"] == "2025-01-01T00:00:00+00:00"


class TestCreateOrUpdateConceptPage:
    """Tests for WikiEngine.create_or_update_concept_page."""

    @mock_aws
    def test_creates_new_concept_page(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        bedrock = MagicMock()
        bedrock.invoke_model.return_value = _mock_bedrock_response(
            "# Neural Networks\n\nA computational model inspired by biological neurons."
        )

        engine = WikiEngine("user-1", bedrock, s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        slug = engine.create_or_update_concept_page(
            "Neural Networks",
            "Neural networks are discussed extensively in the paper.",
            "research-paper",
        )

        assert slug == "neural-networks"

        # Verify page in S3
        obj = s3.get_object(
            Bucket="test-wiki-bucket",
            Key="user-1/wiki/concepts/neural-networks.md",
        )
        content = obj["Body"].read().decode("utf-8")
        assert "Neural Networks" in content

        # Verify DynamoDB metadata
        item = table.get_item(
            Key={"PK": "USER#user-1", "SK": "PAGE#concept#neural-networks"}
        )["Item"]
        assert item["pageType"] == "concept"
        assert "[[research-paper]]" in item["related"]

    @mock_aws
    def test_updates_existing_concept_page(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # Seed existing concept page
        existing_content = "---\ntitle: Deep Learning\ntype: concept\n---\n\n# Deep Learning\n\nSubset of ML."
        s3.put_object(
            Bucket="test-wiki-bucket",
            Key="user-1/wiki/concepts/deep-learning.md",
            Body=existing_content.encode("utf-8"),
        )
        table.put_item(Item={
            "PK": "USER#user-1",
            "SK": "PAGE#concept#deep-learning",
            "title": "Deep Learning",
            "pageType": "concept",
            "slug": "deep-learning",
            "s3Key": "user-1/wiki/concepts/deep-learning.md",
            "sources": [],
            "related": ["[[neural-networks]]"],
            "confidence": "medium",
            "createdAt": "2025-01-10T00:00:00+00:00",
            "updatedAt": "2025-01-10T00:00:00+00:00",
        })

        bedrock = MagicMock()
        bedrock.invoke_model.return_value = _mock_bedrock_response(
            "# Deep Learning\n\nSubset of ML. Also used in NLP and computer vision."
        )

        engine = WikiEngine("user-1", bedrock, s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        slug = engine.create_or_update_concept_page(
            "Deep Learning",
            "Deep learning is applied to NLP tasks.",
            "nlp-paper",
        )

        assert slug == "deep-learning"
        bedrock.invoke_model.assert_called_once()

        item = table.get_item(
            Key={"PK": "USER#user-1", "SK": "PAGE#concept#deep-learning"}
        )["Item"]
        assert "[[nlp-paper]]" in item["related"]
        assert item["createdAt"] == "2025-01-10T00:00:00+00:00"


class TestCreateSynthesisPage:
    """Tests for WikiEngine.create_synthesis_page."""

    @mock_aws
    def test_creates_synthesis_page(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-1", MagicMock(), s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        slug = engine.create_synthesis_page(
            "Transformer Architecture Comparison",
            "Transformers use self-attention mechanisms...",
            ["neural-networks", "deep-learning"],
        )

        assert slug == "transformer-architecture-comparison"

        # Verify page in S3
        obj = s3.get_object(
            Bucket="test-wiki-bucket",
            Key="user-1/wiki/synthesis/transformer-architecture-comparison.md",
        )
        content = obj["Body"].read().decode("utf-8")
        assert "Transformer Architecture Comparison" in content
        assert "[[neural-networks]]" in content
        assert "[[deep-learning]]" in content

        # Verify DynamoDB metadata
        item = table.get_item(
            Key={"PK": "USER#user-1", "SK": "PAGE#synthesis#transformer-architecture-comparison"}
        )["Item"]
        assert item["pageType"] == "synthesis"
        assert "[[neural-networks]]" in item["related"]
        assert "[[deep-learning]]" in item["related"]

    @mock_aws
    def test_creates_synthesis_page_with_no_citations(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-1", MagicMock(), s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        slug = engine.create_synthesis_page(
            "Quick Answer",
            "The answer is 42.",
            [],
        )

        assert slug == "quick-answer"

        obj = s3.get_object(
            Bucket="test-wiki-bucket",
            Key="user-1/wiki/synthesis/quick-answer.md",
        )
        content = obj["Body"].read().decode("utf-8")
        assert "Quick Answer" in content
        assert "The answer is 42." in content


# ------------------------------------------------------------------ #
# update_index tests
# ------------------------------------------------------------------ #


class TestUpdateIndex:
    """Tests for WikiEngine.update_index."""

    @mock_aws
    def test_verifies_existing_pages(self):
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="test-wiki-bucket")

        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # Seed a page in DynamoDB
        table.put_item(Item={
            "PK": "USER#user-1",
            "SK": "PAGE#entity#andrej-karpathy",
            "title": "Andrej Karpathy",
            "pageType": "entity",
            "slug": "andrej-karpathy",
            "s3Key": "user-1/wiki/entities/andrej-karpathy.md",
            "sources": [],
            "related": [],
            "confidence": "high",
            "createdAt": "2025-01-15T10:00:00+00:00",
            "updatedAt": "2025-01-15T10:00:00+00:00",
        })

        engine = WikiEngine("user-1", MagicMock(), s3, table)
        engine.wiki_bucket = "test-wiki-bucket"

        # Should not raise — page exists
        engine.update_index(["andrej-karpathy"])

    @mock_aws
    def test_handles_missing_pages_gracefully(self):
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-1", MagicMock(), MagicMock(), table)

        # Should not raise even when page doesn't exist
        engine.update_index(["nonexistent-page"])

    @mock_aws
    def test_empty_pages_changed(self):
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-1", MagicMock(), MagicMock(), table)

        # Should not raise with empty list
        engine.update_index([])

    @mock_aws
    def test_verifies_multiple_pages(self):
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # Seed two pages
        table.put_item(Item={
            "PK": "USER#user-1",
            "SK": "PAGE#entity#page-a",
            "title": "Page A",
            "pageType": "entity",
            "slug": "page-a",
            "s3Key": "user-1/wiki/entities/page-a.md",
            "sources": [],
            "related": [],
            "confidence": "medium",
            "createdAt": "2025-01-01T00:00:00+00:00",
            "updatedAt": "2025-01-01T00:00:00+00:00",
        })
        table.put_item(Item={
            "PK": "USER#user-1",
            "SK": "PAGE#concept#page-b",
            "title": "Page B",
            "pageType": "concept",
            "slug": "page-b",
            "s3Key": "user-1/wiki/concepts/page-b.md",
            "sources": [],
            "related": [],
            "confidence": "low",
            "createdAt": "2025-01-01T00:00:00+00:00",
            "updatedAt": "2025-01-01T00:00:00+00:00",
        })

        engine = WikiEngine("user-1", MagicMock(), MagicMock(), table)

        # Should verify both pages without error
        engine.update_index(["page-a", "page-b"])


# ------------------------------------------------------------------ #
# append_log tests
# ------------------------------------------------------------------ #


class TestAppendLog:
    """Tests for WikiEngine.append_log."""

    @mock_aws
    def test_writes_log_entry_to_dynamodb(self):
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-1", MagicMock(), MagicMock(), table)

        summary = {
            "sourceFile": "notes.md",
            "pagesCreated": ["sources/notes"],
            "pagesUpdated": [],
        }
        engine.append_log("ingest", summary)

        # Query for log entries
        from boto3.dynamodb.conditions import Key

        response = table.query(
            KeyConditionExpression=Key("PK").eq("USER#user-1") & Key("SK").begins_with("LOG#"),
        )
        items = response["Items"]
        assert len(items) == 1

        item = items[0]
        assert item["operationType"] == "ingest"
        assert item["userId"] == "user-1"
        assert item["summary"] == summary
        # Verify timestamp is valid ISO 8601
        datetime.fromisoformat(item["timestamp"])
        # Verify SK format: LOG#{timestamp}#{uuid}
        assert item["SK"].startswith("LOG#")
        parts = item["SK"].split("#")
        assert len(parts) == 3  # LOG, timestamp, uuid

    @mock_aws
    def test_all_valid_operation_types(self):
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-1", MagicMock(), MagicMock(), table)

        for op in ("ingest", "query", "lint", "page_create", "page_update"):
            engine.append_log(op, {"detail": f"test {op}"})

        from boto3.dynamodb.conditions import Key

        response = table.query(
            KeyConditionExpression=Key("PK").eq("USER#user-1") & Key("SK").begins_with("LOG#"),
        )
        assert len(response["Items"]) == 5

    def test_invalid_operation_raises(self):
        engine = _make_engine()
        with pytest.raises(ValueError, match="Invalid operation"):
            engine.append_log("invalid_op", {"detail": "test"})

    @mock_aws
    def test_log_entries_are_chronologically_ordered(self):
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine = WikiEngine("user-1", MagicMock(), MagicMock(), table)

        engine.append_log("ingest", {"step": 1})
        engine.append_log("query", {"step": 2})

        from boto3.dynamodb.conditions import Key

        response = table.query(
            KeyConditionExpression=Key("PK").eq("USER#user-1") & Key("SK").begins_with("LOG#"),
        )
        items = response["Items"]
        assert len(items) == 2
        # Items should be in chronological order (SK sort)
        assert items[0]["SK"] <= items[1]["SK"]

    @mock_aws
    def test_log_entry_user_isolation(self):
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")
        table = dynamodb.create_table(
            TableName="test-metadata",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        engine_a = WikiEngine("user-a", MagicMock(), MagicMock(), table)
        engine_b = WikiEngine("user-b", MagicMock(), MagicMock(), table)

        engine_a.append_log("ingest", {"user": "a"})
        engine_b.append_log("query", {"user": "b"})

        from boto3.dynamodb.conditions import Key

        # User A should only see their log
        resp_a = table.query(
            KeyConditionExpression=Key("PK").eq("USER#user-a") & Key("SK").begins_with("LOG#"),
        )
        assert len(resp_a["Items"]) == 1
        assert resp_a["Items"][0]["userId"] == "user-a"

        # User B should only see their log
        resp_b = table.query(
            KeyConditionExpression=Key("PK").eq("USER#user-b") & Key("SK").begins_with("LOG#"),
        )
        assert len(resp_b["Items"]) == 1
        assert resp_b["Items"][0]["userId"] == "user-b"
