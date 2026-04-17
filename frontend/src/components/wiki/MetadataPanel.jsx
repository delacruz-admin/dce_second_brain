import WikilinkRenderer from './WikilinkRenderer';

const CONFIDENCE_COLORS = {
  high: 'bg-green-100 text-green-800',
  medium: 'bg-yellow-100 text-yellow-800',
  low: 'bg-red-100 text-red-800',
};

/**
 * Displays frontmatter fields in a structured panel.
 *
 * @param {{ frontmatter: import('../../parsers/frontmatter').WikiFrontmatter }} props
 */
export default function MetadataPanel({ frontmatter }) {
  if (!frontmatter) return null;

  const { title, type, sources, related, created, updated, confidence } = frontmatter;

  return (
    <div className="bg-gray-50 border border-gray-200 rounded-lg p-4 space-y-3 text-sm">
      <h3 className="font-semibold text-gray-900 text-base">{title}</h3>

      <div className="grid grid-cols-2 gap-x-4 gap-y-2">
        <div>
          <span className="text-gray-500 text-xs uppercase tracking-wider">Type</span>
          <p className="text-gray-800 capitalize">{type}</p>
        </div>

        <div>
          <span className="text-gray-500 text-xs uppercase tracking-wider">Confidence</span>
          <p>
            <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium ${CONFIDENCE_COLORS[confidence] || 'bg-gray-100 text-gray-800'}`}>
              {confidence}
            </span>
          </p>
        </div>

        <div>
          <span className="text-gray-500 text-xs uppercase tracking-wider">Created</span>
          <p className="text-gray-800">{created ? new Date(created).toLocaleDateString() : '—'}</p>
        </div>

        <div>
          <span className="text-gray-500 text-xs uppercase tracking-wider">Updated</span>
          <p className="text-gray-800">{updated ? new Date(updated).toLocaleDateString() : '—'}</p>
        </div>
      </div>

      {sources && sources.length > 0 && (
        <div>
          <span className="text-gray-500 text-xs uppercase tracking-wider">Sources</span>
          <ul className="mt-1 space-y-0.5">
            {sources.map((src, i) => (
              <li key={i} className="text-gray-700 text-xs truncate" title={src}>
                {src}
              </li>
            ))}
          </ul>
        </div>
      )}

      {related && related.length > 0 && (
        <div>
          <span className="text-gray-500 text-xs uppercase tracking-wider">Related</span>
          <ul className="mt-1 space-y-0.5">
            {related.map((rel, i) => (
              <li key={i} className="text-gray-700 text-xs">
                <WikilinkRenderer content={rel} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
