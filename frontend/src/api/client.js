import axios from "axios";

const api = axios.create({ baseURL: "/api" });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// При истечении срока токена пользователь разлогинивается
api.interceptors.response.use(
  (r) => r,
  (error) => {
    if (error.response?.status === 401 && localStorage.getItem("token")) {
      localStorage.removeItem("token");
      window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

/** Текст ошибки из ответа FastAPI (строка, список строк или ошибки валидации). */
export function errorText(error) {
  const d = error.response?.data?.detail;
  if (!d) return error.message || "Ошибка соединения с сервером";
  if (typeof d === "string") return d;
  if (Array.isArray(d))
    return d
      .map((e) => (typeof e === "string" ? e : `${(e.loc || []).slice(1).join(".")}: ${e.msg}`))
      .join("; ");
  return JSON.stringify(d);
}

export default api;
