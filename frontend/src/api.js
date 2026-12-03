const TOKEN_KEY = "wenlan_token";
const USER_KEY = "wenlan_username";

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const getUsername = () => localStorage.getItem(USER_KEY) || "";

export function saveSession(token, username) {
  localStorage.setItem(TOKEN_KEY, token);
  if (username) localStorage.setItem(USER_KEY, username);
}

export function saveUsername(username) {
  if (username) localStorage.setItem(USER_KEY, username);
}

export function clearSession() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

function buildQuery(params = {}) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, value);
    }
  });
  const query = search.toString();
  return query ? `?${query}` : "";
}

async function request(path, { method = "GET", body, isForm = false } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body && !isForm) headers["Content-Type"] = "application/json";

  const response = await fetch(path, {
    method,
    headers,
    body: isForm ? body : body ? JSON.stringify(body) : undefined,
  });

  if (response.status === 401 && !path.startsWith("/api/auth/")) {
    clearSession();
    window.location.assign("/login");
    throw new Error("登录已过期，请重新登录");
  }

  if (!response.ok) {
    let message = "请求失败，请稍后重试";
    try {
      const data = await response.json();
      if (typeof data.detail === "string") {
        message = data.detail;
      } else if (Array.isArray(data.detail)) {
        message = "输入内容不符合要求，请检查后重试";
      }
    } catch (error) {
      /* 保留默认错误信息 */
    }
    throw new Error(message);
  }

  const contentType = response.headers.get("content-type") || "";
  return contentType.includes("application/json") ? response.json() : response.text();
}

export const api = {
  register: (payload) => request("/api/auth/register", { method: "POST", body: payload }),
  login: (payload) => request("/api/auth/login", { method: "POST", body: payload }),
  me: () => request("/api/auth/me"),
  stats: () => request("/api/stats"),
  categories: () => request("/api/categories"),
  docs: (params) => request(`/api/documents${buildQuery(params)}`),
  doc: (id) => request(`/api/documents/${id}`),
  upload: (formData) => request("/api/documents", { method: "POST", body: formData, isForm: true }),
  remove: (id) => request(`/api/documents/${id}`, { method: "DELETE" }),
  search: (params) => request(`/api/search${buildQuery(params)}`),
};

export async function downloadDocument(id, fallbackName) {
  const response = await fetch(`/api/documents/${id}/file`, {
    headers: { Authorization: `Bearer ${getToken()}` },
  });
  if (!response.ok) throw new Error("原文下载失败");

  const disposition = response.headers.get("content-disposition") || "";
  const match = /filename\*=UTF-8''([^;]+)/i.exec(disposition);
  const filename = match ? decodeURIComponent(match[1]) : fallbackName || "document";

  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
