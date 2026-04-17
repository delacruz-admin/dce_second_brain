import { Routes, Route } from 'react-router-dom';
import Layout from './components/Layout';
import ProtectedRoute from './components/ProtectedRoute';
import DashboardPage from './pages/DashboardPage';
import WikiBrowserPage from './pages/WikiBrowserPage';
import UploadPage from './pages/UploadPage';
import QueryPage from './pages/QueryPage';
import LintPage from './pages/LintPage';
import LogsPage from './pages/LogsPage';

export default function App() {
  return (
    <ProtectedRoute>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/wiki" element={<WikiBrowserPage />} />
          <Route path="/wiki/:type/:slug" element={<WikiBrowserPage />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/query" element={<QueryPage />} />
          <Route path="/lint" element={<LintPage />} />
          <Route path="/logs" element={<LogsPage />} />
        </Route>
      </Routes>
    </ProtectedRoute>
  );
}
