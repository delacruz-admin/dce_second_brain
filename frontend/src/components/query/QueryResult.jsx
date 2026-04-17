import WikilinkRenderer from '../wiki/WikilinkRenderer';

/**
 * Displays the query answer with wikilink citations rendered as clickable links.
 *
 * @param {{ result: { answer: string, citations: Array<{ slug: string, title: string, type: string }> } | null }} props
 */
export default function QueryResult({ result }) {
  if (!result) return null;

  const { answer, citations } = result;

  return (
    <div className="bg-white border border-gray-200 rounded-lg p-4 space-y-4">
      <div>
        <h3 className="text-sm font-semibold text-gray-900 mb-2">Answer</h3>
        <div className="text-sm text-gray-700 leading-relaxed whitespace-pre-wrap">
          <WikilinkRenderer content={answer} />
        </div>
      </div>

      {citations && citations.length > 0 && (
        <div>
          <h4 className="text-xs font-semibold text-gray-500 uppercase tracking-wider mb-1">Citations</h4>
          <ul className="space-y-0.5">
            {citations.map((cite, i) => (
              <li key={i} className="text-sm">
                <WikilinkRenderer content={`[[${cite.slug}]]`} />
                <span className="text-gray-400 text-xs ml-1">({cite.type})</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
