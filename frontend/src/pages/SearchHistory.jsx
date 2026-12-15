
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  History,
  RefreshCw,
  Search,
  RotateCcw,
  CalendarDays,
  Filter,
  AlertCircle,
  Database,
} from "lucide-react";

import api from "../services/api";
import "./SearchHistory.css";

function formatDate(value) {
  if (!value) return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return String(value);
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

function formatFilterDate(value) {
  if (!value) return null;
  return formatDate(value);
}

function getActiveFilters(filters = {}) {
  const items = [];

  if (filters.q) {
    items.push({
      label: "Recherche",
      value: filters.q,
    });
  }

  if (filters.level) {
    items.push({
      label: "Niveau",
      value: filters.level,
    });
  }

  if (filters.service) {
    items.push({
      label: "Service",
      value: filters.service,
    });
  }

  if (
    filters.status_code !== null &&
    filters.status_code !== undefined &&
    filters.status_code !== ""
  ) {
    items.push({
      label: "HTTP",
      value: filters.status_code,
    });
  }

  if (filters.start_date) {
    items.push({
      label: "Du",
      value: formatFilterDate(filters.start_date),
    });
  }

  if (filters.end_date) {
    items.push({
      label: "Au",
      value: formatFilterDate(filters.end_date),
    });
  }

  return items;
}

function getErrorMessage(error) {
  const message = error.response?.data?.message;

  if (typeof message === "string") {
    return message;
  }

  return "Impossible de charger l'historique des recherches. Vérifiez Flask et MongoDB.";
}

export default function SearchHistory() {
  const navigate = useNavigate();

  const [items, setItems] = useState([]);
  const [limit, setLimit] = useState(20);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  const loadHistory = useCallback(
    async (signal) => {
      setLoading(true);
      setError("");

      try {
        const response = await api.get("/logs/history", {
          params: { limit },
          signal,
        });

        if (signal?.aborted) return;

        setItems(response.data.results || []);
      } catch (err) {
        if (signal?.aborted) return;

        setError(getErrorMessage(err));
        setItems([]);
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [limit]
  );

  useEffect(() => {
    const controller = new AbortController();

    loadHistory(controller.signal);

    return () => controller.abort();
  }, [loadHistory, refreshKey]);

  function handleReplay(item) {
    navigate("/logs", {
      state: {
        replayFilters: item.filters || {},
        replayKey: Date.now(),
      },
    });
  }

  return (
    <main className="search-history-page">
      <header className="search-history-header">
        <div>
          <div className="search-history-title">
            <History size={28} />
            <h1>Historique des recherches</h1>
          </div>

          <p>
            Retrouvez les recherches effectuées et
            enregistrées dans MongoDB.
          </p>
        </div>

        <button
          type="button"
          className="search-history-button"
          onClick={() => setRefreshKey((value) => value + 1)}
          disabled={loading}
        >
          <RefreshCw size={17} />
          Actualiser
        </button>
      </header>

      <section className="search-history-panel">
        <div className="search-history-panel-heading">
          <div>
            <h2>Recherches enregistrées</h2>
            <p>
              {loading
                ? "Chargement..."
                : `${items.length} recherche(s) affichée(s)`}
            </p>
          </div>

          <label className="search-history-limit">
            <span>Afficher</span>
            <select
              value={limit}
              onChange={(event) =>
                setLimit(Number(event.target.value))
              }
            >
              <option value={10}>10 recherches</option>
              <option value={20}>20 recherches</option>
              <option value={50}>50 recherches</option>
              <option value={100}>100 recherches</option>
            </select>
          </label>
        </div>

        {error && (
          <div className="search-history-error" role="alert">
            <AlertCircle size={18} />
            {error}
          </div>
        )}

        {loading ? (
          <div className="search-history-empty">
            <RefreshCw size={28} className="search-history-spinner" />
            <p>Chargement de l'historique...</p>
          </div>
        ) : items.length === 0 ? (
          <div className="search-history-empty">
            <Database size={38} />
            <h3>Aucune recherche enregistrée</h3>
            <p>
              Effectuez une recherche dans Logs Explorer pour
              la retrouver ici.
            </p>

            <button
              type="button"
              className="search-history-primary"
              onClick={() => navigate("/logs")}
            >
              <Search size={17} />
              Ouvrir Logs Explorer
            </button>
          </div>
        ) : (
          <div className="search-history-table-wrapper">
            <table className="search-history-table">
              <thead>
                <tr>
                  <th>Date de recherche</th>
                  <th>Critères utilisés</th>
                  <th>Résultats</th>
                  <th>Action</th>
                </tr>
              </thead>

              <tbody>
                {items.map((item, index) => {
                  const filters = getActiveFilters(
                    item.filters || {}
                  );

                  return (
                    <tr
                      key={`${item.created_at || "date"}-${index}`}
                    >
                      <td className="search-history-date">
                        <CalendarDays size={16} />
                        {formatDate(item.created_at)}
                      </td>

                      <td>
                        {filters.length === 0 ? (
                          <span className="search-history-all">
                            <Filter size={14} />
                            Tous les logs
                          </span>
                        ) : (
                          <div className="search-history-filters">
                            {filters.map((filter, filterIndex) => (
                              <span
                                className="search-history-filter"
                                key={`${filter.label}-${filterIndex}`}
                                title={`${filter.label} : ${filter.value}`}
                              >
                                <strong>{filter.label} :</strong>
                                {" "}
                                {filter.value}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>

                      <td>
                        <span className="search-history-count">
                          {Number(
                            item.total_results || 0
                          ).toLocaleString("fr-FR")}
                        </span>
                      </td>

                      <td>
                        <button
                          type="button"
                          className="search-history-replay"
                          onClick={() => handleReplay(item)}
                          title="Relancer cette recherche"
                        >
                          <RotateCcw size={16} />
                          <span>Relancer</span>
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}
