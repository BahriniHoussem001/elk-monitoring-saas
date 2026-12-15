
import { useLocation, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  CalendarDays,
  Server,
  Globe,
  Activity,
  User,
  FileText,
  Clock3,
  Copy,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";
import { useState } from "react";

import "./LogDetails.css";

function formatDate(value) {
  if (!value) return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return String(value);

  return date.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function DetailItem({ icon: Icon, label, value }) {
  return (
    <div className="log-detail-item">
      <div className="log-detail-item-title">
        <Icon size={17} />
        <span>{label}</span>
      </div>
      <div className="log-detail-item-value">
        {value === null || value === undefined || value === ""
          ? "—"
          : String(value)}
      </div>
    </div>
  );
}

export default function LogDetails() {
  const navigate = useNavigate();
  const location = useLocation();
  const { id } = useParams();
  const [copied, setCopied] = useState(false);

  const log = location.state?.log;

  const level = String(log?.level || "UNKNOWN").toUpperCase();

  async function handleCopy() {
    if (!log) return;

    try {
      await navigator.clipboard.writeText(
        JSON.stringify(log, null, 2)
      );
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  if (!log) {
    return (
      <main className="log-details-page">
        <button
          type="button"
          className="log-detail-back"
          onClick={() => navigate("/logs")}
        >
          <ArrowLeft size={18} />
          Retour aux logs
        </button>

        <div className="log-details-card log-detail-not-found">
          <AlertCircle size={34} />
          <h2>Événement non disponible</h2>
          <p>
            Les détails de cet événement ne sont pas disponibles
            dans cette session de navigation.
          </p>
          <p>
            Retournez dans Logs Explorer et ouvrez à nouveau
            l'événement souhaité.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="log-details-page">
      <button
        type="button"
        className="log-detail-back"
        onClick={() => navigate("/logs")}
      >
        <ArrowLeft size={18} />
        Retour aux logs
      </button>

      <div className="log-details-heading">
        <div>
          <h1>Détails du log</h1>
          <p>
            Consultez les informations complètes de
            l'événement sélectionné.
          </p>
        </div>

        <span
          className={`log-detail-level log-detail-level-${level.toLowerCase()}`}
        >
          {level}
        </span>
      </div>

      <section className="log-details-card">
        <div className="log-details-card-header">
          <h2>Informations générales</h2>

          <span className="log-detail-reference">
            ID : {id || log.id || "—"}
          </span>
        </div>

        <div className="log-details-grid">
          <DetailItem
            icon={CalendarDays}
            label="Date et heure"
            value={formatDate(log["@timestamp"])}
          />

          <DetailItem
            icon={Server}
            label="Service"
            value={log.service}
          />

          <DetailItem
            icon={Globe}
            label="Endpoint"
            value={log.endpoint}
          />

          <DetailItem
            icon={Activity}
            label="Code HTTP"
            value={log.status_code}
          />

          <DetailItem
            icon={Clock3}
            label="Temps de réponse"
            value={
              log.response_time_ms != null
                ? `${log.response_time_ms} ms`
                : "—"
            }
          />

          <DetailItem
            icon={User}
            label="Utilisateur"
            value={log.user_id}
          />

          <DetailItem
            icon={FileText}
            label="Format du fichier"
            value={log.file_format?.toUpperCase()}
          />

          <DetailItem
            icon={FileText}
            label="Fichier source"
            value={log.source_file}
          />
        </div>
      </section>

      <section className="log-details-card">
        <div className="log-details-card-header">
          <h2>Message du log</h2>
        </div>

        <div className="log-detail-message">
          {log.message || "Aucun message disponible."}
        </div>
      </section>

      <section className="log-details-card">
        <div className="log-details-card-header">
          <h2>Données JSON</h2>

          <button
            type="button"
            className="log-detail-copy"
            onClick={handleCopy}
          >
            {copied ? (
              <CheckCircle2 size={17} />
            ) : (
              <Copy size={17} />
            )}

            {copied ? "Copié" : "Copier JSON"}
          </button>
        </div>

        <pre className="log-detail-json">
          <code>{JSON.stringify(log, null, 2)}</code>
        </pre>
      </section>
    </main>
  );
}
