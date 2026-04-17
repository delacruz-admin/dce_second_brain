"""Property-based tests for Lint Service detection algorithms using Hypothesis.

These tests verify correctness properties for the core lint detection logic:
orphan page detection, broken wikilink detection, and stale page detection.

The detection algorithms are extracted as pure functions that replicate the
logic from lint_handler, making them independently testable.
"""

import re
from datetime import datetime, timezone, timedelta

from hypothesis import given, settings, assume
from hypothesis import strategies as st


# ------------------------------------------------------------------
# Pure detection functions (extracted from lint_handler logic)
# ------------------------------------------------------------------


def detect_orphans(pages: dict[str, set[str]]) -> list[str]:
    """Detect orphan pages — pages with no incoming links from other pages.

    Args:
        pages: Mapping of slug -> set of slugs that page links to (outgoing).

    Returns:
        List of slugs that are orphans (no incoming links, excluding "index").
    """
    all_slugs = set(pages.keys())
    # Build incoming links map
    incoming: dict[str, set[str]] = {slug: set() for slug in all_slugs}
    for source_slug, targets in pages.items():
        for target in targets:
            if target in incoming:
                incoming[target].add(source_slug)

    orphans = []
    for slug in all_slugs:
        if slug == "index":
            continue
        if not incoming[slug]:
            orphans.append(slug)
    return orphans


def detect_broken_links(pages: dict[str, set[str]]) -> list[tuple[str, str]]:
    """Detect broken wikilinks — references to non-existent slugs.

    Args:
        pages: Mapping of slug -> set of slugs that page links to (outgoing).

    Returns:
        List of (source_slug, broken_target) tuples.
    """
    known_slugs = set(pages.keys())
    broken = []
    for source_slug, targets in pages.items():
        for target in targets:
            if target not in known_slugs:
                broken.append((source_slug, target))
    return broken



def detect_stale_pages(
    page_timestamps: dict[str, datetime],
    now: datetime,
    threshold_days: int = 90,
) -> list[str]:
    """Detect stale pages — pages not updated within the threshold.

    Args:
        page_timestamps: Mapping of slug -> updated datetime (timezone-aware).
        now: Reference "now" datetime (timezone-aware).
        threshold_days: Number of days after which a page is considered stale.

    Returns:
        List of slugs that are stale.
    """
    cutoff = now - timedelta(days=threshold_days)
    stale = []
    for slug, updated_at in page_timestamps.items():
        if updated_at < cutoff:
            stale.append(slug)
    return stale


# ------------------------------------------------------------------
# Strategies
# ------------------------------------------------------------------

# Slug strategy: kebab-case identifiers, excluding "index"
slug_strategy = st.from_regex(r"[a-z][a-z0-9]*(-[a-z0-9]+){0,3}", fullmatch=True).filter(
    lambda s: s != "index"
)

# Strategy for a set of wiki pages with wikilinks between them
@st.composite
def wiki_page_sets(draw):
    """Generate a dict of slug -> set of outgoing link slugs.

    Some links may point to existing slugs, some may not (for broken link testing).
    """
    slugs = draw(st.lists(slug_strategy, min_size=1, max_size=15, unique=True))
    pages = {}
    for slug in slugs:
        # Each page links to a subset of known slugs (possibly empty)
        targets = draw(
            st.lists(
                st.sampled_from(slugs),
                max_size=min(5, len(slugs)),
            ).map(set)
        )
        # Remove self-links
        targets.discard(slug)
        pages[slug] = targets
    return pages


@st.composite
def wiki_pages_with_broken_links(draw):
    """Generate pages where some links point to non-existent slugs."""
    slugs = draw(st.lists(slug_strategy, min_size=1, max_size=10, unique=True))
    # Generate some non-existent target slugs
    ghost_slugs = draw(
        st.lists(
            st.from_regex(r"ghost-[a-z]{2,6}", fullmatch=True),
            min_size=0,
            max_size=5,
            unique=True,
        )
    )
    # Ensure ghost slugs don't collide with real slugs
    ghost_slugs = [g for g in ghost_slugs if g not in slugs]

    all_possible_targets = slugs + ghost_slugs
    pages = {}
    for slug in slugs:
        if all_possible_targets:
            targets = draw(
                st.lists(
                    st.sampled_from(all_possible_targets),
                    max_size=min(5, len(all_possible_targets)),
                ).map(set)
            )
        else:
            targets = set()
        targets.discard(slug)
        pages[slug] = targets
    return pages


# Strategy for page timestamps with a reference "now"
@st.composite
def page_timestamps_and_now(draw):
    """Generate page metadata with updated timestamps and a reference 'now' date."""
    slugs = draw(st.lists(slug_strategy, min_size=1, max_size=10, unique=True))
    # Pick a reference "now" somewhere in a reasonable range
    now = draw(
        st.datetimes(
            min_value=datetime(2024, 1, 1),
            max_value=datetime(2026, 1, 1),
            timezones=st.just(timezone.utc),
        )
    )
    page_timestamps = {}
    for slug in slugs:
        # Generate an updated timestamp that may or may not be stale
        # Offset from now: -365 days to +30 days
        offset_days = draw(st.integers(min_value=-365, max_value=30))
        updated_at = now + timedelta(days=offset_days)
        page_timestamps[slug] = updated_at
    return page_timestamps, now


# ------------------------------------------------------------------
# Property 6: Orphan page detection correctness
# Feature: second-brain, Property 6: Orphan page detection correctness
# ------------------------------------------------------------------


class TestOrphanDetectionProperty:
    """**Validates: Requirements 6.2**"""

    @settings(max_examples=100)
    @given(pages=wiki_page_sets())
    def test_orphan_iff_no_incoming_links(self, pages):
        """A page is flagged as orphan iff no other page links to it (index excluded)."""
        # Feature: second-brain, Property 6: Orphan page detection correctness
        orphans = set(detect_orphans(pages))

        # Build expected incoming links
        incoming = {slug: set() for slug in pages}
        for source_slug, targets in pages.items():
            for target in targets:
                if target in incoming:
                    incoming[target].add(source_slug)

        for slug in pages:
            if slug == "index":
                assert slug not in orphans, "Index page should never be flagged as orphan"
                continue

            has_incoming = len(incoming[slug]) > 0
            if has_incoming:
                assert slug not in orphans, (
                    f"Page '{slug}' has incoming links {incoming[slug]} but was flagged as orphan"
                )
            else:
                assert slug in orphans, (
                    f"Page '{slug}' has no incoming links but was NOT flagged as orphan"
                )

    @settings(max_examples=100)
    @given(pages=wiki_page_sets())
    def test_index_page_excluded_from_orphans(self, pages):
        """The index page is never flagged as orphan even if no page links to it."""
        # Feature: second-brain, Property 6: Orphan page detection correctness
        # Add an index page with no incoming links
        pages_with_index = dict(pages)
        pages_with_index["index"] = set()

        orphans = detect_orphans(pages_with_index)
        assert "index" not in orphans, "Index page should be excluded from orphan detection"

    @settings(max_examples=100)
    @given(pages=wiki_page_sets())
    def test_fully_linked_pages_have_no_orphans(self, pages):
        """If every non-index page is linked to by at least one other page, no orphans."""
        # Feature: second-brain, Property 6: Orphan page detection correctness
        # Make every page linked to by the first page
        slugs = list(pages.keys())
        if len(slugs) >= 2:
            first = slugs[0]
            for slug in slugs[1:]:
                pages[first].add(slug)

        orphans = detect_orphans(pages)
        # Only the first page could be an orphan (if no one links to it)
        for slug in slugs[1:]:
            assert slug not in orphans, (
                f"Page '{slug}' is linked by '{first}' but flagged as orphan"
            )


# ------------------------------------------------------------------
# Property 7: Broken wikilink detection correctness
# Feature: second-brain, Property 7: Broken wikilink detection correctness
# ------------------------------------------------------------------


class TestBrokenLinkDetectionProperty:
    """**Validates: Requirements 6.3**"""

    @settings(max_examples=100)
    @given(pages=wiki_pages_with_broken_links())
    def test_broken_iff_target_not_in_known_slugs(self, pages):
        """A wikilink is flagged as broken iff the target slug does not exist."""
        # Feature: second-brain, Property 7: Broken wikilink detection correctness
        broken = detect_broken_links(pages)
        broken_set = set(broken)
        known_slugs = set(pages.keys())

        # Every broken link should reference a non-existent slug
        for source_slug, target in broken:
            assert target not in known_slugs, (
                f"Link {source_slug} -> {target} flagged as broken but target exists"
            )

        # Every link to a non-existent slug should be in the broken list
        for source_slug, targets in pages.items():
            for target in targets:
                if target not in known_slugs:
                    assert (source_slug, target) in broken_set, (
                        f"Link {source_slug} -> {target} is broken but not flagged"
                    )

    @settings(max_examples=100)
    @given(pages=wiki_page_sets())
    def test_no_broken_links_when_all_targets_exist(self, pages):
        """When all wikilinks point to existing pages, no broken links are detected."""
        # Feature: second-brain, Property 7: Broken wikilink detection correctness
        # wiki_page_sets only generates links to existing slugs
        broken = detect_broken_links(pages)
        assert len(broken) == 0, (
            f"Expected no broken links but found: {broken}"
        )

    @settings(max_examples=100)
    @given(pages=wiki_pages_with_broken_links())
    def test_broken_link_count_matches_non_existent_references(self, pages):
        """The number of broken links equals the total count of references to non-existent slugs."""
        # Feature: second-brain, Property 7: Broken wikilink detection correctness
        known_slugs = set(pages.keys())
        expected_count = sum(
            1
            for targets in pages.values()
            for target in targets
            if target not in known_slugs
        )
        broken = detect_broken_links(pages)
        assert len(broken) == expected_count, (
            f"Expected {expected_count} broken links, got {len(broken)}"
        )


# ------------------------------------------------------------------
# Property 8: Stale page detection correctness
# Feature: second-brain, Property 8: Stale page detection correctness
# ------------------------------------------------------------------


class TestStalePageDetectionProperty:
    """**Validates: Requirements 6.5**"""

    @settings(max_examples=100)
    @given(data=page_timestamps_and_now())
    def test_stale_iff_exceeds_90_days(self, data):
        """A page is flagged as stale iff (now - updated) > 90 days."""
        # Feature: second-brain, Property 8: Stale page detection correctness
        page_timestamps, now = data
        stale = set(detect_stale_pages(page_timestamps, now, threshold_days=90))

        cutoff = now - timedelta(days=90)
        for slug, updated_at in page_timestamps.items():
            if updated_at < cutoff:
                assert slug in stale, (
                    f"Page '{slug}' updated {updated_at} is older than cutoff {cutoff} "
                    f"but was NOT flagged as stale"
                )
            else:
                assert slug not in stale, (
                    f"Page '{slug}' updated {updated_at} is within cutoff {cutoff} "
                    f"but was flagged as stale"
                )

    @settings(max_examples=100)
    @given(data=page_timestamps_and_now())
    def test_recently_updated_pages_not_stale(self, data):
        """Pages updated within the last 90 days are never flagged as stale."""
        # Feature: second-brain, Property 8: Stale page detection correctness
        page_timestamps, now = data
        # Override all timestamps to be recent
        recent_timestamps = {
            slug: now - timedelta(days=45)
            for slug in page_timestamps
        }
        stale = detect_stale_pages(recent_timestamps, now, threshold_days=90)
        assert len(stale) == 0, (
            f"Expected no stale pages for recently updated wiki, got: {stale}"
        )

    @settings(max_examples=100)
    @given(data=page_timestamps_and_now())
    def test_very_old_pages_always_stale(self, data):
        """Pages updated more than 90 days ago are always flagged as stale."""
        # Feature: second-brain, Property 8: Stale page detection correctness
        page_timestamps, now = data
        # Override all timestamps to be very old
        old_timestamps = {
            slug: now - timedelta(days=200)
            for slug in page_timestamps
        }
        stale = detect_stale_pages(old_timestamps, now, threshold_days=90)
        assert set(stale) == set(old_timestamps.keys()), (
            f"Expected all pages to be stale, got: {stale}"
        )
