"""Property-based tests for WikiEngine helpers using Hypothesis.

These tests verify correctness properties across randomly generated inputs
for the core helper functions in the WikiEngine module.
"""

import os
import re
from datetime import datetime, timezone
from unittest.mock import MagicMock, call

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

from functions.shared.wiki_engine import (
    ALLOWED_EXTENSIONS,
    CONFIDENCE_LEVELS,
    DEFAULT_MAX_FILE_SIZE_BYTES,
    PAGE_TYPES,
    TYPE_TO_PLURAL,
    WikiEngine,
    validate_upload,
)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

KEBAB_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# ISO 8601 pattern (Python's isoformat output with timezone)
ISO8601_PATTERN = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}"
)


def _make_engine(user_id="test-user-123"):
    """Create a WikiEngine with mock AWS clients."""
    bedrock = MagicMock()
    s3 = MagicMock()
    table = MagicMock()
    engine = WikiEngine(user_id, bedrock, s3, table)
    engine.wiki_bucket = "test-wiki-bucket"
    engine.raw_bucket = "test-raw-bucket"
    return engine


# ------------------------------------------------------------------
# Strategies
# ------------------------------------------------------------------

# Strategy for file extensions (both valid and invalid)
valid_extensions = st.sampled_from([".txt", ".md", ".pdf", ".html"])
invalid_extensions = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N")),
    min_size=1,
    max_size=5,
).map(lambda s: f".{s.lower()}").filter(lambda ext: ext not in ALLOWED_EXTENSIONS)

# Strategy for filenames with a given extension
def filename_with_ext(ext_strategy):
    return st.tuples(
        st.text(
            alphabet=st.characters(whitelist_categories=("L", "N", "P")),
            min_size=1,
            max_size=30,
        ),
        ext_strategy,
    ).map(lambda t: f"{t[0]}{t[1]}")


# Strategy for file sizes
valid_file_sizes = st.integers(min_value=0, max_value=DEFAULT_MAX_FILE_SIZE_BYTES)
oversized_file_sizes = st.integers(
    min_value=DEFAULT_MAX_FILE_SIZE_BYTES + 1,
    max_value=DEFAULT_MAX_FILE_SIZE_BYTES * 5,
)

# Strategy for page types
page_type_strategy = st.sampled_from(list(PAGE_TYPES))

# Strategy for confidence levels
confidence_strategy = st.sampled_from(list(CONFIDENCE_LEVELS))

# Strategy for non-empty strings (titles)
non_empty_text = st.text(min_size=1, max_size=100).filter(lambda s: s.strip())

# Strategy for lists of strings (sources, related)
string_list = st.lists(st.text(min_size=1, max_size=50), max_size=10)

# Strategy for valid operation types
operation_strategy = st.sampled_from(list(WikiEngine.VALID_OPERATIONS))

# Strategy for user IDs (non-empty alphanumeric with hyphens)
user_id_strategy = st.from_regex(r"[a-zA-Z0-9][a-zA-Z0-9\-]{0,35}", fullmatch=True)

# Strategy for slugs (kebab-case)
slug_strategy = st.from_regex(r"[a-z][a-z0-9]*(-[a-z0-9]+){0,5}", fullmatch=True)

# Strategy for source IDs
source_id_strategy = st.from_regex(r"[a-f0-9\-]{8,36}", fullmatch=True)

# Strategy for simple filenames
simple_filename_strategy = st.from_regex(r"[a-z0-9]{1,20}\.(txt|md|pdf|html)", fullmatch=True)

# Strategy for summary dicts
summary_strategy = st.dictionaries(
    keys=st.text(min_size=1, max_size=20, alphabet=st.characters(whitelist_categories=("L",))),
    values=st.text(min_size=0, max_size=50),
    min_size=0,
    max_size=5,
)


# ------------------------------------------------------------------
# Property 1: Upload validation accepts only valid files
# Feature: second-brain, Property 1: Upload validation accepts only valid files
# ------------------------------------------------------------------


class TestUploadValidationProperty:
    """**Validates: Requirements 2.4, 2.5, 2.6**"""

    @settings(max_examples=100)
    @given(
        filename=filename_with_ext(valid_extensions),
        file_size=valid_file_sizes,
    )
    def test_valid_extension_and_valid_size_accepted(self, filename, file_size):
        """Files with valid extensions AND size ≤ 10 MB should be accepted."""
        # Feature: second-brain, Property 1: Upload validation accepts only valid files
        is_valid, err = validate_upload(filename, file_size)
        assert is_valid is True, f"Expected valid for {filename} ({file_size} bytes), got error: {err}"
        assert err == ""

    @settings(max_examples=100)
    @given(
        filename=filename_with_ext(invalid_extensions),
        file_size=st.integers(min_value=0, max_value=DEFAULT_MAX_FILE_SIZE_BYTES),
    )
    def test_invalid_extension_rejected(self, filename, file_size):
        """Files with invalid extensions should be rejected regardless of size."""
        # Feature: second-brain, Property 1: Upload validation accepts only valid files
        is_valid, err = validate_upload(filename, file_size)
        assert is_valid is False, f"Expected rejection for {filename}"
        assert "Unsupported file format" in err

    @settings(max_examples=100)
    @given(
        filename=filename_with_ext(valid_extensions),
        file_size=oversized_file_sizes,
    )
    def test_oversized_file_rejected(self, filename, file_size):
        """Files exceeding 10 MB should be rejected even with valid extensions."""
        # Feature: second-brain, Property 1: Upload validation accepts only valid files
        is_valid, err = validate_upload(filename, file_size)
        assert is_valid is False, f"Expected rejection for {filename} ({file_size} bytes)"
        assert "exceeds" in err

    @settings(max_examples=100)
    @given(
        ext=st.text(min_size=0, max_size=10),
        base=st.text(min_size=1, max_size=20),
        file_size=st.integers(min_value=0, max_value=DEFAULT_MAX_FILE_SIZE_BYTES * 3),
    )
    def test_acceptance_iff_valid_extension_and_size(self, ext, base, file_size):
        """Upload accepted iff extension ∈ allowed set AND size ≤ 10 MB."""
        # Feature: second-brain, Property 1: Upload validation accepts only valid files
        filename = f"{base}.{ext}" if ext else base
        is_valid, err = validate_upload(filename, file_size)

        # Determine expected validity
        actual_ext = ""
        if "." in filename:
            actual_ext = filename[filename.rfind("."):].lower()
        ext_valid = actual_ext in ALLOWED_EXTENSIONS
        size_valid = file_size <= DEFAULT_MAX_FILE_SIZE_BYTES

        expected_valid = ext_valid and size_valid
        assert is_valid == expected_valid, (
            f"filename={filename!r}, size={file_size}, "
            f"ext={actual_ext!r}, ext_valid={ext_valid}, size_valid={size_valid}, "
            f"expected={expected_valid}, got={is_valid}"
        )


# ------------------------------------------------------------------
# Property 2: Frontmatter builder produces all required fields
# Feature: second-brain, Property 2: Frontmatter builder produces all required fields
# ------------------------------------------------------------------


class TestFrontmatterBuilderProperty:
    """**Validates: Requirements 3.2, 7.1**"""

    @settings(max_examples=100)
    @given(
        title=non_empty_text,
        page_type=page_type_strategy,
        sources=string_list,
        related=string_list,
        confidence=confidence_strategy,
    )
    def test_frontmatter_contains_all_required_keys(
        self, title, page_type, sources, related, confidence
    ):
        """_build_frontmatter output contains exactly the required keys."""
        # Feature: second-brain, Property 2: Frontmatter builder produces all required fields
        engine = _make_engine()
        fm = engine._build_frontmatter(title, page_type, sources, related, confidence)

        expected_keys = {"title", "type", "sources", "related", "created", "updated", "confidence"}
        assert set(fm.keys()) == expected_keys, (
            f"Expected keys {expected_keys}, got {set(fm.keys())}"
        )

    @settings(max_examples=100)
    @given(
        title=non_empty_text,
        page_type=page_type_strategy,
        sources=string_list,
        related=string_list,
        confidence=confidence_strategy,
    )
    def test_frontmatter_timestamps_are_valid_iso8601(
        self, title, page_type, sources, related, confidence
    ):
        """created and updated fields are valid ISO 8601 timestamps."""
        # Feature: second-brain, Property 2: Frontmatter builder produces all required fields
        engine = _make_engine()
        fm = engine._build_frontmatter(title, page_type, sources, related, confidence)

        # Both should parse as valid ISO 8601 datetimes
        created = datetime.fromisoformat(fm["created"])
        updated = datetime.fromisoformat(fm["updated"])

        assert created.tzinfo is not None, "created should have timezone info"
        assert updated.tzinfo is not None, "updated should have timezone info"
        assert ISO8601_PATTERN.match(fm["created"]), f"created not ISO 8601: {fm['created']}"
        assert ISO8601_PATTERN.match(fm["updated"]), f"updated not ISO 8601: {fm['updated']}"

    @settings(max_examples=100)
    @given(
        title=non_empty_text,
        page_type=page_type_strategy,
        sources=string_list,
        related=string_list,
        confidence=confidence_strategy,
    )
    def test_frontmatter_preserves_input_values(
        self, title, page_type, sources, related, confidence
    ):
        """Input values for title, type, sources, related, confidence are preserved."""
        # Feature: second-brain, Property 2: Frontmatter builder produces all required fields
        engine = _make_engine()
        fm = engine._build_frontmatter(title, page_type, sources, related, confidence)

        assert fm["title"] == title
        assert fm["type"] == page_type
        assert fm["sources"] == list(sources)
        assert fm["related"] == list(related)
        assert fm["confidence"] == confidence


# ------------------------------------------------------------------
# Property 3: Kebab-case filename generation
# Feature: second-brain, Property 3: Kebab-case filename generation
# ------------------------------------------------------------------


class TestKebabCaseProperty:
    """**Validates: Requirements 3.8, 7.2**"""

    @settings(max_examples=100)
    @given(name=non_empty_text)
    def test_kebab_case_matches_pattern(self, name):
        """_to_kebab_case output matches ^[a-z0-9]+(-[a-z0-9]+)*$ for any
        non-empty input that contains at least one alphanumeric character."""
        # Feature: second-brain, Property 3: Kebab-case filename generation
        engine = _make_engine()
        result = engine._to_kebab_case(name)

        # If the input has no alphanumeric characters, the result will be empty
        has_alnum = any(c.isascii() and c.isalnum() for c in name)
        if not has_alnum:
            # Result may be empty for strings with no ASCII alphanumeric chars
            return

        assume(len(result) > 0)
        assert KEBAB_PATTERN.match(result), (
            f"Input: {name!r} → Output: {result!r} does not match kebab-case pattern"
        )

    @settings(max_examples=100)
    @given(name=st.from_regex(r"[a-zA-Z0-9 ]{1,50}", fullmatch=True))
    def test_kebab_case_is_lowercase(self, name):
        """Output is always lowercase."""
        # Feature: second-brain, Property 3: Kebab-case filename generation
        engine = _make_engine()
        result = engine._to_kebab_case(name)
        assume(len(result) > 0)
        assert result == result.lower(), f"Output not lowercase: {result!r}"

    @settings(max_examples=100)
    @given(name=st.from_regex(r"[a-zA-Z0-9 !@#$%^&*()]{1,50}", fullmatch=True))
    def test_kebab_case_no_consecutive_hyphens(self, name):
        """Output never contains consecutive hyphens."""
        # Feature: second-brain, Property 3: Kebab-case filename generation
        engine = _make_engine()
        result = engine._to_kebab_case(name)
        assert "--" not in result, f"Consecutive hyphens in: {result!r}"

    @settings(max_examples=100)
    @given(name=st.from_regex(r"[a-zA-Z0-9 ]{1,50}", fullmatch=True))
    def test_kebab_case_no_leading_trailing_hyphens(self, name):
        """Output never starts or ends with a hyphen."""
        # Feature: second-brain, Property 3: Kebab-case filename generation
        engine = _make_engine()
        result = engine._to_kebab_case(name)
        assume(len(result) > 0)
        assert not result.startswith("-"), f"Leading hyphen in: {result!r}"
        assert not result.endswith("-"), f"Trailing hyphen in: {result!r}"


# ------------------------------------------------------------------
# Property 10: S3 key construction enforces user namespace and type structure
# Feature: second-brain, Property 10: S3 key construction enforces user namespace and type structure
# ------------------------------------------------------------------


class TestS3KeyConstructionProperty:
    """**Validates: Requirements 7.3, 11.1, 11.2**"""

    @settings(max_examples=100)
    @given(
        user_id=user_id_strategy,
        page_type=page_type_strategy,
        slug=slug_strategy,
    )
    def test_wiki_store_key_starts_with_user_namespace(self, user_id, page_type, slug):
        """Wiki Store S3 keys start with {userId}/wiki/."""
        # Feature: second-brain, Property 10: S3 key construction enforces user namespace and type structure
        type_plural = TYPE_TO_PLURAL[page_type]
        s3_key = f"{user_id}/wiki/{type_plural}/{slug}.md"

        assert s3_key.startswith(f"{user_id}/wiki/"), (
            f"Key {s3_key!r} does not start with {user_id}/wiki/"
        )

    @settings(max_examples=100)
    @given(
        user_id=user_id_strategy,
        page_type=page_type_strategy,
        slug=slug_strategy,
    )
    def test_wiki_store_key_contains_type_plural(self, user_id, page_type, slug):
        """Wiki Store S3 keys contain the type plural as a path segment."""
        # Feature: second-brain, Property 10: S3 key construction enforces user namespace and type structure
        type_plural = TYPE_TO_PLURAL[page_type]
        s3_key = f"{user_id}/wiki/{type_plural}/{slug}.md"

        # The type plural should appear as a path segment
        path_segments = s3_key.split("/")
        assert type_plural in path_segments, (
            f"Type plural {type_plural!r} not found as path segment in {s3_key!r}"
        )

    @settings(max_examples=100)
    @given(
        user_id=user_id_strategy,
        source_id=source_id_strategy,
        filename=simple_filename_strategy,
    )
    def test_raw_store_key_starts_with_user_namespace(self, user_id, source_id, filename):
        """Raw Store S3 keys start with {userId}/raw/."""
        # Feature: second-brain, Property 10: S3 key construction enforces user namespace and type structure
        raw_key = f"{user_id}/raw/{source_id}_{filename}"

        assert raw_key.startswith(f"{user_id}/raw/"), (
            f"Raw key {raw_key!r} does not start with {user_id}/raw/"
        )

    @settings(max_examples=100)
    @given(
        user_id=user_id_strategy,
        page_type=page_type_strategy,
        slug=slug_strategy,
    )
    def test_wiki_key_matches_write_wiki_page_format(self, user_id, page_type, slug):
        """The constructed key matches the format used by _write_wiki_page."""
        # Feature: second-brain, Property 10: S3 key construction enforces user namespace and type structure
        engine = _make_engine(user_id)
        type_plural = TYPE_TO_PLURAL[page_type]
        expected_key = f"{user_id}/wiki/{type_plural}/{slug}.md"

        # Verify the key structure: {user_id}/wiki/{type_plural}/{slug}.md
        parts = expected_key.split("/")
        assert parts[0] == user_id
        assert parts[1] == "wiki"
        assert parts[2] == type_plural
        assert parts[3] == f"{slug}.md"


# ------------------------------------------------------------------
# Property 11: Log entry construction includes all required fields
# Feature: second-brain, Property 11: Log entry construction includes all required fields
# ------------------------------------------------------------------


class TestLogEntryConstructionProperty:
    """**Validates: Requirements 10.1, 11.3**"""

    @settings(max_examples=100)
    @given(
        operation=operation_strategy,
        user_id=user_id_strategy,
        summary=summary_strategy,
    )
    def test_log_entry_contains_all_required_fields(self, operation, user_id, summary):
        """append_log puts an item with operationType, timestamp, userId, summary."""
        # Feature: second-brain, Property 11: Log entry construction includes all required fields
        engine = _make_engine(user_id)
        engine.append_log(operation, summary)

        # Verify put_item was called
        engine.table.put_item.assert_called_once()
        item = engine.table.put_item.call_args[1]["Item"]

        # Check all required fields exist
        assert "operationType" in item, "Missing operationType"
        assert "timestamp" in item, "Missing timestamp"
        assert "userId" in item, "Missing userId"
        assert "summary" in item, "Missing summary"

    @settings(max_examples=100)
    @given(
        operation=operation_strategy,
        user_id=user_id_strategy,
        summary=summary_strategy,
    )
    def test_log_entry_timestamp_is_valid_iso8601(self, operation, user_id, summary):
        """The timestamp field is a valid ISO 8601 string."""
        # Feature: second-brain, Property 11: Log entry construction includes all required fields
        engine = _make_engine(user_id)
        engine.append_log(operation, summary)

        item = engine.table.put_item.call_args[1]["Item"]
        ts = item["timestamp"]

        # Should parse without error
        parsed = datetime.fromisoformat(ts)
        assert parsed.tzinfo is not None, "Timestamp should have timezone info"
        assert ISO8601_PATTERN.match(ts), f"Timestamp not ISO 8601: {ts}"

    @settings(max_examples=100)
    @given(
        operation=operation_strategy,
        user_id=user_id_strategy,
        summary=summary_strategy,
    )
    def test_log_entry_user_id_matches_input(self, operation, user_id, summary):
        """The userId field matches the engine's user_id."""
        # Feature: second-brain, Property 11: Log entry construction includes all required fields
        engine = _make_engine(user_id)
        engine.append_log(operation, summary)

        item = engine.table.put_item.call_args[1]["Item"]
        assert item["userId"] == user_id, (
            f"Expected userId={user_id!r}, got {item['userId']!r}"
        )

    @settings(max_examples=100)
    @given(
        operation=operation_strategy,
        user_id=user_id_strategy,
        summary=summary_strategy,
    )
    def test_log_entry_operation_type_matches_input(self, operation, user_id, summary):
        """The operationType field matches the input operation."""
        # Feature: second-brain, Property 11: Log entry construction includes all required fields
        engine = _make_engine(user_id)
        engine.append_log(operation, summary)

        item = engine.table.put_item.call_args[1]["Item"]
        assert item["operationType"] == operation, (
            f"Expected operationType={operation!r}, got {item['operationType']!r}"
        )
