import { useCallback, useEffect, useState } from "react";
import "./Alerts.css";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL ?? "";

const INITIAL_FORM = {
  name: "",
  description: "",
  rule_type: "response_time",
  threshold: "3000",
  pattern: "",
  window_minutes: "5",
  severity: "high",
  service: "",
  enabled: true,
  cooldown_minutes: "15",
  query: '{\n  "match": {\n    "message": "ConnectionError"\n  }\n}',
};

const SEVERITIES = {
  low: "Faible",
  medium: "Moyenne",
  high: "Haute",
  critical: "Critique",
};

const STATES = {
  active: "Active",
  acknowledged: "Prise en charge",
  snoozed: "Suspendue",
  resolved: "RÃ©solue",
};

async function api(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options.headers,
    },
  });

  const body = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      body.error ||
      body.message ||
      `Erreur HTTP ${response.status}`
    );
  }

  return body;
}

function formatDate(value) {
  if (!value) return "â€”";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : date.toLocaleString("fr-FR");
}

function Severity({ value }) {
  return (
    <span className={`alert-severity alert-severity--${value}`}>
      {SEVERITIES[value] || value}
    </span>
  );
}

export default function Alerts() {
  const [rules, setRules] = useState([]);
  const [events, setEvents] = useState([]);

  const [form, setForm] = useState(INITIAL_FORM);
  const [editingId, setEditingId] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [testResults, setTestResults] = useState({});
  const [activeTab, setActiveTab] = useState("events");
  const [statusFilter, setStatusFilter] = useState("all");


  const refresh = useCallback(async () => {
    const [ruleData, eventData, statisticsData] = await Promise.all([
      api("/api/alerts/rules"),
      api("/api/alerts/events"),
      api("/api/alerts/statistics"),
    ]);

    setRules(ruleData.rules || []);
    setEvents(eventData.events || []);
    setStatistics(statisticsData);
  }, []);



  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        await refresh();
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => { cancelled = true; };
  }, [refresh]);

  function notify(text) {
    setMessage(text);
    setError("");
  }

  async function run(action, successMessage) {
    setBusy(true);
    setError("");
    setMessage("");

    try {
      await action();
      await refresh();

      if (successMessage) notify(successMessage);
      return true;
    } catch (err) {
      setError(err.message);
      return false;
    } finally {
      setBusy(false);
    }
  }

  function updateForm(field, value) {
    setForm(previous => ({ ...previous, [field]: value }));
  }

  function resetForm() {
    setEditingId(null);
    setForm(INITIAL_FORM);
  }

  function startEdit(rule) {
    setEditingId(rule.id);
    setForm({
      name: rule.name,
      description: rule.description || "",
      rule_type: rule.rule_type,
      threshold: String(rule.threshold),
      query: JSON.stringify(rule.query || { match_all: {} }, null, 2),
      pattern: rule.pattern || "",
      window_minutes: String(rule.window_minutes),
      severity: rule.severity,
      service: rule.service || "",
      enabled: rule.enabled,
      cooldown_minutes: String(rule.cooldown_minutes),
    });
    setActiveTab("rules");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function submitRule(event) {
    event.preventDefault();

    const payload = {
      ...form,
      name: form.name.trim(),
      description: form.description.trim(),
      service: form.service.trim(),
      threshold: Number(form.threshold),
      window_minutes: Number(form.window_minutes),
      cooldown_minutes: Number(form.cooldown_minutes),
    };

    const successful = await run(
      () => api(
        editingId
          ? `/api/alerts/rules/${editingId}`
          : "/api/alerts/rules",
        {
          method: editingId ? "PATCH" : "POST",
          body: JSON.stringify(payload),
        }
      ),
      editingId ? "RÃ¨gle modifiÃ©e." : "RÃ¨gle crÃ©Ã©e."
    );

    if (successful) resetForm();
  }

  async function toggleRule(rule) {
    await run(
      () => api(`/api/alerts/rules/${rule.id}`, {
        method: "PATCH",
        body: JSON.stringify({ enabled: !rule.enabled }),
      }),
      rule.enabled ? "RÃ¨gle dÃ©sactivÃ©e." : "RÃ¨gle activÃ©e."
    );
  }

  async function deleteRule(rule) {
    if (!window.confirm(`Supprimer la rÃ¨gle Â« ${rule.name} Â» ?`)) {
      return;
    }

    await run(
      () => api(`/api/alerts/rules/${rule.id}`, {
        method: "DELETE",
      }),
      "RÃ¨gle supprimÃ©e."
    );

    if (editingId === rule.id) resetForm();
  }

  async function testRule(rule) {
    setBusy(true);
    setError("");
    setMessage("");

    try {
      const result = await api(
        `/api/alerts/rules/${rule.id}/test`,
        { method: "POST" }
      );

      setTestResults(previous => ({
        ...previous,
        [rule.id]: result,
      }));

      notify(
        result.triggered
          ? `Test positif : ${result.matched_logs} log(s) correspondant(s). Aucun incident crÃ©Ã©.`
          : "Test nÃ©gatif : aucune condition de dÃ©clenchement dÃ©tectÃ©e."
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleIncident(id, action) {
    await run(
      () => api(
        `/api/alerts/events/${id}/${action}`,
        { method: "POST" }
      ),
      action === "acknowledge"
        ? "Incident pris en charge."
        : "Incident rÃ©solu."
    );
  }


  async function handleSnooze(id) {
    const answer = window.prompt(
      "Suspendre pendant combien de minutes ? (5, 15 ou 60)",
      "15"
    );

    if (answer === null) return;

    const minutes = Number(answer);

    if (![5, 15, 60].includes(minutes)) {
      setError("Choisissez 5, 15 ou 60 minutes.");
      return;
    }

    await run(
      () => api(`/api/alerts/events/${id}/snooze`, {
        method: "POST",
        body: JSON.stringify({ minutes }),
      }),
      `Incident suspendu pendant ${minutes} minutes.`
    );
  }

  async function addComment(id) {
    const comment = window.prompt("Commentaire de suivi :");
    if (!comment || !comment.trim()) return;

    await run(
      () => api(`/api/alerts/events/${id}/comments`, {
        method: "POST",
        body: JSON.stringify({ comment: comment.trim() }),
      }),
      "Commentaire enregistrÃ©."
    );
  }

  const activeCount = events.filter(
    event => event.status === "active"
  ).length;

  const acknowledgedCount = events.filter(
    event => event.status === "acknowledged"
  ).length;

  const filteredEvents = events.filter(
    event => statusFilter === "all" || event.status === statusFilter
  );

  return (
    <div className="alerts-page">
      <header className="alerts-heading">
        <div>
          <p className="alerts-eyebrow">ELK MONITORING SAAS</p>
          <h1>Centre d'alertes</h1>
          <p>
            Surveillez les incidents dÃ©tectÃ©s dans Elasticsearch
            et configurez vos rÃ¨gles de surveillance.
          </p>
        </div>
        <button
          type="button"
          className="alerts-btn alerts-btn--outline"
          disabled={busy}
          onClick={() => run(refresh, "DonnÃ©es actualisÃ©es.")}
        >
          Actualiser
        </button>
      </header>

      {error && (
        <div className="alerts-message alerts-message--error" role="alert">
          {error}
        </div>
      )}

      {message && (
        <div className="alerts-message alerts-message--success" role="status">
          {message}
        </div>
      )}

      <div className="alerts-stats">
        <div className="alerts-stat">
          <span>Incidents actifs</span>
          <strong>{activeCount}</strong>
        </div>
        <div className="alerts-stat">
          <span>Pris en charge</span>
          <strong>{acknowledgedCount}</strong>
        </div>
        <div className="alerts-stat">
          <span>RÃ¨gles activÃ©es</span>
          <strong>{rules.filter(rule => rule.enabled).length}</strong>
        </div>
        <div className="alerts-stat">
          <span>Historique des incidents</span>
          <strong>{events.length}</strong>
        </div>
      </div>

{statistics && (
  <section className="alerts-panel">
    <div className="alerts-panel-head">
      <div>
        <h2>Statistiques des alertes</h2>
        <p>Analyse des incidents et temps de résolution.</p>
      </div>
    </div>

    <div className="alerts-stats">
      <div className="alerts-stat">
        <span>Total des alertes</span>
        <strong>{statistics.total_alerts}</strong>
      </div>

      <div className="alerts-stat">
        <span>Incidents résolus</span>
        <strong>{statistics.resolved_alerts}</strong>
      </div>

      <div className="alerts-stat">
        <span>MTTR — Temps moyen de résolution</span>
        <strong>
          {statistics.mttr_minutes == null
            ? "—"
            : `${statistics.mttr_minutes.toFixed(1)} min`}
        </strong>
        <small>
          {statistics.mttr_sample_size} incident(s) mesuré(s)
        </small>
      </div>
    </div>

    <div
      style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
        gap: "1rem",
      }}
    >
      <div>
        <h3>Alertes par jour — 7 derniers jours</h3>
        <div className="alerts-table-scroll">
          <table className="alerts-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Nombre d'alertes</th>
              </tr>
            </thead>
            <tbody>
              {statistics.alerts_per_day.map(day => (
                <tr key={day.date}>
                  <td>{day.date}</td>
                  <td>{day.count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <h3>Top 10 des règles les plus fréquentes</h3>
        {statistics.top_rules.length === 0 ? (
          <p className="alerts-empty">
            Aucune alerte enregistrée.
          </p>
        ) : (
          <div className="alerts-table-scroll">
            <table className="alerts-table">
              <thead>
                <tr>
                  <th>Règle</th>
                  <th>Occurrences</th>
                </tr>
              </thead>
              <tbody>
                {statistics.top_rules.map(rule => (
                  <tr key={rule.name}>
                    <td>{rule.name}</td>
                    <td>{rule.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  </section>
)}


      <div className="alerts-tabs" role="tablist">
        <button
          type="button"
          className={activeTab === "events" ? "is-active" : ""}
          onClick={() => setActiveTab("events")}
        >
          Incidents
        </button>
        <button
          type="button"
          className={activeTab === "rules" ? "is-active" : ""}
          onClick={() => setActiveTab("rules")}
        >
          RÃ¨gles de surveillance
        </button>
      </div>

      {loading ? (
        <p className="alerts-empty">Chargement des alertes...</p>
      ) : activeTab === "events" ? (
        <section className="alerts-panel">
          <div className="alerts-panel-head">
            <div>
              <h2>Historique des incidents</h2>
              <p>Les 100 incidents les plus rÃ©cents.</p>
            </div>
            <select
              value={statusFilter}
              onChange={event => setStatusFilter(event.target.value)}
              aria-label="Filtrer les incidents par statut"
            >
              <option value="all">Tous les statuts</option>
              <option value="active">Actifs</option>
              <option value="acknowledged">Pris en charge</option>
              <option value="snoozed">Suspendus</option>
              <option value="resolved">RÃ©solus</option>
            </select>
          </div>

          {filteredEvents.length === 0 ? (
            <p className="alerts-empty">
              Aucun incident pour ce filtre.
            </p>
          ) : (
            <div className="alerts-table-scroll">
              <table className="alerts-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>RÃ¨gle</th>
                    <th>GravitÃ©</th>
                    <th>Logs</th>
                    <th>Statut</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredEvents.map(item => (
                    <tr key={item.id}>
                      <td>{formatDate(item.created_at)}</td>
                      <td>{item.rule_name}</td>
                      <td><Severity value={item.severity} /></td>
                      <td>{item.matched_logs}</td>
                      <td>
                        <span className={`alerts-status alerts-status--${item.status}`}>
                          {STATES[item.status] || item.status}
                        </span>
                      </td>
                      <td>
                        <div className="alerts-actions">
                          {item.status === "active" && (
                            <button
                              disabled={busy}
                              onClick={() => handleIncident(item.id, "acknowledge")}
                            >
                              Acquitter
                            </button>
                          )}
                          {["active", "acknowledged"].includes(item.status) && (
                            <button
                              disabled={busy}
                              onClick={() => handleSnooze(item.id)}
                            >
                              Suspendre
                            </button>
                          )}
                          {["active", "acknowledged", "snoozed"].includes(item.status) && (
                            <button
                              disabled={busy}
                              onClick={() => handleIncident(item.id, "resolve")}
                            >
                              R?soudre
                            </button>
                          )}
                          <button
                            disabled={busy}
                            onClick={() => addComment(item.id)}
                          >
                            Commenter
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : (
        <div className="alerts-rules-layout">
          <section className="alerts-panel">
            <div className="alerts-panel-head">
              <div>
                <h2>{editingId ? "Modifier la rÃ¨gle" : "Nouvelle rÃ¨gle"}</h2>
                <p>DÃ©finissez les conditions Ã  surveiller.</p>
              </div>
            </div>

            <form className="alerts-form" onSubmit={submitRule}>
              <label>
                Nom de la rÃ¨gle
                <input
                  required
                  maxLength={120}
                  value={form.name}
                  onChange={event => updateForm("name", event.target.value)}
                  placeholder="Ex. Latence API supÃ©rieure Ã  3 secondes"
                />
              </label>

              <label>
                Description
                <textarea
                  rows={2}
                  maxLength={1000}
                  value={form.description}
                  onChange={event => updateForm("description", event.target.value)}
                  placeholder="Description facultative"
                />
              </label>

              <label>
                Type de condition
                <select
                  value={form.rule_type}
                  onChange={event => updateForm(
                    "rule_type",
                    event.target.value
                  )}
                >
                  <option value="response_time">Temps de rÃ©ponse</option>
                  <option value="error_count">Nombre d'erreurs</option>
                  <option value="regex">Motif Regex</option>
                  <option value="silence">Absence de logs</option>
                  <option value="custom_query">RequÃªte Elasticsearch (JSON)</option>
                </select>
              </label>

              {form.rule_type === "regex" && (
                <label>
                  Motif Regex (syntaxe Lucene)
                  <input
                    required
                    maxLength={120}
                    value={form.pattern}
                    onChange={event =>
                      updateForm("pattern", event.target.value)
                    }
                    placeholder="Timeout|ConnectionError"
                  />
                </label>
              )}
              {form.rule_type === "custom_query" && (
  <label>
    RequÃªte Elasticsearch (Query DSL)
    <textarea
      required
      rows={8}
      spellCheck={false}
      value={form.query}
      onChange={(event) =>
        updateForm("query", event.target.value)
      }
      placeholder='{"match": {"message": "ConnectionError"}}'
      style={{
        width: "100%",
        minHeight: "160px",
        fontFamily: "monospace",
      }}
    />
    <small>
      Saisir uniquement la condition Query DSL.
      Le seuil et la fenÃªtre temporelle sont configurÃ©s sÃ©parÃ©ment.
    </small>
  </label>
)}

              <div className="alerts-form-grid">
                <label>

                  {form.rule_type === "response_time"
                    ? "Seuil (millisecondes)"
                    : form.rule_type === "error_count"
                    ? "Nombre minimum d'erreurs"
                    : form.rule_type === "custom_query"
                    ? "Nombre minimum de logs correspondants"
                    : "Seuil (non utilisÃ© pour ce type)"}

                  <input
                    required
                    type="number"
                    min={1}
                    step={form.rule_type === "error_count" ? 1 : "any"}
                    value={form.threshold}
                    onChange={event => updateForm("threshold", event.target.value)}
                  />
                </label>

                <label>
                  FenÃªtre temporelle
                  <select
                    value={form.window_minutes}
                    onChange={event => updateForm(
                      "window_minutes",
                      event.target.value
                    )}
                  >
                    <option value="5">5 minutes</option>
                    <option value="15">15 minutes</option>
                    <option value="60">1 heure</option>
                    <option value="1440">24 heures</option>
                  </select>
                </label>

                <label>
                  GravitÃ©
                  <select
                    value={form.severity}
                    onChange={event => updateForm("severity", event.target.value)}
                  >
                    {Object.entries(SEVERITIES).map(([key, label]) => (
                      <option key={key} value={key}>{label}</option>
                    ))}
                  </select>
                </label>

                <label>
                  Cooldown (minutes)
                  <input
                    required
                    type="number"
                    min={1}
                    max={1440}
                    value={form.cooldown_minutes}
                    onChange={event => updateForm(
                      "cooldown_minutes",
                      event.target.value
                    )}
                  />
                </label>
              </div>

              <label>
                Service surveillÃ© (facultatif)
                <input
                  maxLength={120}
                  value={form.service}
                  onChange={event => updateForm("service", event.target.value)}
                  placeholder="Vide = tous les services"
                />
              </label>

              <label className="alerts-checkbox">
                <input
                  type="checkbox"
                  checked={form.enabled}
                  onChange={event => updateForm("enabled", event.target.checked)}
                />
                Activer la surveillance automatique
              </label>

              <div className="alerts-actions">
                <button
                  type="submit"
                  className="alerts-btn alerts-btn--primary"
                  disabled={busy}
                >
                  {editingId ? "Enregistrer" : "CrÃ©er la rÃ¨gle"}
                </button>
                {editingId && (
                  <button
                    type="button"
                    className="alerts-btn alerts-btn--outline"
                    onClick={resetForm}
                  >
                    Annuler
                  </button>
                )}
              </div>
            </form>
          </section>

          <section className="alerts-panel">
            <div className="alerts-panel-head">
              <div>
                <h2>RÃ¨gles enregistrÃ©es</h2>
                <p>{rules.length} rÃ¨gle(s) configurÃ©e(s).</p>
              </div>
            </div>

            {rules.length === 0 ? (
              <p className="alerts-empty">Aucune rÃ¨gle enregistrÃ©e.</p>
            ) : (
              <div className="alerts-rule-list">
                {rules.map(rule => (
                  <article className="alerts-rule" key={rule.id}>
                    <div className="alerts-rule-top">
                      <strong>{rule.name}</strong>
                      <Severity value={rule.severity} />
                    </div>

                    <p>{rule.description || "Aucune description."}</p>

                    <div className="alerts-rule-meta">
                      <span>
                        {rule.rule_type === "response_time"
                          ? `Temps de reponse > ${rule.threshold} ms`
                          : rule.rule_type === "error_count"
                          ? `Au moins ${rule.threshold} erreur(s)`
                          : rule.rule_type === "regex"
                          ? `Regex : ${rule.pattern}`
                          : rule.rule_type === "custom_query"
                            ? `RequÃªte JSON : au moins ${rule.threshold} log(s)`
                          : "Absence de logs"}
                      </span>
                      <span>{rule.window_minutes} min</span>
                      <span>Service : {rule.service || "Tous"}</span>
                      <span>
                        {rule.enabled ? "â— Active" : "â—‹ DÃ©sactivÃ©e"}
                      </span>
                    </div>

                    {testResults[rule.id] && (
                      <p className="alerts-test-result">
                        Dernier test :{" "}
                        {testResults[rule.id].triggered
                          ? "condition satisfaite"
                          : "condition non satisfaite"}
                        {" â€” "}
                        {testResults[rule.id].matched_logs} log(s)
                      </p>
                    )}

                    <div className="alerts-actions">
                      <button disabled={busy} onClick={() => testRule(rule)}>
                        Tester
                      </button>
                      <button disabled={busy} onClick={() => startEdit(rule)}>
                        Modifier
                      </button>
                      <button disabled={busy} onClick={() => toggleRule(rule)}>
                        {rule.enabled ? "DÃ©sactiver" : "Activer"}
                      </button>
                      <button
                        className="alerts-danger-action"
                        disabled={busy}
                        onClick={() => deleteRule(rule)}
                      >
                        Supprimer
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      <p className="alerts-footnote">
        Les incidents proviennent des rÃ¨gles Ã©valuÃ©es par le worker.
        Les tests de rÃ¨gles ne crÃ©ent pas d'incident.
      </p>
    </div>
  );
}
