
import { useEffect, useState } from "react";

import {
  Database,
  CalendarDays,
  AlertTriangle,
  FolderUp,
  RefreshCw,
  Activity,
  UserRound,
} from "lucide-react";

import {
  ResponsiveContainer,
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
} from "recharts";

import {
  getDashboardSummary,
  getRecentImports,
  getDashboardCharts,
  getDashboardServices,
} from "../services/api";

import "./Dashboard.css";

// ============================================================
// 1. CONFIGURATION ET FONCTIONS UTILITAIRES
// ============================================================

// Les statuts des services sont encore fictifs.
// Ils seront remplacés par des contrôles réels.


function formatNumber(value) {
  if (value === null || value === undefined) {
    return "—";
  }

  return Number(value).toLocaleString("fr-FR");
}

function formatMilliseconds(value) {
  if (value === null || value === undefined) {
    return "—";
  }

  return `${Number(value).toLocaleString("fr-FR", {
    maximumFractionDigits: 2,
  })} ms`;
}

function formatDate(date) {
  if (!date) {
    return "—";
  }

  const [year, month, day] = date.split("-");
  return `${day}/${month}/${year}`;
}

function getImportStatus(status) {
  switch (status) {
    case "indexed":
      return "Indexé";

    case "indexing":
      return "Indexation en cours";

    case "saved":
      return "Enregistré";

    case "count_mismatch":
      return "Nombre de logs incohérent";

    default:
      return status || "Inconnu";
  }
}

// ============================================================
// 2. COMPOSANTS RÉUTILISABLES
// ============================================================

function KpiCard({ item }) {
  const Icon = item.icon;

  return (
    <div className="dashboard-card kpi-card">
      <div className={`kpi-icon kpi-${item.color}`}>
        <Icon size={23} />
      </div>

      <div className="kpi-value">
        {item.value}
      </div>

      <div className="kpi-title">
        {item.title}
      </div>

      <div
        className={
          item.color === "red"
            ? "kpi-change negative"
            : "kpi-change positive"
        }
      >
        {item.description}
      </div>
    </div>
  );
}

function ChartCard({ title, value, children }) {
  return (
    <div className="dashboard-card chart-card">
      <h3>{title}</h3>

      <div className="chart-value">
        {value}
      </div>

      <div className="chart-container">
        {children}
      </div>
    </div>
  );
}

function ChartContent({ loading, error, data, children }) {
  if (loading) {
    return <p>Chargement du graphique...</p>;
  }

  if (error) {
    return <p role="alert">{error}</p>;
  }

  if (data.length === 0) {
    return <p>Aucune donnée disponible.</p>;
  }

  return children;
}

// ============================================================
// 3. COMPOSANT PRINCIPAL : DASHBOARD
// ============================================================

export default function Dashboard() {

  // ----------------------------------------------------------
  // 3.1. États React
  // ----------------------------------------------------------

  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState(null);

  const [recentImports, setRecentImports] = useState([]);
  const [importsLoading, setImportsLoading] = useState(true);
  const [importsError, setImportsError] = useState(null);

  const [chartData, setChartData] = useState([]);
  const [chartsLoading, setChartsLoading] = useState(true);
  const [chartsError, setChartsError] = useState(null);

  const [refreshKey, setRefreshKey] = useState(0);
  const [refreshing, setRefreshing] = useState(false);
  const [services, setServices] = useState([]);
  const [servicesLoading, setServicesLoading] = useState(true);
  const [servicesError, setServicesError] = useState(null);

  // ----------------------------------------------------------
  // 3.2. Chargement des données depuis Flask
  // ----------------------------------------------------------

  useEffect(() => {
    let active = true;

    async function loadDashboard() {
      setSummaryLoading(true);
      setImportsLoading(true);
      setChartsLoading(true);
      setRefreshing(true);
      setServicesLoading(true);

      
      const [
        summaryResult,
        importsResult,
        chartsResult,
        servicesResult,
      ] = await Promise.allSettled([
            getDashboardSummary(),
            getRecentImports(5),
            getDashboardCharts(),
            getDashboardServices(),
          ]);


      if (!active) {
        return;
      }

      // Statistiques KPI
      if (summaryResult.status === "fulfilled") {
        setSummary(summaryResult.value);
        setSummaryError(null);
      } else {
        setSummary(null);
        setSummaryError(
          "Impossible de charger les indicateurs."
        );
      }

      // Imports récents
      if (importsResult.status === "fulfilled") {
        setRecentImports(
          importsResult.value.results ?? []
        );
        setImportsError(null);
      } else {
        setRecentImports([]);
        setImportsError(
          "Impossible de charger les imports récents."
        );
      }

      // Graphiques Elasticsearch
      if (chartsResult.status === "fulfilled") {
        const rows = (
          chartsResult.value.results ?? []
        ).map((item) => ({
          date: item.date,
          time: item.date.slice(5),
          totalLogs: item.total_logs,
          response: item.average_response_ms,
          errors: item.http_5xx,
          users: item.unique_users,
        }));

        setChartData(rows);
        setChartsError(null);
      } else {
        setChartData([]);
        setChartsError(
          "Impossible de charger les graphiques."
        );
      }

    if (servicesResult.status === "fulfilled") {
      setServices(servicesResult.value.services ?? []);
      setServicesError(null);
    }
    else {
      setServices([]);
      setServicesError(
      "Impossible de vérifier l'état des services."
      );
    }


      setSummaryLoading(false);
      setImportsLoading(false);
      setChartsLoading(false);
      setRefreshing(false);
      setServicesLoading(false);
    }

    loadDashboard();

    return () => {
      active = false;
    };
  }, [refreshKey]);

  // ----------------------------------------------------------
  // 3.3. Calcul des KPI
  // ----------------------------------------------------------

  const kpis = [
    {
      title: "Total des logs indexés",
      value: summaryLoading
        ? "..."
        : formatNumber(summary?.total_logs),
      description: "Données Elasticsearch",
      icon: Database,
      color: "blue",
    },
    {
      title: "Logs aujourd'hui",
      value: summaryLoading
        ? "..."
        : formatNumber(summary?.today_logs),
      description: "Aujourd'hui (UTC)",
      icon: CalendarDays,
      color: "purple",
    },
    {
      title: "Logs ERROR / CRITICAL",
      value: summaryLoading
        ? "..."
        : formatNumber(summary?.error_logs),
      description: "Total des erreurs",
      icon: AlertTriangle,
      color: "red",
    },
    {
      title: "Fichiers importés",
      value: summaryLoading
        ? "..."
        : formatNumber(summary?.imported_files),
      description: "Données MongoDB",
      icon: FolderUp,
      color: "green",
    },
  ];

  // ----------------------------------------------------------
  // 3.4. Statistiques des graphiques
  // ----------------------------------------------------------

  // Dernier jour contenant des événements.
  const lastActiveDay = [...chartData]
    .reverse()
    .find((item) => item.totalLogs > 0);

  const averageDisplay = formatMilliseconds(
    lastActiveDay?.response
  );

  const errorDisplay = formatNumber(
    lastActiveDay?.errors
  );

  const usersDisplay = formatNumber(
    lastActiveDay?.users
  );

  const firstDate = chartData[0]?.date;
  const lastDate = chartData[chartData.length - 1]?.date;

  const periodLabel =
    firstDate && lastDate
      ? `${formatDate(firstDate)} – ${formatDate(lastDate)} (UTC)`
      : "Période indisponible";

  // ----------------------------------------------------------
  // 3.5. Actualisation manuelle
  // ----------------------------------------------------------

  function handleRefresh() {
    setRefreshKey((previous) => previous + 1);
  }

  // ==========================================================
  // 4. INTERFACE JSX
  // ==========================================================

  return (
    <div className="dashboard-page">

      {/* ----------------------------------------------------
          4.1. EN-TÊTE
      ---------------------------------------------------- */}

      <div className="dashboard-heading">
        <div>
          <h1>Dashboard – Vue d'ensemble</h1>

          <p>
            Supervision des logs, des imports et des
            principaux indicateurs.
          </p>
        </div>

        <div className="dashboard-actions">
          <span className="demo-label">
            Données réelles
          </span>

          <span className="dashboard-user">
            <UserRound size={16} />
            Utilisateur
          </span>

          <button
            type="button"
            className="dashboard-refresh"
            onClick={handleRefresh}
            disabled={refreshing}
            title="Actualiser les statistiques"
            aria-label="Actualiser les statistiques"
          >
            <RefreshCw
              size={18}
              className={refreshing ? "refresh-spinning" : ""}
            />
          </button>
        </div>
      </div>

      {/* ----------------------------------------------------
          4.2. INDICATEURS KPI
      ---------------------------------------------------- */}

      {summaryError && (
        <p role="alert" className="dashboard-error">
          {summaryError}
        </p>
      )}

      <section className="kpi-grid">
        {kpis.map((item) => (
          <KpiCard
            key={item.title}
            item={item}
          />
        ))}
      </section>

      {/* ----------------------------------------------------
          4.3. INFORMATIONS DES GRAPHIQUES
      ---------------------------------------------------- */}

      <div className="dashboard-chart-info">
        <span>
          Période historique : {periodLabel}
        </span>

        <span>
          Valeurs principales : dernier jour avec des logs
          {lastActiveDay
            ? ` (${formatDate(lastActiveDay.date)})`
            : ""}
        </span>
      </div>

      {/* ----------------------------------------------------
          4.4. GRAPHIQUES ELASTICSEARCH
      ---------------------------------------------------- */}

      <section className="charts-grid">

        {/* Graphique 1 : Temps de réponse */}

        <ChartCard
          title="Temps de réponse moyen"
          value={chartsLoading ? "..." : averageDisplay}
        >
          <ChartContent
            loading={chartsLoading}
            error={chartsError}
            data={chartData}
          >
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient
                    id="responseGradient"
                    x1="0"
                    y1="0"
                    x2="0"
                    y2="1"
                  >
                    <stop
                      offset="0%"
                      stopColor="#2563eb"
                      stopOpacity={0.24}
                    />
                    <stop
                      offset="100%"
                      stopColor="#2563eb"
                      stopOpacity={0.02}
                    />
                  </linearGradient>
                </defs>

                <CartesianGrid
                  stroke="#e9edf4"
                  strokeDasharray="3 3"
                />

                <XAxis
                  dataKey="time"
                  tick={{ fontSize: 11 }}
                />

                <YAxis
                  tick={{ fontSize: 11 }}
                  width={43}
                />

                <Tooltip />

                <Area
                  type="monotone"
                  dataKey="response"
                  name="Temps moyen (ms)"
                  stroke="#2563eb"
                  strokeWidth={3}
                  fill="url(#responseGradient)"
                  connectNulls={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </ChartContent>
        </ChartCard>

        {/* Graphique 2 : Erreurs HTTP 5xx */}

        <ChartCard
          title="Évolution des erreurs HTTP 5xx"
          value={chartsLoading ? "..." : errorDisplay}
        >
          <ChartContent
            loading={chartsLoading}
            error={chartsError}
            data={chartData}
          >
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid
                  stroke="#e9edf4"
                  strokeDasharray="3 3"
                />

                <XAxis
                  dataKey="time"
                  tick={{ fontSize: 11 }}
                />

                <YAxis
                  tick={{ fontSize: 11 }}
                  width={35}
                />

                <Tooltip />

                <Bar
                  dataKey="errors"
                  name="Erreurs HTTP 5xx"
                  fill="#ef4444"
                  radius={[5, 5, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </ChartContent>
        </ChartCard>

        {/* Graphique 3 : Utilisateurs distincts */}

        <ChartCard
          title="Utilisateurs distincts par jour"
          value={chartsLoading ? "..." : usersDisplay}
        >
          <ChartContent
            loading={chartsLoading}
            error={chartsError}
            data={chartData}
          >
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient
                    id="usersGradient"
                    x1="0"
                    y1="0"
                    x2="0"
                    y2="1"
                  >
                    <stop
                      offset="0%"
                      stopColor="#16a34a"
                      stopOpacity={0.24}
                    />
                    <stop
                      offset="100%"
                      stopColor="#16a34a"
                      stopOpacity={0.02}
                    />
                  </linearGradient>
                </defs>

                <CartesianGrid
                  stroke="#e9edf4"
                  strokeDasharray="3 3"
                />

                <XAxis
                  dataKey="time"
                  tick={{ fontSize: 11 }}
                />

                <YAxis
                  tick={{ fontSize: 11 }}
                  width={35}
                />

                <Tooltip />

                <Area
                  type="monotone"
                  dataKey="users"
                  name="Utilisateurs distincts (estimés)"
                  stroke="#16a34a"
                  strokeWidth={3}
                  fill="url(#usersGradient)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </ChartContent>
        </ChartCard>

      </section>

      {/* ----------------------------------------------------
          4.5. SERVICES ET IMPORTS
      ---------------------------------------------------- */}

      <section className="dashboard-bottom-grid">

        {/* État des services : démonstration */}

        <div className="dashboard-card services-card">
          <div className="section-title">
            <Activity size={19} color="#2563eb" />
            <h3>État des services ELK</h3>
          </div>

          
<div className="services-list">
  {servicesLoading ? (
    <p>Vérification des services...</p>
  ) : servicesError ? (
    <p role="alert">{servicesError}</p>
  ) : services.length === 0 ? (
    <p>Aucun service disponible.</p>
  ) : (
    services.map((service) => (
      <div className="service-row" key={service.name}>
        <span title={service.detail}>
          {service.name}
        </span>

        <span
          className={`service-status service-${service.status}`}
          title={service.detail}
        >
          <span className="status-dot" />

          {service.status === "online"
            ? "En ligne"
            : service.status === "degraded"
              ? "Dégradé"
              : "Hors ligne"}
        </span>
      </div>
    ))
  )}
</div>

        </div>

        {/* Imports récents : données MongoDB */}

        <div className="dashboard-card imports-card">
          <div className="section-title">
            <FolderUp size={19} color="#2563eb" />
            <h3>Imports récents</h3>
          </div>

          <div className="table-scroll">
            <table className="imports-table">
              <thead>
                <tr>
                  <th>Fichier</th>
                  <th>Format</th>
                  <th>Logs attendus</th>
                  <th>Statut</th>
                </tr>
              </thead>

              <tbody>
                {importsLoading ? (
                  <tr>
                    <td colSpan={4}>
                      Chargement des imports...
                    </td>
                  </tr>
                ) : importsError ? (
                  <tr>
                    <td colSpan={4} role="alert">
                      {importsError}
                    </td>
                  </tr>
                ) : recentImports.length === 0 ? (
                  <tr>
                    <td colSpan={4}>
                      Aucun fichier importé.
                    </td>
                  </tr>
                ) : (
                  recentImports.map((item) => (
                    <tr key={item.upload_id}>
                      <td>{item.filename}</td>

                      <td>
                        {item.format?.toUpperCase() || "—"}
                      </td>

                      <td>{formatNumber(item.logs)}</td>

                      <td>
                        <span
                          className={
                            item.status === "indexed"
                              ? "import-status"
                              : "import-status pending"
                          }
                        >
                          {getImportStatus(item.status)}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>

            </table>
          </div>
        </div>

      </section>
    </div>
  );
}
