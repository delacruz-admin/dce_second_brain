import { useState } from 'react';

const PAGE_TYPES = ['all', 'sources', 'entities', 'concepts', 'synthesis'];

/**
 * Text input that filters wiki index entries by title (case-insensitive substring)
 * and optionally by page type.
 *
 * @param {{ onFilter: (query: string, type: string) => void }} props
 */
export default function SearchBar({ onFilter }) {
  const [query, setQuery] = useState('');
  const [type, setType] = useState('all');

  function handleQueryChange(e) {
    const value = e.target.value;
    setQuery(value);
    onFilter(value, type);
  }

  function handleTypeChange(e) {
    const value = e.target.value;
    setType(value);
    onFilter(query, value);
  }

  return (
    <div className="flex gap-2 p-3 border-b border-gray-200 bg-white">
      <input
        type="text"
        placeholder="Search pages…"
        value={query}
        onChange={handleQueryChange}
        className="flex-1 px-3 py-1.5 text-sm border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
        aria-label="Search wiki pages"
      />
      <select
        value={type}
        onChange={handleTypeChange}
        className="px-2 py-1.5 text-sm border border-gray-300 rounded-md bg-white focus:outline-none focus:ring-2 focus:ring-blue-500"
        aria-label="Filter by page type"
      >
        {PAGE_TYPES.map((t) => (
          <option key={t} value={t}>
            {t === 'all' ? 'All types' : t.charAt(0).toUpperCase() + t.slice(1)}
          </option>
        ))}
      </select>
    </div>
  );
}
