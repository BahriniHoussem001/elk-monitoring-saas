
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertCircle,
  Clock3,
  Database,
  Info,
  RefreshCw,
} from "lucide-react";
import "./Anomalies.css";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

const formatNumber = (value, decimals = 0) =>
  new Intl.NumberFormat("fr-FR", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Number(value) || 0);

function formatDate(value) {
  if (!value) return "—";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";

  return date.toLocaleString("fr-FR");
}

export default function Anomalies() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [serviceFilter, setServiceFilter] = useState("all");
  const [lastUpdated, setLastUpdated] = useState(null);

  const loadAnomalies = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      const response = await fetch(
        `${API_BASE}/api/anomalies?limit=500`
      );

      const result = await response.json();

      if (!response.ok) {
        throw new Error(
          result.error || "Impossible de récupérer les anomalies."
        );
      }

      setData(result);
      setLastUpdated(new Date());
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  const anomalies = useMemo(
    () =>
      [...(data?.anomalies ?? [])].sort(
        (a, b) => Number(b.anomaly_score) - Number(a.anomaly_score)
      ),
    [data]
  );

  const services = useMemo(() => {
    const counts = {};

    anomalies.forEach((item) => {
      const name = item.service || "Non renseigné";
      counts[name] = (counts[name] || 0) + 1;
    });

    return Object.entries(counts)
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count);
  }, [anomalies]);

  const filteredAnomalies =
    serviceFilter === "all"
      ? anomalies
      : anomalies.filter(
          (item) =>
            (item.service || "Non renseigné") === serviceFilter
        );

  const maxCount = Math.max(1, ...services.map((s) => s.count));
  const maxScore = Math.max(
    0.0001,
    ...anomalies.map((item) => Number(item.anomaly_score) || 0)
  );

  const anomalyRate = data?.total_analyzed
    ? (data.anomaly_count / data.total_analyzed) * 100
    : 0;

  return (
    <div className="anomaly-page">
      <header className="anomaly-header">
        <div>
          <div className="anomaly-eyebrow">
            <span className="anomaly-eyebrow-dot" />
            ELK MONITORING SAAS
          </div>

          <h1>Analyse des anomalies</h1>

          <p className="anomaly-subtitle">
            Identification des comportements atypiques dans les
            temps de réponse de vos services.
          </p>
        </div>

        <button
          className="anomaly-refresh"
          type="button"
          onClick={loadAnomalies}
          disabled={loading}
        >
          <RefreshCw
            size={16}
            className={loading ? "anomaly-spinning" : ""}
          />
          {loading ? "Analyse en cours..." : "Actualiser l'analyse"}
        </button>
      </header>

      {error && (
        <div className="anomaly-error" role="alert">
          <AlertCircle size={19} />
          <span>{error}</span>
        </div>
      )}

      {loading && !data && (
        <div className="anomaly-loading">
          <RefreshCw size={22} className="anomaly-spinning" />
          Analyse des journaux Elasticsearch...
        </div>
      )}

      {data && (
        <>
          <div className="anomaly-context">
            <span className="anomaly-model-badge">
              <Activity size={15} />
              Isolation Forest
            </span>
            <span>Source : {data.source}</span>
            {lastUpdated && (
              <span>
                Dernière analyse :{" "}
                {lastUpdated.toLocaleTimeString("fr-FR", {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </span>
            )}
          </div>

          <section className="anomaly-kpi-grid">
            <article className="anomaly-kpi">
              <div className="anomaly-kpi-top">
                <span>Journaux analysés</span>
                <div className="anomaly-kpi-icon anomaly-icon-blue">
                  <Database size={19} />
                </div>
              </div>
              <strong>{formatNumber(data.total_analyzed)}</strong>
              <p>Échantillon des logs les plus récents</p>
            </article>

            <article className="anomaly-kpi">
              <div className="anomaly-kpi-top">
                <span>Observations atypiques</span>
                <div className="anomaly-kpi-icon anomaly-icon-amber">
                  <Activity size={19} />
                </div>
              </div>
              <strong>{formatNumber(data.anomaly_count)}</strong>
              <p>
                {formatNumber(anomalyRate, 1)} % des journaux analysés
              </p>
            </article>

            <article className="anomaly-kpi">
              <div className="anomaly-kpi-top">
                <span>Temps de réponse médian</span>
                <div className="anomaly-kpi-icon anomaly-icon-violet">
                  <Clock3 size={19} />
                </div>
              </div>
              <strong>
                {formatNumber(data.median_response_time_ms, 2)}
                <small> ms</small>
              </strong>
              <p>Valeur centrale de l'échantillon</p>
            </article>
          </section>

          <div className="anomaly-insights">
            <section className="anomaly-panel anomaly-services">
              <div className="anomaly-section-heading">
                <div>
                  <h2>Services les plus concernés</h2>
                  <p>Répartition des observations atypiques</p>
                </div>
              </div>

              {services.length === 0 ? (
                <p className="anomaly-empty-small">
                  Aucune anomalie détectée.
                </p>
              ) : (
                <div className="anomaly-service-list">
                  {services.slice(0, 5).map((service) => (
                    <div
                      className="anomaly-service-row"
                      key={service.name}
                    >
                      <div className="anomaly-service-label">
                        <span>{service.name}</span>
                        <strong>{service.count}</strong>
                      </div>
                      <div className="anomaly-progress">
                        <span
                          style={{
                            width: `${
                              (service.count / maxCount) * 100
                            }%`,
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="anomaly-panel anomaly-explanation">
              <div className="anomaly-section-heading">
                <div>
                  <h2>Comprendre les résultats</h2>
                  <p>Méthode d'analyse</p>
                </div>
                <Info size={20} />
              </div>

              <div className="anomaly-method">
                <span className="anomaly-method-tag">
                  Détection non supervisée
                </span>
                <p>
                  Isolation Forest identifie les temps de réponse
                  statistiquement inhabituels dans les données
                  analysées, sans utiliser de seuil fixe.
                </p>
                <p>
                  Le score mesure l'écart statistique. Il ne
                  représente ni une probabilité d'erreur ni
                  une gravité métier.
                </p>
              </div>
            </section>
          </div>

          <section className="anomaly-panel anomaly-results">
            <div className="anomaly-results-header">
              <div>
                <h2>Observations détectées</h2>
                <p>
                  Détail des journaux signalés par le modèle
                </p>
              </div>

              <div className="anomaly-results-tools">
                <span className="anomaly-result-count">
                  {filteredAnomalies.length} résultat(s)
                </span>

                <select
                  className="anomaly-select"
                  aria-label="Filtrer par service"
                  value={serviceFilter}
                  onChange={(event) =>
                    setServiceFilter(event.target.value)
                  }
                >
                  <option value="all">Tous les services</option>
                  {services.map((service) => (
                    <option key={service.name} value={service.name}>
                      {service.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {filteredAnomalies.length === 0 ? (
              <div className="anomaly-empty">
                <Activity size={28} />
                <strong>Aucune observation à afficher</strong>
                <p>
                  Aucune anomalie ne correspond au filtre sélectionné.
                </p>
              </div>
            ) : (
              <div className="anomaly-table-wrapper">
                <table className="anomaly-table">
                  <thead>
                    <tr>
                      <th>Service</th>
                      <th>Date et heure</th>
                      <th>Temps de réponse</th>
                      <th>Score d'anomalie</th>
                      <th>Message du journal</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredAnomalies.map((item, index) => (
                      <tr
                        key={`${item.index_name}-${item.document_id}-${index}`}
                      >
                        <td>
                          <span className="anomaly-service-name">
                            {item.service || "Non renseigné"}
                          </span>
                        </td>

                        <td className="anomaly-date">
                          {formatDate(item.timestamp)}
                        </td>

                        <td>
                          <strong className="anomaly-latency">
                            {formatNumber(item.response_time_ms, 2)}
                            <span> ms</span>
                          </strong>
                        </td>

                        <td>
                          <div className="anomaly-score">
                            <span>
                              {formatNumber(item.anomaly_score, 4)}
                            </span>
                            <div className="anomaly-score-track">
                              <span
                                style={{
                                  width: `${
                                    (Number(item.anomaly_score) /
                                      maxScore) *
                                    100
                                  }%`,
                                }}
                              />
                            </div>
                          </div>
                        </td>

                        <td>
                          <span
                            className="anomaly-message"
                            title={item.message || ""}
                          >
                            {item.message || "—"}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="anomaly-table-footer">
              Les résultats sont classés par score d'anomalie
              décroissant.
            </div>
          </section>
        </>
      )}
    </div>
  );
}
