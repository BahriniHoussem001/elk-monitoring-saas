
import { useEffect, useState } from "react";

import {
  FolderUp,
  RefreshCw,
  ChevronLeft,
  ChevronRight,
  AlertCircle,
} from "lucide-react";

import { getUploadHistory } from "../services/api";

import "./UploadHistory.css";

const PAGE_SIZE = 5;

const STATUS_LABELS = {
  saved: "En attente",
  indexing: "Indexation en cours",
  indexed: "Indexé",
  count_mismatch: "Écart de comptage",
  unknown: "Inconnu",
};

function formatDate(value) {
  if (!value) return "—";

  const date = new Date(
    value.endsWith("Z") ? value : `${value}Z`
  );

  if (Number.isNaN(date.getTime())) return "—";

  return date.toLocaleString("fr-FR", {
    dateStyle: "short",
    timeStyle: "short",
    timeZone: "Africa/Tunis",
  });
}

function formatSize(bytes) {
  if (bytes == null) return "—";

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toLocaleString("fr-FR", {
      maximumFractionDigits: 1,
    })} Ko`;
  }

  return `${(bytes / (1024 * 1024)).toLocaleString(
    "fr-FR",
    { maximumFractionDigits: 2 }
  )} Mo`;
}

export default function UploadHistory({
  latestUploadId,
  latestUploadStatus,
  latestIndexedCount,
}) {
  const [page, setPage] = useState(1);

  const [statusFilter, setStatusFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sortOrder, setSortOrder] = useState("desc");

  const [refreshKey, setRefreshKey] = useState(0);

  const [history, setHistory] = useState({
    total: 0,
    total_pages: 0,
    results: [],
  });

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // ----------------------------------------------------------
  // Chargement de l'historique MongoDB
  // ----------------------------------------------------------

  useEffect(() => {
    let active = true;

    async function loadHistory() {
      setLoading(true);
      setError("");

      try {
        const data = await getUploadHistory({
          page,
          per_page: PAGE_SIZE,
          ...(statusFilter && { status: statusFilter }),
          ...(dateFrom && { date_from: dateFrom }),
          ...(dateTo && { date_to: dateTo }),
          sort_order: sortOrder,
        });

        if (active) {
          setHistory(data);
        }
      } catch (err) {
        if (active) {
          setError(
            err.response?.data?.message ||
            "Impossible de charger l'historique."
          );
        }
      } finally {
        if (active) {
          setLoading(false);
        }
      }
    }

    loadHistory();

    return () => {
      active = false;
    };
  }, [
  page,
  statusFilter,
  dateFrom,
  dateTo,
  sortOrder,
  refreshKey,
  latestUploadId,
  latestUploadStatus,
  latestIndexedCount,
]);

  // ----------------------------------------------------------
  // Filtres
  // ----------------------------------------------------------

  function resetFilters() {
    setPage(1);
    setStatusFilter("");
    setDateFrom("");
    setDateTo("");
    setSortOrder("desc");
  }

  const invalidDateRange =
    dateFrom && dateTo && dateFrom > dateTo;

  const totalPages = history.total_pages || 0;

  // ----------------------------------------------------------
  // Interface
  // ----------------------------------------------------------

  return (
    <section className="upload-history-card">

      <div className="upload-history-heading">
        <div className="upload-history-title">
          <FolderUp size={21} color="#2563eb" />

          <div>
            <h2>Historique des importations</h2>
            <p>
              Consultez les fichiers enregistrés dans MongoDB.
            </p>
          </div>
        </div>

        <button
          className="upload-history-refresh"
          type="button"
          onClick={() => setRefreshKey((key) => key + 1)}
          disabled={loading}
        >
          <RefreshCw size={16} />
          Actualiser
        </button>
      </div>

      {/* Filtres */}

      <div className="upload-history-filters">

        <label>
          Statut
          <select
            value={statusFilter}
            onChange={(event) => {
              setStatusFilter(event.target.value);
              setPage(1);
            }}
          >
            <option value="">Tous les statuts</option>
            <option value="indexed">Indexé</option>
            <option value="indexing">Indexation en cours</option>
            <option value="saved">En attente</option>
            <option value="count_mismatch">
              Écart de comptage
            </option>
            <option value="unknown">Inconnu</option>
          </select>
        </label>

        <label>
          Du (UTC)
          <input
            type="date"
            value={dateFrom}
            onChange={(event) => {
              setDateFrom(event.target.value);
              setPage(1);
            }}
          />
        </label>

        <label>
          Au (UTC)
          <input
            type="date"
            value={dateTo}
            onChange={(event) => {
              setDateTo(event.target.value);
              setPage(1);
            }}
          />
        </label>

        <label>
          Trier par date
          <select
            value={sortOrder}
            onChange={(event) => {
              setSortOrder(event.target.value);
              setPage(1);
            }}
          >
            <option value="desc">Plus récents</option>
            <option value="asc">Plus anciens</option>
          </select>
        </label>

        <button
          type="button"
          className="upload-history-reset"
          onClick={resetFilters}
        >
          Réinitialiser
        </button>
      </div>

      {invalidDateRange && (
        <p className="upload-history-error" role="alert">
          La date de début doit précéder la date de fin.
        </p>
      )}

      {error && (
        <p className="upload-history-error" role="alert">
          <AlertCircle size={16} />
          {error}
        </p>
      )}

      {/* Tableau */}

      <div className="upload-history-table-wrapper">
        <table className="upload-history-table">
          <thead>
            <tr>
              <th>Fichier</th>
              <th>Format</th>
              <th>Taille</th>
              <th>Date d'import</th>
              <th>Statut</th>
              <th>Logs indexés</th>
            </tr>
          </thead>

          <tbody>
            {loading ? (
              <tr>
                <td colSpan={6}>
                  Chargement des importations...
                </td>
              </tr>
            ) : history.results.length === 0 ? (
              <tr>
                <td colSpan={6}>
                  Aucun fichier trouvé.
                </td>
              </tr>
            ) : (
              history.results.map((item) => (
                <tr key={item.upload_id}>
                  <td
                    className="upload-history-filename"
                    title={item.filename}
                  >
                    {item.filename}
                  </td>

                  <td>
                    {item.format?.toUpperCase() || "—"}
                  </td>

                  <td>
                    {formatSize(item.size_bytes)}
                  </td>

                  <td>
                    {formatDate(item.created_at)}
                  </td>

                  <td>
                    <span
                      className={`upload-history-status status-${item.status}`}
                    >
                      <span className="upload-history-dot" />
                      {STATUS_LABELS[item.status] ||
                        item.status}
                    </span>
                  </td>

                  <td>
                    {item.indexed_count ?? 0}
                    {" / "}
                    {item.expected_count ?? "—"}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}

      <div className="upload-history-footer">
        <span>
          {history.total} fichier(s) trouvé(s)
        </span>

        <div className="upload-history-pagination">
          <button
            type="button"
            disabled={page <= 1 || loading}
            onClick={() => setPage((p) => p - 1)}
            aria-label="Page précédente"
          >
            <ChevronLeft size={17} />
          </button>

          <span>
            Page {page} / {Math.max(1, totalPages)}
          </span>

          <button
            type="button"
            disabled={page >= totalPages || loading}
            onClick={() => setPage((p) => p + 1)}
            aria-label="Page suivante"
          >
            <ChevronRight size={17} />
          </button>
        </div>
      </div>

    </section>
  );
}
