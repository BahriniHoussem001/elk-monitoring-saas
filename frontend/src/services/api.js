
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