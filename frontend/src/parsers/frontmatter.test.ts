import { describe, it, expect } from 'vitest';
import { parseFrontmatter, serializeFrontmatter } from './frontmatter';
import type { WikiFrontmatter, ParsedWikiPage } from './frontmatter';

describe('parseFrontmatter', () => {
  it('parses valid frontmatter with all fields', () => {
    const markdown = `---
title: "Andrej Karpathy"
type: entity
sources:
  - "abc-123/raw/uuid1_paper.pdf"
related:
  - "[[neural-networks]]"
  - "[[openai]]"
created: "2025-01-15T10:30:00Z"
updated: "2025-01-20T14:00:00Z"
confidence: high
---
# Andrej Karpathy

Some body content here.`;

    const result = parseFrontmatter(markdown);

    expect(result.frontmatter.title).toBe('Andrej Karpathy');
    expect(result.frontmatter.type).toBe('entity');
    expect(result.frontmatter.sources).toEqual(['abc-123/raw/uuid1_paper.pdf']);
    expect(result.frontmatter.related).toEqual(['[[neural-networks]]', '[[openai]]']);
    expect(result.frontmatter.created).toBe('2025-01-15T10:30:00Z');
    expect(result.frontmatter.updated).toBe('2025-01-20T14:00:00Z');
    expect(result.frontmatter.confidence).toBe('high');
    expect(result.body).toBe('# Andrej Karpathy\n\nSome body content here.');
  });

  it('returns default frontmatter when no frontmatter delimiters exist', () => {
    const markdown = '# Just a heading\n\nSome content.';
    const result = parseFrontmatter(markdown);

    expect(result.frontmatter.title).toBe('');
    expect(result.frontmatter.type).toBe('source');
    expect(result.body).toBe(markdown);
  });

  it('returns default frontmatter for empty string', () => {
    const result = parseFrontmatter('');
    expect(result.frontmatter.title).toBe('');
    expect(result.body).toBe('');
  });

  it('returns default frontmatter for null/undefined input', () => {
    const result = parseFrontmatter(null as unknown as string);
    expect(result.frontmatter.title).toBe('');
    expect(result.body).toBe('');
  });

  it('handles empty body after frontmatter', () => {
    const markdown = `---
title: "Test"
type: source
sources: []
related: []
created: "2025-01-01T00:00:00Z"
updated: "2025-01-01T00:00:00Z"
confidence: low
---
`;

    const result = parseFrontmatter(markdown);
    expect(result.frontmatter.title).toBe('Test');
    expect(result.body).toBe('');
  });

  it('handles malformed YAML gracefully', () => {
    const markdown = `---
title: [invalid yaml
  : broken: stuff
---
Some body.`;

    const result = parseFrontmatter(markdown);
    expect(result.frontmatter.title).toBe('');
    expect(result.body).toBe(markdown);
  });

  it('handles missing closing delimiter', () => {
    const markdown = `---
title: "Test"
type: source
No closing delimiter here`;

    const result = parseFrontmatter(markdown);
    expect(result.body).toBe(markdown);
  });

  it('defaults invalid type to source', () => {
    const markdown = `---
title: "Test"
type: invalid_type
sources: []
related: []
created: "2025-01-01T00:00:00Z"
updated: "2025-01-01T00:00:00Z"
confidence: medium
---
Body`;

    const result = parseFrontmatter(markdown);
    expect(result.frontmatter.type).toBe('source');
  });

  it('defaults invalid confidence to low', () => {
    const markdown = `---
title: "Test"
type: entity
sources: []
related: []
created: "2025-01-01T00:00:00Z"
updated: "2025-01-01T00:00:00Z"
confidence: super_high
---
Body`;

    const result = parseFrontmatter(markdown);
    expect(result.frontmatter.confidence).toBe('low');
  });

  it('filters non-string items from arrays', () => {
    const markdown = `---
title: "Test"
type: source
sources:
  - "valid-source"
  - 123
related:
  - "[[valid-link]]"
  - true
created: "2025-01-01T00:00:00Z"
updated: "2025-01-01T00:00:00Z"
confidence: low
---
Body`;

    const result = parseFrontmatter(markdown);
    expect(result.frontmatter.sources).toEqual(['valid-source']);
    expect(result.frontmatter.related).toEqual(['[[valid-link]]']);
  });
});

describe('serializeFrontmatter', () => {
  it('serializes a complete page back to markdown', () => {
    const page: ParsedWikiPage = {
      frontmatter: {
        title: 'Test Page',
        type: 'concept',
        sources: ['source-1'],
        related: ['[[related-page]]'],
        created: '2025-01-01T00:00:00Z',
        updated: '2025-01-02T00:00:00Z',
        confidence: 'medium',
      },
      body: '# Test Page\n\nContent here.',
    };

    const result = serializeFrontmatter(page);

    expect(result).toContain('---\n');
    expect(result).toContain('title: Test Page');
    expect(result).toContain('type: concept');
    expect(result).toContain('confidence: medium');
    expect(result).toContain('# Test Page\n\nContent here.');
  });

  it('serializes a page with empty body', () => {
    const page: ParsedWikiPage = {
      frontmatter: {
        title: 'Empty',
        type: 'source',
        sources: [],
        related: [],
        created: '2025-01-01T00:00:00Z',
        updated: '2025-01-01T00:00:00Z',
        confidence: 'low',
      },
      body: '',
    };

    const result = serializeFrontmatter(page);
    expect(result).toMatch(/---\n[\s\S]+\n---\n$/);
  });
});

describe('frontmatter round-trip', () => {
  it('parse(serialize(page)) preserves frontmatter fields', () => {
    const original: ParsedWikiPage = {
      frontmatter: {
        title: 'Round Trip Test',
        type: 'entity',
        sources: ['src-1', 'src-2'],
        related: ['[[page-a]]', '[[page-b]]'],
        created: '2025-06-01T12:00:00Z',
        updated: '2025-06-15T08:30:00Z',
        confidence: 'high',
      },
      body: '# Round Trip Test\n\nBody content with [[wikilinks]].\n',
    };

    const serialized = serializeFrontmatter(original);
    const parsed = parseFrontmatter(serialized);

    expect(parsed.frontmatter).toEqual(original.frontmatter);
    expect(parsed.body).toBe(original.body);
  });

  it('serialize(parse(serialize(fm))) is idempotent', () => {
    const original: ParsedWikiPage = {
      frontmatter: {
        title: 'Idempotent Test',
        type: 'synthesis',
        sources: [],
        related: ['[[concept-a]]'],
        created: '2025-01-01T00:00:00Z',
        updated: '2025-01-01T00:00:00Z',
        confidence: 'medium',
      },
      body: 'Some body.\n',
    };

    const first = serializeFrontmatter(original);
    const second = serializeFrontmatter(parseFrontmatter(first));

    expect(second).toBe(first);
  });
});
