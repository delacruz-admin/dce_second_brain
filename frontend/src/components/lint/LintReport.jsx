import { Link } from 'react-router-dom';

const ISSUE_SECTIONS = [
  { key: 'orphans', label: 'Orphan Pages', description: 'Pages with no incoming links', color: 'text-amber-600' },
  { key: 'brokenLinks', label: 'Broken Links', description: 'Wikilinks pointing to non-existent pages', color: 'text-red-600' },
  { key: 'contradictions', label: 'Contradictions', description: 'Conflicting information between pages', color: 'text-purple-600' },
  { key: 'stale', label: 'Stale Content', description: 'Pages not updated in over 90 days', color: 'text-gray-600' },
];

/**
 * Displays the lint report categorized by issue type with clickable links.
 *
 * @param {{ report: { orphans: any[], brokenLinks: any[], contradictions: any[], stale: any[] } | null }} props
 */
export default function LintReport({ report }) {
  if (!report) return null;

  const totalIssues = ISSUE_SECTIONS.reduce(
    (sum, { key }) => sum + (report[key]?.length || 0),
    0
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <h3 className="text-sm font-semibold text-gray-900">Lint Report</h3>
        <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${
          totalIssues === 0
            ? 'bg-green-100 text-green-700'
            : 'bg-yellow-100 text-yellow-700'
        }`}>
          {totalIssues} {totalIssues === 1 ? 'issue' : 'issues'}
        </span>
      </div>

      {totalIssues === 0 && (
        <p className="text-sm text-green-600">Your wiki looks healthy — no issues found.</p>
      )}

      {ISSUE_SECTIONS.map(({ key, label, description, color }) => {
        const items = report[key];
        if (!items || items.length === 0) return null;

        return (
          <div key={key} className="bg-white border border-gray-200 rounded-lg p-4">
            <h4 className={`text-sm font-semibold ${color}`}>
              {label} ({items.length})
            </h4>
            <p className="text-xs text-gray-400 mb-2">{description}</p>
            <ul className="space-y-1">
              {items.map((item, i) => {
                // Items can be strings (slugs) or objects with slug/title/type
                const slug = typeof item === 'string' ? item : item.slug;
                const title = typeof item === 'string' ? item : (item.title || item.slug);
                const type = typeof item === 'object' ? item.type : null;
                const message = typeof item === 'object' ? item.message : null;

                return (
                  <li key={i} className="text-sm">
                    {slug ? (
                      <Link
                        to={type ? `/wiki/${type}/${slug}` : `/wiki?page=${encodeURIComponent(slug)}`}
                        className="text-blue-600 hover:text-blue-800 underline"
                      >
                        {title}
                      </Link>
                    ) : (
                      <span className="text-gray-700">{title}</span>
                    )}
                    {message && (
                      <span className="text-gray-500 text-xs ml-2">— {message}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        );
      })}
    </div>
  );
}
