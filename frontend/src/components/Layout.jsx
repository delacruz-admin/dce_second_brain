import { NavLink, Outlet } from 'react-router-dom';
import { logout } from '../auth';

const navItems = [
  { to: '/', label: 'Dashboard', icon: '🏠' },
  { to: '/wiki', label: 'Wiki', icon: '📚' },
  { to: '/upload', label: 'Upload', icon: '📤' },
  { to: '/query', label: 'Query', icon: '🔍' },
  { to: '/lint', label: 'Lint', icon: '🩺' },
  { to: '/logs', label: 'Logs', icon: '📋' },
];

export default function Layout() {
  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="w-56 flex-shrink-0 bg-gray-900 text-gray-100 flex flex-col">
        <div className="px-4 py-5 border-b border-gray-700">
          <h1 className="text-lg font-bold tracking-tight">Second Brain</h1>
        </div>

        <nav className="flex-1 px-2 py-4 space-y-1" aria-label="Main navigation">
          {navItems.map(({ to, label, icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium transition-colors ${
                  isActive
                    ? 'bg-gray-700 text-white'
                    : 'text-gray-300 hover:bg-gray-800 hover:text-white'
                }`
              }
            >
              <span aria-hidden="true">{icon}</span>
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="px-2 py-4 border-t border-gray-700">
          <button
            onClick={logout}
            className="w-full flex items-center gap-3 px-3 py-2 rounded-md text-sm font-medium text-gray-300 hover:bg-gray-800 hover:text-white transition-colors"
          >
            <span aria-hidden="true">🚪</span>
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
