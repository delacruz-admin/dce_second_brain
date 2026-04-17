import { Link } from 'react-router-dom';

const quickLinks = [
  { to: '/wiki', label: 'Browse Wiki', description: 'Explore your knowledge base', icon: '📚' },
  { to: '/upload', label: 'Upload Source', description: 'Add new documents', icon: '📤' },
  { to: '/query', label: 'Ask a Question', description: 'Query your knowledge', icon: '🔍' },
  { to: '/lint', label: 'Health Check', description: 'Scan for issues', icon: '🩺' },
];

/**
 * Landing page after login with a welcome message and quick links.
 */
export default function DashboardPage() {
  return (
    <div className="p-6 max-w-3xl mx-auto space-y-8">
      <div>
        <h1 className="text-3xl font-bold text-gray-900">Welcome to Second Brain</h1>
        <p className="text-gray-500 mt-2">
          Your personal knowledge management platform. Upload documents, explore your wiki,
          ask questions, and keep everything healthy.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {quickLinks.map(({ to, label, description, icon }) => (
          <Link
            key={to}
            to={to}
            className="flex items-start gap-3 p-4 bg-white border border-gray-200 rounded-lg hover:border-blue-300 hover:shadow-sm transition-all"
          >
            <span className="text-2xl" aria-hidden="true">{icon}</span>
            <div>
              <h2 className="text-sm font-semibold text-gray-900">{label}</h2>
              <p className="text-xs text-gray-500 mt-0.5">{description}</p>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
