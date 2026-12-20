
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";

import MainLayout from "./layouts/MainLayout";
import Dashboard from "./pages/Dashboard";
import LogsExplorer from "./pages/LogsExplorer";
import ImportLogs from "./pages/ImportLogs";
import SearchHistory from "./pages/SearchHistory";
import LogDetails from "./pages/LogDetails";
import Alerts from "./pages/Alerts";
import Anomalies from "./pages/Anomalies";
import KibanaDashboard from "./pages/KibanaDashboard";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<MainLayout />}>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/logs" element={<LogsExplorer />} />
          <Route path="/import" element={<ImportLogs />} />
          <Route path="/history" element={<SearchHistory />} />
          <Route path="/logs/:id" element={<LogDetails />} />
          <Route path="/alerts" element={<Alerts />} />
          <Route path="/anomalies" element={<Anomalies />} />
          <Route path="/kibana" element={<KibanaDashboard />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
