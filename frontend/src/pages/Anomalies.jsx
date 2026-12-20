
import { useCallback, useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "";

export default function Anomalies() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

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
          result.error || "Erreur lors de l'analyse ML."
        );
      }

      setData(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnomalies();
  }, [loadAnomalies]);

  const anomalies = [...(data?.anomalies || [])].sort(
    (a, b) => b.anomaly_score - a.anomaly_score
  );

  const cardStyle = {
    padding: "20px",
    border: "1px solid #e2e8f0",
    borderRadius: "12px",
    background: "#fff",
  };

  const cellStyle = {
    padding: "12px",
    textAlign: "left",
    borderBottom: "1px solid #e2e8f0",
  };

  return (
    <div style={{ padding: "24px", maxWidth: "1300px" }}>
      <header
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "16px",
          flexWrap: "wrap",
          marginBottom: "24px",
        }}
      >
        <div>
          <h1>Détection d'anomalies ML</h1>
          <p>
            Analyse des temps de réponse avec Isolation Forest.
          </p>
        </div>

        <button
          type="button"
          onClick={loadAnomalies}
          disabled={loading}
        >
          {loading ? "Analyse en cours..." : "Actualiser"}
        </button>
      </header>

      {error && (
        <p role="alert" style={{ color: "#dc2626" }}>
          {error}
        </p>
      )}

      {data && (
        <>
          <div
            style={{
              display: "grid",
              gridTemplateColumns:
                "repeat(auto-fit, minmax(190px, 1fr))",
              gap: "16px",
              marginBottom: "24px",
            }}
          >
            <div style={cardStyle}>
              <p>Logs analysés</p>
              <h2>{data.total_analyzed}</h2>
            </div>

            <div style={cardStyle}>
              <p>Anomalies détectées</p>
              <h2>{data.anomaly_count}</h2>
            </div>

            <div style={cardStyle}>
              <p>Latence médiane</p>
              <h2>
                {data.median_response_time_ms} ms
              </h2>
            </div>
          </div>

          <section style={cardStyle}>
            <h2>Anomalies détectées</h2>
            <p>
              Modèle : {data.model} — Source : {data.source}
            </p>

            {anomalies.length === 0 ? (
              <p>Aucune anomalie détectée.</p>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table
                  style={{
                    width: "100%",
                    borderCollapse: "collapse",
                  }}
                >
                  <thead>
                    <tr>
                      <th style={cellStyle}>Service</th>
                      <th style={cellStyle}>Date</th>
                      <th style={cellStyle}>Latence</th>
                      <th style={cellStyle}>Score ML</th>
                      <th style={cellStyle}>Message</th>
                    </tr>
                  </thead>

                  <tbody>
                    {anomalies.map((item) => (
                      <tr
                        key={`${item.index_name}-${item.document_id}`}
                      >
                        <td style={cellStyle}>
                          {item.service || "Inconnu"}
                        </td>

                        <td style={cellStyle}>
                          {item.timestamp
                            ? new Date(
                                item.timestamp
                              ).toLocaleString("fr-FR")
                            : "-"}
                        </td>

                        <td style={cellStyle}>
                          {item.response_time_ms} ms
                        </td>

                        <td style={cellStyle}>
                          {item.anomaly_score.toFixed(4)}
                        </td>

                        <td style={cellStyle}>
                          {item.message || "-"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <p style={{ marginTop: "16px", fontSize: "13px" }}>
        Une anomalie ML indique une valeur inhabituelle,
        pas nécessairement une erreur applicative.
      </p>
    </div>
  );
}
