
import axios from "axios";

const api = axios.create({
  baseURL: "/api",
  timeout: 10000,
});

export const getDashboardSummary = async () => {
  const response = await api.get("/dashboard/summary");
  return response.data;
};

export default api;

export const getRecentImports = async (limit = 5) => {
  const response = await api.get("/dashboard/recent-imports", {
    params: { limit },
  });

  return response.data;
};
export const getDashboardCharts = async () => {
  const response = await api.get("/dashboard/charts");
  return response.data;
};
export const getDashboardServices = async () => {
  const response = await api.get("/dashboard/services");
  return response.data;
};

/**
 * ============================================================
 * IMPORT LOGS - SCRUM-48
 * ============================================================
 * Ces fonctions utilisent l'instance Axios `api` existante,
 * configurée avec baseURL: "/api".
 */


/**
 * Étape 1 : validation et prévisualisation d'un fichier.
 *
 * POST /api/uploads/preview
 *
 * Le backend vérifie le format et le contenu.
 * Aucun fichier n'est encore enregistré pour Logstash.
 */
export const previewLogFile = async (file) => {
  const formData = new FormData();
  formData.append("file", file);

  const response = await api.post(
    "/uploads/preview",
    formData,
    {
      timeout: 30000,
    }
  );

  return response.data;
};


/**
 * Étape 2 : confirmation de l'importation.
 *
 * POST /api/uploads/confirm?sha256=...
 *
 * Le SHA-256 garantit que le fichier confirmé est
 * identique à celui qui a été prévisualisé.
 *
 * onProgress permet d'afficher la progression du transfert.
 */
export const confirmLogFile = async (
  file,
  sha256,
  onProgress
) => {
  const formData = new FormData();
  formData.append("file", file);

  const response = await api.post(
    "/uploads/confirm",
    formData,
    {
      params: {
        sha256,
      },

      timeout: 30000,

      onUploadProgress: (event) => {
        if (event.total && onProgress) {
          const percentage = Math.round(
            (event.loaded / event.total) * 100
          );

          onProgress(percentage);
        }
      },
    }
  );

  return response.data;
};


/**
 * Étape 3 : suivi de l'indexation Elasticsearch.
 *
 * GET /api/uploads/{upload_id}/status
 *
 * Statuts possibles :
 * - saved
 * - indexing
 * - indexed
 * - count_mismatch
 * - unknown
 */
export const getLogUploadStatus = async (uploadId) => {
  const response = await api.get(
    `/uploads/${encodeURIComponent(uploadId)}/status`
  );

  return response.data;
};

/**
 * LOGS EXPLORER - SCRUM-48
 */

// Recherche Elasticsearch avec filtres et pagination
export const searchLogs = async (params = {}) => {
  const response = await api.get("/logs/", {
    params,
    timeout: 30000,
  });
  return response.data;
};

// Export CSV des résultats filtrés
export const exportLogsCsv = async (params = {}) => {
  const response = await api.get("/logs/export", {
    params,
    responseType: "blob",
    timeout: 60000,
  });
  return response.data;
};

// Historique des recherches MongoDB
export const getSearchHistory = async (limit = 20) => {
  const response = await api.get("/logs/history", {
    params: { limit },
  });
  return response.data;
};
export const getUploadHistory = async (params = {}) => {
  const response = await api.get("/uploads/history", {
    params,
  });

  return response.data;
};