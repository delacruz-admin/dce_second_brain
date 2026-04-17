import { useEffect, useState } from 'react';
import { getPage } from '../../api/client';
import { parseFrontmatter } from '../../parsers/frontmatter';
import MetadataPanel from './MetadataPanel';
import WikilinkRenderer from './WikilinkRenderer';

/**
 * Fetches a wiki page by type/slug, parses frontmatter,
 * and renders the markdown body with a metadata panel.
 *
 * @param {{ type: string, slug: string }} props
 */
export default function WikiPage({ type, slug }) {
  const [page, setPage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!type || !slug) {
      setLoading(false);
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    getPage(type, slug)
      .then((data) => {
        if (!cancelled) {
          const parsed = parseFrontmatter(data.content || '');
          setPage(parsed);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message || 'Failed to load page');
          setLoading(false);
        }
      });

    return () => { cancelled = true; };
  }, [type, slug]);

  if (!type || !slug) {
    return (
      <div className="flex items-center justify-center h-full text-gray-400 text-sm">
        Select a page from the index
      </div>
    );
  }

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full text-gray-500 text-sm">
        Loading page…
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center h-full text-red-600 text-sm">
        {error}
      </div>
    );
  }

  if (!page) return null;

  const { frontmatter, body } = page;

  // Split body into paragraphs for rendering with wikilinks
  const paragraphs = body.split('\n');

  return (
    <div className="p-6 max-w-3xl space-y-6">
      <MetadataPanel frontmatter={frontmatter} />

      <div className="prose prose-sm max-w-none">
        {paragraphs.map((line, i) => {
          if (line.startsWith('# ')) {
            return <h1 key={i} className="text-2xl font-bold text-gray-900 mt-6 mb-2"><WikilinkRenderer content={line.slice(2)} /></h1>;
          }
          if (line.startsWith('## ')) {
            return <h2 key={i} className="text-xl font-semibold text-gray-800 mt-5 mb-2"><WikilinkRenderer content={line.slice(3)} /></h2>;
          }
          if (line.startsWith('### ')) {
            return <h3 key={i} className="text-lg font-medium text-gray-700 mt-4 mb-1"><WikilinkRenderer content={line.slice(4)} /></h3>;
          }
          if (line.startsWith('- ')) {
            return (
              <li key={i} className="ml-4 text-gray-700">
                <WikilinkRenderer content={line.slice(2)} />
              </li>
            );
          }
          if (line.trim() === '') {
            return <div key={i} className="h-2" />;
          }
          return (
            <p key={i} className="text-gray-700 leading-relaxed">
              <WikilinkRenderer content={line} />
            </p>
          );
        })}
      </div>
    </div>
  );
}
