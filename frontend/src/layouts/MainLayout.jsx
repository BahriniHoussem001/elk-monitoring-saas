
import { NavLink, Outlet } from "react-router-dom";
import {
  LayoutDashboard,
  FileSearch,
  Upload,
  History,
  Bell,
  Activity,
} from "lucide-react";

import "./MainLayout.css";


const menuItems = [
  { label: "Dashboard", path: "/dashboard", icon: LayoutDashboard },
  { label: "Logs Explorer", path: "/logs", icon: FileSearch },
  { label: "Import Logs", path: "/import", icon: Upload },
  { label: "Search History", path: "/history", icon: History },
  { label: "Alerts", path: "/alerts", icon: Bell },
  { label: "Analyse des anomalies", path: "/anomalies", icon: FileSearch },
  { label: "Tableau de bord Kibana", path: "/kibana", icon: LayoutDashboard },
];


function MainLayout() {
  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <Activity size={28} />
          <span>ELK Monitoring</span>
        </div>

        <nav className="sidebar-nav">
          {menuItems.map((item) => {
            const Icon = item.icon;

            return (
              <NavLink
                key={item.path}
                to={item.path}
                className={({ isActive }) =>
                  `nav-item ${isActive ? "active" : ""}`
                }
              >
                <Icon size={19} />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <span>ELK Monitoring SaaS</span>
          <small>Version 1.0</small>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <span>Monitoring Platform</span>
          <span className="environment-label">Development</span>
        </header>

        <div className="page-content">
          <Outlet />
        </div>
      </main>
    </div>
  );
}

export default MainLayout;
