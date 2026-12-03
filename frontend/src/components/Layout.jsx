import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { api, clearSession, getUsername, saveUsername } from "../api";

function NavIcon({ name }) {
  if (name === "library") {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
        <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
      </svg>
    );
  }
  if (name === "search") {
    return (
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="11" cy="11" r="7" />
        <path d="m20 20-3.2-3.2" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 16V4" />
      <path d="m7 9 5-5 5 5" />
      <path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
    </svg>
  );
}

const NAV_ITEMS = [
  { to: "/", label: "文献库", icon: "library", end: true },
  { to: "/search", label: "智能检索", icon: "search" },
  { to: "/upload", label: "上传文献", icon: "upload" },
];

export default function Layout() {
  const navigate = useNavigate();
  const [username, setUsername] = useState(getUsername());

  useEffect(() => {
    api
      .me()
      .then((user) => {
        setUsername(user.username);
        saveUsername(user.username);
      })
      .catch(() => {});
  }, []);

  function handleLogout() {
    clearSession();
    navigate("/login", { replace: true });
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">文</div>
          <div>
            <div className="brand-name">文澜</div>
            <div className="brand-sub">云端文献共享平台</div>
          </div>
        </div>

        <nav className="nav">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-item${isActive ? " active" : ""}`}
            >
              <NavIcon name={item.icon} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-user">
          <div className="avatar">{(username || "用").slice(0, 1).toUpperCase()}</div>
          <div className="user-meta">
            <div className="user-name">{username || "成员"}</div>
            <div className="user-role">共享成员</div>
          </div>
          <button className="logout" type="button" onClick={handleLogout} title="退出登录">
            退出
          </button>
        </div>
      </aside>

      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
