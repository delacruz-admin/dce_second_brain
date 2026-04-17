import { describe, it, expect } from 'vitest';
import { parseWikilinks, serializeWikilinks, renderWikilinks } from './wikilinks';
import type { WikilinkMatch } from './wikilinks';

describe('parseWikilinks', () => {
  it('extracts a single wikilink', () => {
    const content = 'See [[neural-networks]] for details.';
    const matches = parseWikilinks(content);

    expect(matches).toHaveLength(1);
    expect(matches[0].fullMatch).toBe('[[neural-networks]]');
    expect(matches[0].pageName).toBe('neural-networks');
    expect(matches[0].startIndex).toBe(4);
    expect(matches[0].endIndex).toBe(23);
  });

  it('extracts multiple wikilinks', () => {
    const content = '[[page-a]] and [[page-b]] are related to [[page-c]].';
    const matches = parseWikilinks(content);

    expect(matches).toHaveLength(3);
    expect(matches[0].pageName).toBe('page-a');
    expect(matches[1].pageName).toBe('page-b');
    expect(matches[2].pageName).toBe('page-c');
  });

  it('ignores empty brackets [[]]', () => {
    const content = 'Empty [[]] should be ignored.';
    const matches = parseWikilinks(content);
    expect(matches).toHaveLength(0);
  });

  it('ignores single brackets [foo]', () => {
    const content = 'Single [brackets] are not wikilinks.';
    const matches = parseWikilinks(content);
    expect(matches).toHaveLength(0);
  });

  it('ignores nested brackets [[[foo]]]', () => {
    const content = 'Nested [[[foo]]] should be ignored.';
    const matches = parseWikilinks(content);
    expect(matches).toHaveLength(0);
  });

  it('returns empty array for empty string', () => {
    expect(parseWikilinks('')).toEqual([]);
  });

  it('returns empty array for null/undefined', () => {
    expect(parseWikilinks(null as unknown as string)).toEqual([]);
  });

  it('handles wikilinks with spaces in page names', () => {
    const content = 'See [[my page name]] here.';
    const matches = parseWikilinks(content);

    expect(matches).toHaveLength(1);
    expect(matches[0].pageName).toBe('my page name');
  });

  it('handles wikilinks with pipe aliases like [[slug|Display Name]]', () => {
    const content = 'See [[tesla-autopilot|Tesla]] here.';
    const matches = parseWikilinks(content);

    expect(matches).toHaveLength(1);
    expect(matches[0].pageName).toBe('tesla-autopilot|Tesla');
  });

  it('handles content with no wikilinks', () => {
    const content = 'Just plain text with no links.';
    const matches = parseWikilinks(content);
    expect(matches).toHaveLength(0);
  });

  it('handles adjacent wikilinks', () => {
    const content = '[[page-a]][[page-b]]';
    const matches = parseWikilinks(content);

    expect(matches).toHaveLength(2);
    expect(matches[0].pageName).toBe('page-a');
    expect(matches[1].pageName).toBe('page-b');
  });
});

describe('serializeWikilinks', () => {
  it('reconstructs wikilinks at specified positions', () => {
    const content = 'See page-a and page-b here.';
    const links: WikilinkMatch[] = [
      { fullMatch: '[[page-a]]', pageName: 'page-a', startIndex: 4, endIndex: 10 },
      { fullMatch: '[[page-b]]', pageName: 'page-b', startIndex: 15, endIndex: 21 },
    ];

    const result = serializeWikilinks(content, links);
    expect(result).toBe('See [[page-a]] and [[page-b]] here.');
  });

  it('returns original content when links array is empty', () => {
    const content = 'No links here.';
    expect(serializeWikilinks(content, [])).toBe(content);
  });

  it('returns empty string for empty content', () => {
    expect(serializeWikilinks('', [])).toBe('');
  });
});

describe('renderWikilinks', () => {
  it('splits content into text and wikilink segments', () => {
    const content = 'See [[neural-networks]] for details.';
    const segments = renderWikilinks(content);

    expect(segments).toHaveLength(3);
    expect(segments[0]).toBe('See ');
    expect(segments[1]).toEqual({ type: 'wikilink', pageName: 'neural-networks' });
    expect(segments[2]).toBe(' for details.');
  });

  it('handles content with no wikilinks', () => {
    const content = 'Just plain text.';
    const segments = renderWikilinks(content);

    expect(segments).toHaveLength(1);
    expect(segments[0]).toBe('Just plain text.');
  });

  it('handles content starting with a wikilink', () => {
    const content = '[[page-a]] is important.';
    const segments = renderWikilinks(content);

    expect(segments).toHaveLength(2);
    expect(segments[0]).toEqual({ type: 'wikilink', pageName: 'page-a' });
    expect(segments[1]).toBe(' is important.');
  });

  it('handles content ending with a wikilink', () => {
    const content = 'See [[page-a]]';
    const segments = renderWikilinks(content);

    expect(segments).toHaveLength(2);
    expect(segments[0]).toBe('See ');
    expect(segments[1]).toEqual({ type: 'wikilink', pageName: 'page-a' });
  });

  it('handles multiple adjacent wikilinks', () => {
    const content = '[[page-a]][[page-b]]';
    const segments = renderWikilinks(content);

    expect(segments).toHaveLength(2);
    expect(segments[0]).toEqual({ type: 'wikilink', pageName: 'page-a' });
    expect(segments[1]).toEqual({ type: 'wikilink', pageName: 'page-b' });
  });

  it('returns empty array for empty string', () => {
    expect(renderWikilinks('')).toEqual([]);
  });

  it('leaves single brackets unmodified', () => {
    const content = 'Array [0] and [[real-link]] here.';
    const segments = renderWikilinks(content);

    expect(segments).toHaveLength(3);
    expect(segments[0]).toBe('Array [0] and ');
    expect(segments[1]).toEqual({ type: 'wikilink', pageName: 'real-link' });
    expect(segments[2]).toBe(' here.');
  });

  it('leaves empty brackets [[]] unmodified', () => {
    const content = 'Empty [[]] and [[valid-link]] here.';
    const segments = renderWikilinks(content);

    expect(segments).toHaveLength(3);
    expect(segments[0]).toBe('Empty [[]] and ');
    expect(segments[1]).toEqual({ type: 'wikilink', pageName: 'valid-link' });
    expect(segments[2]).toBe(' here.');
  });
});

describe('wikilink round-trip', () => {
  it('parse then serialize produces identical output', () => {
    const content = 'See [[neural-networks]] and [[deep-learning]] for more.';
    const matches = parseWikilinks(content);
    const result = serializeWikilinks(content, matches);

    expect(result).toBe(content);
  });

  it('non-wikilink brackets are preserved in round-trip', () => {
    const content = 'Array [0] and [[real-link]] and [[]] empty.';
    const matches = parseWikilinks(content);
    const result = serializeWikilinks(content, matches);

    expect(result).toBe(content);
  });
});
