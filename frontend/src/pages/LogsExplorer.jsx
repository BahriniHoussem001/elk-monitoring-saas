
import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  Search,
  RefreshCw,
  Download,
  Eye,
  Filter,
  ChevronLeft,
  ChevronRight,
  AlertCircle,
} from "lucide-react";

import api from "../services/api";
import "./LogsExplorer.css";

const PAGE_SIZE = 10;

const INITIAL_FILTERS = {
  q: "",
  level: "",
  service: "",
  status_code: "",
  start_date: "",
  end_date: "",
};

function buildParams(filters, page = 1) {
  const params = {
    page,
    per_page: PAGE_SIZE,
  };

  if (filters.q.trim()) {
    params.q = filters.q.trim();
  }

  if (filters.level) {
    params.level = filters.level;
  }

  if (filters.service.trim()) {
    params.service = filters.service.trim();
  }

  if (filters.status_code !== "") {
    params.status_code = Number(filters.status_code);
  }

  if (filters.start_date) {
    params.start_date = new Date(
      filters.start_date
    ).toISOString();
  }

  if (filters.end_date) {
    params.end_date = new Date(
      filters.end_date
    ).toISOString();
  }

  return params;
}

function formatDate(value) {
  if (!value) return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function getErrorMessage(error) {
  const message = error.response?.data?.message;

  if (typeof message === "string") {
    return message;
  }

  if (error.response?.status === 422) {
    return "Les filtres saisis ne sont pas valides.";
  }

  if (error.response?.status >= 500) {
    return "Erreur du serveur. Vérifiez Flask et Elasticsearch.";
  }

  return "Impossible de récupérer les logs. Vérifiez la connexion au backend.";
}

function validateFilters(filters) {
  if (
    filters.status_code !== "" &&
    (!/^\d{3}$/.test(filters.status_code) ||
      Number(filters.status_code) < 100 ||
      Number(filters.status_code) > 599)
  ) {
    return "Le code HTTP doit être compris entre 100 et 599.";
  }

  if (
    filters.start_date &&
    filters.end_date &&
    new Date(filters.start_date) > new Date(filters.end_date)
  ) {
    return "La date de début doit précéder la date de fin.";
  }

  return null;
}
function toDateTimeLocal(value) {
  if (!value) return "";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";

  const pad = (number) => String(number).padStart(2, "0");

  return [
    date.getFullYear(),
    "-",
    pad(date.getMonth() + 1),
    "-",
    pad(date.getDate()),
    "T",
    pad(date.getHours()),
    ":",
    pad(date.getMinutes()),
  ].join("");
}

function getInitialFilters(replayFilters) {
  if (!replayFilters) {
    return { ...INITIAL_FILTERS };
  }

  return {
    q: replayFilters.q || "",
    level: replayFilters.level || "",
    service: replayFilters.service || "",
    status_code:
      replayFilters.status_code == null
        ? ""
        : String(replayFilters.status_code),
    start_date: toDateTimeLocal(replayFilters.start_date),
    end_date: toDateTimeLocal(replayFilters.end_date),
  };
}
export default function LogsExplorer() {
const location = useLocation();

const [filters, setFilters] = useState(() =>
  getInitialFilters(location.state?.replayFilters)
);

const [appliedFilters, setAppliedFilters] = useState(() =>
  getInitialFilters(location.state?.replayFilters)
);
  const [page, setPage] = useState(1);
  const [refreshKey, setRefreshKey] = useState(0);

  const [logs, setLogs] = useState([]);
  const [total, setTotal] = useState(0);

  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");

  const totalPages = Math.max(
    1,
    Math.ceil(total / PAGE_SIZE)
  );

  const loadLogs = useCallback(
    async (signal) => {
      setLoading(true);
      setError("");

      try {
        const response = await api.get("/logs/", {
          params: buildParams(appliedFilters, page),
          signal,
        });

        if (signal?.aborted) return;

        setLogs(response.data.results || []);
        setTotal(response.data.total || 0);
      } catch (err) {
        if (signal?.aborted) return;

        setError(getErrorMessage(err));
        setLogs([]);
        setTotal(0);
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [appliedFilters, page]
  );

  useEffect(() => {
    const controller = new AbortController();

    loadLogs(controller.signal);

    return () => controller.abort();
  }, [loadLogs, refreshKey]);

  function updateFilter(name, value) {
    setFilters((previous) => ({
      ...previous,
      [name]: value,
    }));
  }

  function handleSearch(event) {
    event.preventDefault();

    const validationError = validateFilters(filters);

    if (validationError) {
      setError(validationError);
      return;
    }

    setError("");
    setPage(1);
    setAppliedFilters({ ...filters });
  }

  function handleReset() {
    setFilters({ ...INITIAL_FILTERS });
    setAppliedFilters({ ...INITIAL_FILTERS });
    setPage(1);
    setError("");
    setRefreshKey((value) => value + 1);
  }

  async function handleExport() {
    const validationError = validateFilters(appliedFilters);

    if (validationError) {
      setError(validationError);
      return;
    }

    setExporting(true);
    setError("");

    try {
      const params = buildParams(appliedFilters);

      const response = await api.get("/logs/export", {
        params,
        responseType: "blob",
        timeout: 60000,
      });

      const blob = new Blob([response.data], {
        type: "text/csv;charset=utf-8",
      });

      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");

      link.href = url;
      link.download = "logs_export.csv";

      document.body.appendChild(link);
      link.click();
      link.remove();

      URL.revokeObjectURL(url);
    } catch (err) {
      let message = getErrorMessage(err);

      if (err.response?.data instanceof Blob) {
        try {
          const text = await err.response.data.text();
          const json = JSON.parse(text);

          if (typeof json.message === "string") {
            message = json.message;
          }
        } catch {
          // Conserver le message générique.
        }
      }

      setError(message);
    } finally {
      setExporting(false);
    }
  }

  const startItem =
    total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;

  const endItem = Math.min(page * PAGE_SIZE, total);

  return (
    <main className="logs-explorer">
      <header className="logs-page-header">
        <div>
          <h1>Explorateur de logs</h1>
          <p>
            Recherchez, filtrez et consultez les événements
            enregistrés dans Elasticsearch.
          </p>
        </div>

        <button
          type="button"
          className="logs-btn logs-btn-outline"
          onClick={handleExport}
          disabled={exporting || loading || total === 0}
        >
          <Download size={17} />
          {exporting ? "Exportation..." : "Exporter CSV"}
        </button>
      </header>

      <section className="logs-panel">
        <div className="logs-section-heading">
          <Filter size={20} />
          <h2>Recherche et filtres</h2>
        </div>

        <form onSubmit={handleSearch}>
          <div className="logs-filter-grid">
            <label className="logs-field logs-search-field">
              <span>Recherche par message</span>
              <div className="logs-input-icon">
                <Search size={18} />

                <input
                  type="search"
                  placeholder="Rechercher un message..."
                  value={filters.q}
                  onChange={(event) =>
                    updateFilter("q", event.target.value)
                  }
                />
              </div>
            </label>

            <label className="logs-field">
              <span>Niveau</span>

              <select
                value={filters.level}
                onChange={(event) =>
                  updateFilter("level", event.target.value)
                }
              >
                <option value="">Tous les niveaux</option>
                <option value="INFO">INFO</option>
                <option value="WARNING">WARNING</option>
                <option value="ERROR">ERROR</option>
                <option value="CRITICAL">CRITICAL</option>
              </select>
            </label>

            <label className="logs-field">
              <span>Service</span>

              <input
                type="text"
                placeholder="Ex. auth-service"
                value={filters.service}
                onChange={(event) =>
                  updateFilter("service", event.target.value)
                }
              />
            </label>

            <label className="logs-field">
              <span>Code HTTP</span>

              <input
                type="number"
                min="100"
                max="599"
                placeholder="Ex. 500"
                value={filters.status_code}
                onChange={(event) =>
                  updateFilter(
                    "status_code",
                    event.target.value
                  )
                }
              />
            </label>

            <label className="logs-field">
              <span>Date de début</span>

              <input
                type="datetime-local"
                value={filters.start_date}
                onChange={(event) =>
                  updateFilter(
                    "start_date",
                    event.target.value
                  )
                }
              />
            </label>

            <label className="logs-field">
              <span>Date de fin</span>

              <input
                type="datetime-local"
                value={filters.end_date}
                onChange={(event) =>
                  updateFilter(
                    "end_date",
                    event.target.value
                  )
                }
              />
            </label>
          </div>

          <div className="logs-filter-actions">
            <button
              type="button"
              className="logs-btn logs-btn-outline"
              onClick={handleReset}
            >
              Réinitialiser
            </button>

            <button
              type="submit"
              className="logs-btn logs-btn-primary"
            >
              <Search size={17} />
              Rechercher
            </button>
          </div>
        </form>
      </section>

      <section className="logs-panel">
        <div className="logs-results-heading">
          <div>
            <h2>Résultats de recherche</h2>
            <p>
              {loading
                ? "Chargement des événements..."
                : `${total.toLocaleString("fr-FR")} log(s) trouvé(s)`}
            </p>
          </div>

          <button
            type="button"
            className="logs-btn logs-btn-outline"
            onClick={() =>
              setRefreshKey((value) => value + 1)
            }
            disabled={loading}
          >
            <RefreshCw size={17} />
            Actualiser
          </button>
        </div>

        {error && (
          <div className="logs-error" role="alert">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        <div className="logs-table-wrapper">
          <table className="logs-table">
            <thead>
              <tr>
                <th>Date / Heure</th>
                <th>Niveau</th>
                <th>Service</th>
                <th>Endpoint</th>
                <th>HTTP</th>
                <th>Temps (ms)</th>
                <th>Message</th>
                <th>Action</th>
              </tr>
            </thead>

            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={8} className="logs-empty">
                    Chargement des logs...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="logs-empty">
                    Aucun log trouvé avec ces critères.
                  </td>
                </tr>
              ) : (
                logs.map((log, index) => {
                  const level = String(
                    log.level || "UNKNOWN"
                  ).toUpperCase();

                  return (
                    <tr key={`${log.id || "log"}-${index}`}>
                      <td className="logs-date-cell">
                        {formatDate(log["@timestamp"])}
                      </td>

                      <td>
                        <span
                          className={`logs-level logs-level-${level.toLowerCase()}`}
                        >
                          {level}
                        </span>
                      </td>

                      <td>{log.service || "—"}</td>
                      <td>{log.endpoint || "—"}</td>
                      <td>{log.status_code ?? "—"}</td>
                      <td>
                        {log.response_time_ms ?? "—"}
                      </td>

                      <td
                        className="logs-message-cell"
                        title={String(log.message || "")}
                      >
                        {log.message || "—"}
                      </td>

                      <td>
                        <Link
                          className="logs-details-link"
                          to={`/logs/${encodeURIComponent(
                            log.id
                          )}`}
                          state={{ log }}
                          title="Voir les détails"
                          aria-label="Voir les détails du log"
                        >
                          <Eye size={18} />
                        </Link>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <footer className="logs-pagination">
          <span>
            {startItem}–{endItem} sur {total} logs
          </span>

          <div className="logs-pagination-controls">
            <button
              type="button"
              aria-label="Page précédente"
              disabled={loading || page <= 1}
              onClick={() =>
                setPage((current) => current - 1)
              }
            >
              <ChevronLeft size={18} />
            </button>

            <span>
              Page {page} / {totalPages}
            </span>

            <button
              type="button"
              aria-label="Page suivante"
              disabled={loading || page >= totalPages}
              onClick={() =>
                setPage((current) => current + 1)
              }
            >
              <ChevronRight size={18} />
            </button>
          </div>
        </footer>
      </section>
    </main>
  );
}
