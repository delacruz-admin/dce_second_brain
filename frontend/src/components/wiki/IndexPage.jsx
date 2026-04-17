import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { getIndex } from '../../api/client';
import SearchBar from './SearchBar';

const TYPE_LABELS = {
  sources: 'Sources',
  entities: 'Entities',
  concepts: 'Concepts',
  synthesis: 'Synthesis',
};

const TYPE_COLORS = {
  sources: 'text-blue-600',
  entities: 'text-green-600',
  concepts: 'text-purple-600',
  synthesis: 'text-amber-600',
};

/**
 * Fetches the wiki index and displays pages grouped by type.
 * Integrates SearchBar for filtering.
 */
export default function IndexPage() {
  const [index, setIndex] = useState({ sources: [], entities: [], concepts: [], synthesis: [] });
  const [filtered, setFiltered] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    getIndex()
      .then((data) => {
        if (!cancelled) {
          setIndex(data);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message || 'Failed to load index');
          setLoading(false);
        }
      });
    return () => { cancelled = true; };
  }, []);

  function handleFilter(query, type) {
    if (!query && type === 'all') {
      setFiltered(null);
      return;
    }

    const lowerQuery = query.toLowerCase();
    const result = {};

    for (const [pageType, pages] of Object.entries(index)) {
      if (type !== 'all' && pageType !== type) continue;
      result[pageType] = pages.filter((page) =>
        page.title.toLowerCase().includes(lowerQuery)
      );
    }

    setFiltered(result);
  }

  const displayIndex = filtered || index;

  if (loading) {
    return (
      <div className="p-4 text-sm text-gray-500">Loading index…</div>
    );
  }

  if (error) {
    return (
      <div className="p-4 text-sm text-red-600">{error}</div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      <SearchBar onFilter={handleFilter} />
      <div className="flex-1 overflow-auto p-3 space-y-4">
        {Object.entries(displayIndex).map(([type, pages]) => {
          if (!pages || pages.length === 0) return null;
          return (
            <div key={type}>
              <h3 className={`text-xs font-semibold uppercase tracking-wider mb-1 ${TYPE_COLORS[type] || 'text-gray-500'}`}>
                {TYPE_LABELS[type] || type} ({pages.length})
              </h3>
              <ul className="space-y-0.5">
                {pages.map((page) => (
                  <li key={page.slug}>
                    <Link
                      to={`/wiki/${type}/${page.slug}`}
                      className="block px-2 py-1 text-sm text-gray-700 rounded hover:bg-gray-100 truncate"
                      title={page.title}
                    >
                      {page.title || page.slug}
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
        {Object.values(displayIndex).every((pages) => !pages || pages.length === 0) && (
          <p className="text-sm text-gray-400 text-center py-8">No pages found</p>
        )}
      </div>
    </div>
  );
}
