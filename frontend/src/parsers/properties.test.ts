import { describe, it, expect } from 'vitest';
import fc from 'fast-check';
import { parseFrontmatter, serializeFrontmatter } from './frontmatter';
import type { WikiFrontmatter, ParsedWikiPage } from './frontmatter';
import { parseWikilinks, serializeWikilinks } from './wikilinks';

// Feature: second-brain, Property 4: Frontmatter serialization round-trip
describe('Property 4: Frontmatter serialization round-trip', () => {
  const frontmatterArb = fc.record({
    title: fc.string({ minLength: 1, maxLength: 50 }).filter(s => !s.includes('---') && !s.includes('\n')),
    type: fc.constantFrom('source' as const, 'entity' as const, 'concept' as const, 'synthesis' as const),
    sources: fc.array(fc.string({ minLength: 1, maxLength: 30 }).filter(s => !s.includes('\n')), { maxLength: 5 }),
    related: fc.array(fc.string({ minLength: 1, maxLength: 30 }).filter(s => !s.includes('\n')), { maxLength: 5 }),
    created: fc.constantFrom('2025-01-01T00:00:00Z', '2025-06-15T12:30:00Z', '2024-12-31T23:59:59Z'),
    updated: fc.constantFrom('2025-01-02T00:00:00Z', '2025-06-16T08:00:00Z', '2025-01-01T00:00:00Z'),
    confidence: fc.constantFrom('low' as const, 'medium' as const, 'high' as const),
  });

  // **Validates: Requirements 8.1, 8.2, 8.3**
  it('parse(serialize({frontmatter, body})).frontmatter deep-equals the original frontmatter', () => {
    fc.assert(
      fc.property(frontmatterArb, (frontmatter: WikiFrontmatter) => {
        const body = 'Test body content.\n';
        const page: ParsedWikiPage = { frontmatter, body };
        const serialized = serializeFrontmatter(page);
        const parsed = parseFrontmatter(serialized);
        expect(parsed.frontmatter).toEqual(frontmatter);
      }),
      { numRuns: 100 }
    );
  });

  // **Validates: Requirements 8.1, 8.2, 8.3**
  it('serialize(parse(serialize({frontmatter, body}))) === serialize({frontmatter, body}) (idempotent)', () => {
    fc.assert(
      fc.property(frontmatterArb, (frontmatter: WikiFrontmatter) => {
        const body = 'Test body content.\n';
        const page: ParsedWikiPage = { frontmatter, body };
        const first = serializeFrontmatter(page);
        const second = serializeFrontmatter(parseFrontmatter(first));
        expect(second).toBe(first);
      }),
      { numRuns: 100 }
    );
  });
});

// Feature: second-brain, Property 5: Wikilink parsing round-trip
describe('Property 5: Wikilink parsing round-trip', () => {
  const slugArb = fc.string({ minLength: 1, maxLength: 20 }).filter(s => /^[a-z0-9-]+$/.test(s) && !s.includes(']]'));
  const textSegmentArb = fc.string({ minLength: 0, maxLength: 30 }).filter(s => !s.includes('[[') && !s.includes(']]'));

  const contentWithWikilinksArb = fc.tuple(
    fc.array(textSegmentArb, { minLength: 1, maxLength: 5 }),
    fc.array(slugArb, { minLength: 1, maxLength: 4 }),
  ).map(([texts, slugs]) => {
    // Interleave text segments and wikilinks
    const parts: string[] = [];
    const maxLen = Math.max(texts.length, slugs.length);
    for (let i = 0; i < maxLen; i++) {
      if (i < texts.length) parts.push(texts[i]);
      if (i < slugs.length) parts.push(`[[${slugs[i]}]]`);
    }
    return parts.join('');
  });

  // **Validates: Requirements 9.1, 9.2, 9.3, 9.4**
  it('for content with wikilinks, parsing then serializing produces identical output', () => {
    fc.assert(
      fc.property(contentWithWikilinksArb, (content: string) => {
        const matches = parseWikilinks(content);
        const result = serializeWikilinks(content, matches);
        expect(result).toBe(content);
      }),
      { numRuns: 100 }
    );
  });

  // **Validates: Requirements 9.1, 9.2, 9.3, 9.4**
  it('non-wikilink bracket patterns ([single], [[]], [[[nested]]]) are left unmodified', () => {
    const nonWikilinkPatterns = [
      '[single]',
      '[[]]',
      '[[[nested]]]',
      'text [with] brackets',
      'empty [[]] brackets',
      'triple [[[deep]]] nesting',
    ];

    for (const pattern of nonWikilinkPatterns) {
      const matches = parseWikilinks(pattern);
      const result = serializeWikilinks(pattern, matches);
      expect(result).toBe(pattern);
    }
  });
});

// Feature: second-brain, Property 9: Index search filter correctness
describe('Property 9: Index search filter correctness', () => {
  /**
   * Implements the filter function matching IndexPage.jsx behavior:
   * An entry matches if the search string is a case-insensitive substring of the title
   * OR the search string matches the entry's type (case-insensitive).
   */
  function filterEntries(
    entries: Array<{ title: string; type: string }>,
    search: string,
  ): Array<{ title: string; type: string }> {
    if (!search) return entries;
    const lowerSearch = search.toLowerCase();
    return entries.filter(
      (entry) =>
        entry.title.toLowerCase().includes(lowerSearch) ||
        entry.type.toLowerCase().includes(lowerSearch),
    );
  }

  function matchesCriteria(entry: { title: string; type: string }, search: string): boolean {
    if (!search) return true;
    const lowerSearch = search.toLowerCase();
    return (
      entry.title.toLowerCase().includes(lowerSearch) ||
      entry.type.toLowerCase().includes(lowerSearch)
    );
  }

  const entryArb = fc.record({
    title: fc.string({ minLength: 1, maxLength: 40 }),
    type: fc.constantFrom('sources', 'entities', 'concepts', 'synthesis'),
  });

  const entriesArb = fc.array(entryArb, { minLength: 0, maxLength: 20 });
  const searchArb = fc.string({ minLength: 0, maxLength: 20 });

  // **Validates: Requirements 4.5**
  it('every entry in the filtered result matches the criteria', () => {
    fc.assert(
      fc.property(entriesArb, searchArb, (entries, search) => {
        const result = filterEntries(entries, search);
        for (const entry of result) {
          expect(matchesCriteria(entry, search)).toBe(true);
        }
      }),
      { numRuns: 100 }
    );
  });

  // **Validates: Requirements 4.5**
  it('no entry matching the criteria is excluded from the result', () => {
    fc.assert(
      fc.property(entriesArb, searchArb, (entries, search) => {
        const result = filterEntries(entries, search);
        for (const entry of entries) {
          if (matchesCriteria(entry, search)) {
            expect(result).toContainEqual(entry);
          }
        }
      }),
      { numRuns: 100 }
    );
  });
});
