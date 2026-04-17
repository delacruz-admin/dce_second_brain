import { Link } from 'react-router-dom';
import { renderWikilinks } from '../../parsers/wikilinks';

/**
 * Renders content with [[wikilinks]] replaced by React Router Link elements.
 *
 * @param {{ content: string }} props
 */
export default function WikilinkRenderer({ content }) {
  if (!content) return null;

  const segments = renderWikilinks(content);

  return (
    <>
      {segments.map((segment, i) => {
        if (typeof segment === 'string') {
          return <span key={i}>{segment}</span>;
        }
        // Wikilink segment — link to the wiki page.
        // Since we don't know the type from the link alone, link to a search-style path.
        // The WikiBrowserPage will handle resolving the type.
        return (
          <Link
            key={i}
            to={`/wiki?page=${encodeURIComponent(segment.pageName)}`}
            className="text-blue-600 hover:text-blue-800 underline"
          >
            {segment.pageName}
          </Link>
        );
      })}
    </>
  );
}
