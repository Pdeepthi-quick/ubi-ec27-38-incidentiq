// The page frame: top bar with navigation, then the page for the current URL.
// Anyone not logged in sees only the login page.

import { NavLink, Navigate, Route, Routes } from "react-router";

import { useAuth } from "./auth.jsx";
import Approvals from "./pages/Approvals.jsx";
import Ask from "./pages/Ask.jsx";
import Dashboard from "./pages/Dashboard.jsx";
import Diagnose from "./pages/Diagnose.jsx";
import IncidentDetail from "./pages/IncidentDetail.jsx";
import Incidents from "./pages/Incidents.jsx";
import Login from "./pages/Login.jsx";

export default function App() {
  const { user, checking, logout } = useAuth();

  if (checking) return <p className="page muted">Loading…</p>;
  if (!user) return <Login />;

  return (
    <>
      <header className="topbar">
        <span className="brand">IncidentIQ</span>
        <nav>
          <NavLink to="/" end>
            Dashboard
          </NavLink>
          <NavLink to="/incidents">Incidents</NavLink>
          <NavLink to="/diagnose">Diagnose</NavLink>
          <NavLink to="/approvals">Approvals</NavLink>
          <NavLink to="/ask">Ask</NavLink>
        </nav>
        <span className="who">
          {user.username} <span className="role">{user.role}</span>
          <button type="button" className="link" onClick={logout}>
            Log out
          </button>
        </span>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/incidents" element={<Incidents />} />
          <Route path="/incidents/:id" element={<IncidentDetail />} />
          <Route path="/diagnose" element={<Diagnose />} />
          <Route path="/approvals" element={<Approvals />} />
          <Route path="/ask" element={<Ask />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </>
  );
}
