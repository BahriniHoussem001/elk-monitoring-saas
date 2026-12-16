
import { useEffect, useRef, useState } from "react";

import {
  AlertCircle,
  CheckCircle2,
  CloudUpload,
  FileText,
  LoaderCircle,
  Play,
  RotateCcw,
  UploadCloud,
} from "lucide-react";

import {
  previewLogFile,
  confirmLogFile,
  getLogUploadStatus,
} from "../services/api";

import "./ImportLogs.css";

import UploadHistory from "./UploadHistory";

// ============================================================
// 1. CONFIGURATION
// ============================================================

// Limite actuellement configurée dans le backend Flask.
const MAX_FILE_SIZE = 100 * 1024 * 1024;

const ALLOWED_EXTENSIONS = [
  "csv",
  "json",
  "txt",
];

const STEPS = [
  "Téléversement du fichier",
  "Validation du format",
  "Prévisualisation",
  "Traitement (Logstash)",
  "Indexation (Elasticsearch)",
];


// ============================================================
// 2. FONCTIONS UTILITAIRES
// ============================================================

function formatSize(bytes) {
  if (!Number.isFinite(bytes)) {
    return "—";
  }

  if (bytes < 1024 * 1024) {
    return `${(bytes / 1024).toLocaleString("fr-FR", {
      maximumFractionDigits: 1,
    })} Ko`;
  }

  return `${(bytes / (1024 * 1024)).toLocaleString("fr-FR", {
    maximumFractionDigits: 2,
  })} Mo`;
}

function humanStatus(status) {
  const labels = {
    saved: "En attente d'indexation",
    indexing: "Indexation en cours",
    indexed: "Indexation terminée",
    count_mismatch: "Écart de comptage",
    unknown: "Statut inconnu",
  };

  return labels[status] || status || "En attente";
}

function getErrorMessage(error, fallback) {
  const data = error?.response?.data;

  if (typeof data?.message === "string") {
    return data.message;
  }

  if (data?.errors) {
    const messages = Object.values(
      data.errors
    ).flat();

    if (messages.length > 0) {
      return messages.join(" ");
    }
  }

  return fallback;
}


// ============================================================
// 3. COMPOSANT : TABLEAU DE PRÉVISUALISATION
// ============================================================

function PreviewTable({ rows }) {
  const columns = Array.from(
    rows.reduce((set, row) => {
      Object.keys(row || {}).forEach((key) => {
        set.add(key);
      });

      return set;
    }, new Set())
  );

  return (
    <div className="import-table-scroll">
      <table className="import-preview-table">
        <thead>
          <tr>
            <th>#</th>

            {columns.map((column) => (
              <th key={column}>
                {column}
              </th>
            ))}
          </tr>
        </thead>

        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              <td>{index + 1}</td>

              {columns.map((column) => (
                <td
                  key={column}
                  title={String(row?.[column] ?? "")}
                >
                  {typeof row?.[column] === "object"
                    ? JSON.stringify(row[column])
                    : String(row?.[column] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}


// ============================================================
// 4. COMPOSANT PRINCIPAL : IMPORT LOGS
// ============================================================

export default function ImportLogs() {

  // ----------------------------------------------------------
  // 4.1. Références et états React
  // ----------------------------------------------------------

  const inputRef = useRef(null);
  const requestId = useRef(0);

  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState(null);

  const [preview, setPreview] = useState(null);
  const [checking, setChecking] = useState(false);

  const [confirming, setConfirming] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);

  const [upload, setUpload] = useState(null);
  const [uploadStatus, setUploadStatus] = useState(null);
  const [statusError, setStatusError] = useState("");

  const [error, setError] = useState("");


  // ----------------------------------------------------------
  // 4.2. Réinitialisation
  // ----------------------------------------------------------

  function reset() {
    requestId.current += 1;

    setFile(null);
    setPreview(null);
    setUpload(null);
    setUploadStatus(null);

    setError("");
    setStatusError("");

    setChecking(false);
    setConfirming(false);
    setUploadProgress(0);

    if (inputRef.current) {
      inputRef.current.value = "";
    }
  }


  // ----------------------------------------------------------
  // 4.3. Sélection et validation du fichier
  // ----------------------------------------------------------

  async function selectFile(nextFile) {
    if (!nextFile) {
      return;
    }

    reset();

    const extension = nextFile.name
      .split(".")
      .pop()
      ?.toLowerCase();

    if (!ALLOWED_EXTENSIONS.includes(extension)) {
      setError(
        "Format non autorisé. Sélectionnez un fichier CSV, JSON ou TXT."
      );
      return;
    }

    if (nextFile.size === 0) {
      setError("Le fichier est vide.");
      return;
    }

    if (nextFile.size > MAX_FILE_SIZE) {
      setError(
        "Le fichier dépasse la limite actuelle de 5 Mo."
      );
      return;
    }

    setFile(nextFile);
    setChecking(true);

    const currentRequest = requestId.current;

    try {
      const result = await previewLogFile(nextFile);

      if (requestId.current === currentRequest) {
        setPreview(result);
      }
    } catch (err) {
      if (requestId.current === currentRequest) {
        setError(
          getErrorMessage(
            err,
            "Impossible de valider le fichier."
          )
        );
      }
    } finally {
      if (requestId.current === currentRequest) {
        setChecking(false);
      }
    }
  }


  // ----------------------------------------------------------
  // 4.4. Confirmation et importation
  // ----------------------------------------------------------

  async function confirmImport() {
    if (!file || !preview?.sha256 || confirming) {
      return;
    }

    setConfirming(true);
    setError("");
    setUploadProgress(0);

    const currentRequest = requestId.current;

    try {
      const result = await confirmLogFile(
        file,
        preview.sha256,
        (percentage) => {
          if (requestId.current === currentRequest) {
            setUploadProgress(percentage);
          }
        }
      );

      if (requestId.current === currentRequest) {
        setUpload(result);

        setUploadStatus({
          status: result.status,
          indexed_count: 0,
          expected_count: null,
        });
      }
    } catch (err) {
      if (requestId.current === currentRequest) {
        setError(
          getErrorMessage(
            err,
            "L'importation a échoué."
          )
        );
      }
    } finally {
      if (requestId.current === currentRequest) {
        setConfirming(false);
      }
    }
  }


  // ----------------------------------------------------------
  // 4.5. Suivi automatique de l'indexation
  // ----------------------------------------------------------

  useEffect(() => {
    if (!upload?.upload_id) {
      return undefined;
    }

    let active = true;
    let busy = false;

    const poll = async () => {
      if (!active || busy) {
        return;
      }

      busy = true;

      try {
        const next = await getLogUploadStatus(
          upload.upload_id
        );

        if (active) {
          setUploadStatus(next);
          setStatusError("");
        }
      } catch (err) {
        if (active) {
          setStatusError(
            getErrorMessage(
              err,
              "Statut temporairement indisponible."
            )
          );
        }
      } finally {
        busy = false;
      }
    };

    poll();

    const interval = setInterval(poll, 3000);

    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [upload?.upload_id]);


  // ----------------------------------------------------------
  // 4.6. Calcul des étapes et de la progression
  // ----------------------------------------------------------

  const isIndexed = uploadStatus?.status === "indexed";

  const currentStep = isIndexed
    ? 5
    : upload
      ? 4
      : preview
        ? 3
        : file
          ? 2
          : 1;

  const indexed = uploadStatus?.indexed_count ?? 0;
  const expected = uploadStatus?.expected_count;

  const processingPercent =
    expected > 0
      ? Math.min(
          100,
          Math.round((indexed / expected) * 100)
        )
      : 0;


  // ==========================================================
  // 5. INTERFACE JSX
  // ==========================================================

  return (
    <main className="import-page">

      {/* ----------------------------------------------------
          5.1. EN-TÊTE
      ---------------------------------------------------- */}

      <header className="import-heading">
        <div>
          <h1>Importer des logs</h1>

          <p>
            Importez un fichier de logs, prévisualisez son
            contenu et lancez son traitement.
          </p>
        </div>
      </header>


      {/* ----------------------------------------------------
          5.2. UPLOAD ET ÉTAPES DE TRAITEMENT
      ---------------------------------------------------- */}

      <div className="import-main-grid">

        {/* Zone d'importation */}

        <section className="import-panel import-upload-panel">

          <div className="import-panel-heading">
            <div className="import-section-icon">
              <CloudUpload size={22} />
            </div>

            <div>
              <h2>Téléversement d'un fichier</h2>

              <p>
                Ajoutez vos événements à la plateforme
                de monitoring.
              </p>
            </div>
          </div>

          <div
            className={`import-dropzone ${
              dragging ? "is-dragging" : ""
            } ${file ? "has-file" : ""}`}

            onDragEnter={(event) => {
              event.preventDefault();
              setDragging(true);
            }}

            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}

            onDragLeave={(event) => {
              event.preventDefault();

              if (
                !event.currentTarget.contains(
                  event.relatedTarget
                )
              ) {
                setDragging(false);
              }
            }}

            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);

              if (!checking && !confirming) {
                selectFile(event.dataTransfer.files?.[0]);
              }
            }}
          >

            <div className="import-dropzone-icon">
              <UploadCloud size={33} />
            </div>

            <strong>
              Glissez-déposez votre fichier ici
            </strong>

            <span>ou</span>

            <button
              type="button"
              className="import-primary-button"
              onClick={() => inputRef.current?.click()}
              disabled={checking || confirming}
            >
              Choisir un fichier
            </button>

            <input
              ref={inputRef}
              className="import-hidden-input"
              type="file"
              accept=".csv,.json,.txt"
              onChange={(event) => {
                selectFile(event.target.files?.[0]);
              }}
            />

            <small>
              Formats acceptés : CSV, JSON, TXT
              {" | "}
              Taille maximale actuelle : 5 Mo
            </small>
          </div>

          {/* Fichier sélectionné */}

          {file && (
            <div className="import-selected-file">
              <FileText size={20} />

              <div>
                <strong>{file.name}</strong>
                <span>{formatSize(file.size)}</span>
              </div>

              {checking ? (
                <LoaderCircle
                  size={18}
                  className="import-spin"
                />
              ) : preview ? (
                <CheckCircle2
                  size={19}
                  color="#16a34a"
                />
              ) : null}
            </div>
          )}

          {checking && (
            <p className="import-notice">
              Validation du fichier et préparation
              de l'aperçu...
            </p>
          )}

          {error && (
            <p className="import-error" role="alert">
              <AlertCircle size={17} />
              {error}
            </p>
          )}

        </section>


        {/* Étapes de traitement */}

        <aside className="import-panel import-steps-panel">

          <h2>Étapes de traitement</h2>

          <p>
            Du fichier source jusqu'à son indexation
            dans Elasticsearch.
          </p>

          <ol className="import-steps">
            {STEPS.map((label, index) => {
              const number = index + 1;

              const completed =
                number < currentStep ||
                (number === 5 && isIndexed);

              const active =
                number === currentStep && !isIndexed;

              return (
                <li
                  key={label}
                  className={`${
                    completed ? "completed" : ""
                  } ${active ? "active" : ""}`}
                >
                  <span className="import-step-number">
                    {completed ? (
                      <CheckCircle2 size={19} />
                    ) : (
                      number
                    )}
                  </span>

                  <span>{label}</span>
                </li>
              );
            })}
          </ol>

        </aside>
      </div>


      {/* ----------------------------------------------------
          5.3. PRÉVISUALISATION DES LOGS
      ---------------------------------------------------- */}

      {preview && (
        <section className="import-panel import-preview-panel">

          <div className="import-preview-header">
            <div>
              <h2>Prévisualisation du fichier</h2>

              <p>
                {preview.filename}
                {" · "}
                {formatSize(preview.size_bytes)}
                {" · "}
                {preview.format?.toUpperCase()}
                {" · "}
                Aperçu : {preview.preview?.length ?? 0} lignes
              </p>
            </div>

            <span className="import-valid-label">
              <CheckCircle2 size={16} />
              Format validé
            </span>
          </div>

          <PreviewTable rows={preview.preview ?? []} />

          {!upload && (
            <div className="import-preview-actions">

              <button
                type="button"
                className="import-secondary-button"
                onClick={reset}
                disabled={confirming}
              >
                Annuler
              </button>

              <button
                type="button"
                className="import-primary-button"
                onClick={confirmImport}
                disabled={confirming}
              >
                {confirming ? (
                  <LoaderCircle
                    size={17}
                    className="import-spin"
                  />
                ) : (
                  <Play size={17} />
                )}

                {confirming
                  ? "Importation en cours..."
                  : "Lancer le traitement"}
              </button>

            </div>
          )}

          {confirming && (
            <div className="import-progress-block">

              <div className="import-progress-label">
                <span>Transfert du fichier</span>
                <strong>{uploadProgress}%</strong>
              </div>

              <div className="import-progress-track">
                <div
                  style={{
                    width: `${uploadProgress}%`,
                  }}
                />
              </div>

            </div>
          )}

        </section>
      )}


      {/* ----------------------------------------------------
          5.4. SUIVI DE L'INDEXATION
      ---------------------------------------------------- */}

      {upload && (
        <section
          className="import-panel import-tracking-panel"
          aria-live="polite"
        >

          <div className="import-preview-header">
            <div>
              <h2>Suivi de l'importation</h2>
              <p>ID : {upload.upload_id}</p>
            </div>

            <span
              className={`import-status-badge ${
                isIndexed ? "indexed" : "pending"
              }`}
            >
              {isIndexed ? (
                <CheckCircle2 size={16} />
              ) : (
                <LoaderCircle
                  size={16}
                  className="import-spin"
                />
              )}

              {humanStatus(uploadStatus?.status)}
            </span>
          </div>

          <div className="import-progress-label">
            <span>
              Logs indexés : {indexed}
              {expected != null
                ? ` / ${expected}`
                : ""}
            </span>

            <strong>{processingPercent}%</strong>
          </div>

          <div className="import-progress-track">
            <div
              style={{
                width: `${processingPercent}%`,
              }}
            />
          </div>

          {statusError && (
            <p className="import-error" role="alert">
              <AlertCircle size={17} />
              {statusError}
            </p>
          )}

          {uploadStatus?.status === "count_mismatch" && (
            <p className="import-error">
              <AlertCircle size={17} />
              Le nombre de documents indexés ne
              correspond pas au nombre attendu.
            </p>
          )}

          {uploadStatus?.status !== "indexed" &&
            !statusError && (
              <p className="import-notice">
                Le statut est vérifié automatiquement
                toutes les 3 secondes.
              </p>
            )}

          <div className="import-preview-actions">
            <button
              className="import-secondary-button"
              type="button"
              onClick={reset}
            >
              <RotateCcw size={16} />
              Importer un autre fichier
            </button>
          </div>

        </section>
      )}
      {/* Historique réel des importations MongoDB */}

      <UploadHistory
        latestUploadId={upload?.upload_id}
        latestUploadStatus={uploadStatus?.status}
        latestIndexedCount={uploadStatus?.indexed_count}
      />

    </main>
  );
}
