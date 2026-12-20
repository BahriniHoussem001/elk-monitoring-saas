
export default function KibanaDashboard() {

const dashboardUrl =
  "http://localhost:5602/app/dashboards#/view/934b720d-b02e-4932-bef7-48223af3f156?embed=true&_g=%28%29&show-query-input=true&show-time-filter=true";


  return (
    <div style={{ padding: "32px", width: "100%" }}>
      <header style={{ marginBottom: "24px" }}>
        <h1 style={{ marginBottom: "10px" }}>
          Tableau de bord des logs
        </h1>
        <p style={{ color: "#64748b" }}>
          Visualisation et analyse interactive des journaux
          avec Kibana et Elasticsearch.
        </p>
      </header>

      {!dashboardUrl ? (
        <div
          style={{
            padding: "24px",
            background: "#fff",
            borderRadius: "12px",
            border: "1px solid #e2e8f0",
          }}
        >

        </div>
      ) : (
        <div
          style={{
            background: "#fff",
            border: "1px solid #e2e8f0",
            borderRadius: "12px",
            overflow: "hidden",
          }}
        >
          <iframe
            src={dashboardUrl}
            title="Analyse des logs Kibana"
            width="100%"
            height="800"
            loading="lazy"
            style={{ border: "none", display: "block" }}
          />
        </div>
      )}
    </div>
  );
}
