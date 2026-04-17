/**
 * Represents a matched wikilink in content.
 */
export interface WikilinkMatch {
  /** The full match including brackets, e.g. "[[page-name]]" */
  fullMatch: string;
  /** The page name inside the brackets, e.g. "page-name" */
  pageName: string;
  /** Start index of the match in the original string */
  startIndex: number;
  /** End index of the match in the original string (exclusive) */
  endIndex: number;
}

/**
 * Regex to match valid wikilinks: [[non-empty-content]]
 *
 * Uses negative lookbehind (?<!\[) and negative lookahead (?!\]) to ensure
 * we match exactly two brackets on each side — not three or more.
 *
 * - Matches `[[` followed by one or more characters that are NOT `[` or `]`, then `]]`
 * - Ignores:
 *   - Empty brackets `[[]]` (requires at least one char inside)
 *   - Nested brackets `[[[foo]]]` (lookbehind/lookahead reject extra brackets)
 *   - Single brackets `[foo]` (requires double brackets)
 */
const WIKILINK_REGEX = /(?<!\[)\[\[([^\[\]]+)\]\](?!\])/g;

/**
 * Extract all valid wikilinks from markdown content.
 *
 * Valid wikilinks match the pattern [[non-empty-page-name]].
 * Ignores: single brackets, empty brackets [[]], nested brackets.
 */
export function parseWikilinks(content: string): WikilinkMatch[] {
  if (!content || typeof content !== 'string') {
    return [];
  }

  const matches: WikilinkMatch[] = [];
  let match: RegExpExecArray | null;

  // Reset regex state
  WIKILINK_REGEX.lastIndex = 0;

  while ((match = WIKILINK_REGEX.exec(content)) !== null) {
    const fullMatch = match[0];
    const pageName = match[1];
    const startIndex = match.index;
    const endIndex = startIndex + fullMatch.length;

    matches.push({
      fullMatch,
      pageName,
      startIndex,
      endIndex,
    });
  }

  return matches;
}

/**
 * Replace page name references with [[page-name]] notation.
 *
 * Takes content and a list of WikilinkMatch objects, and ensures
 * the page names at the specified positions are wrapped in [[ ]].
 * This is primarily useful for re-inserting wikilink notation after
 * modifications to the content.
 */
export function serializeWikilinks(content: string, links: WikilinkMatch[]): string {
  if (!content || !links || links.length === 0) {
    return content || '';
  }

  // Sort links by startIndex in descending order so replacements
  // don't shift indices of earlier matches
  const sorted = [...links].sort((a, b) => b.startIndex - a.startIndex);

  let result = content;
  for (const link of sorted) {
    const before = result.slice(0, link.startIndex);
    const after = result.slice(link.endIndex);
    result = before + `[[${link.pageName}]]` + after;
  }

  return result;
}

/**
 * A wikilink segment for React rendering.
 */
export type WikilinkSegment =
  | string
  | { type: 'wikilink'; pageName: string };

/**
 * Split content into text segments and wikilink objects for React rendering.
 *
 * Returns an array where plain text is represented as strings and
 * wikilinks are represented as objects with type 'wikilink' and pageName.
 * Non-wikilink bracket patterns are left unmodified in text segments.
 */
export function renderWikilinks(content: string): WikilinkSegment[] {
  if (!content || typeof content !== 'string') {
    return [];
  }

  const segments: WikilinkSegment[] = [];
  let lastIndex = 0;

  // Reset regex state
  WIKILINK_REGEX.lastIndex = 0;

  let match: RegExpExecArray | null;
  while ((match = WIKILINK_REGEX.exec(content)) !== null) {
    // Add any text before this match
    if (match.index > lastIndex) {
      segments.push(content.slice(lastIndex, match.index));
    }

    // Add the wikilink object
    segments.push({
      type: 'wikilink',
      pageName: match[1],
    });

    lastIndex = match.index + match[0].length;
  }

  // Add any remaining text after the last match
  if (lastIndex < content.length) {
    segments.push(content.slice(lastIndex));
  }

  return segments;
}
