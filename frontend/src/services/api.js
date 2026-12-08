const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const TOKEN_STORAGE_KEY = "noman_owner_token";

export function getStoredToken() {
  return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token) {
  window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
}

export function clearStoredToken() {
  window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  if (token && !options.skipAuth) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
  });

  if (response.status === 204) {
    return null;
  }

  let data = null;
  const text = await response.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }

  if (!response.ok) {
    const detail = data?.detail || `Request failed with status ${response.status}`;
    if (response.status === 401 && !options.skipAuth) {
      clearStoredToken();
    }
    throw new ApiError(detail, response.status);
  }

  return data;
}

export const adminApi = {
  login: (username, password) =>
    request("/api/admin/auth/login", {
      method: "POST",
      skipAuth: true,
      body: JSON.stringify({ username, password }),
    }),
  getSession: () => request("/api/admin/auth/me"),
  getOverview: () => request("/api/admin/overview"),
  getContacts: (search = "") => {
    const query = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    return request(`/api/admin/contacts${query}`);
  },
  getContactMessages: (contactId) => request(`/api/admin/contacts/${contactId}/messages`),
  getContactMemories: (contactId) => request(`/api/admin/contacts/${contactId}/memories`),
  upsertContactMemory: (contactId, memoryKey, memoryValue) =>
    request(`/api/admin/contacts/${contactId}/memories`, {
      method: "POST",
      body: JSON.stringify({ memory_key: memoryKey, memory_value: memoryValue }),
    }),
  updateContactMemory: (contactId, memoryId, memoryValue) =>
    request(`/api/admin/contacts/${contactId}/memories/${memoryId}`, {
      method: "PUT",
      body: JSON.stringify({ memory_value: memoryValue }),
    }),
  deleteContactMemory: (contactId, memoryId) =>
    request(`/api/admin/contacts/${contactId}/memories/${memoryId}`, {
      method: "DELETE",
    }),
  getTuitionRequests: (statusFilter = "") => {
    const query = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
    return request(`/api/admin/tuition-requests${query}`);
  },
  submitTuitionDecision: (requestId, payload) =>
    request(`/api/admin/tuition-requests/${requestId}/decision`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getSchedules: (statusFilter = "") => {
    const query = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : "";
    return request(`/api/admin/schedules${query}`);
  },
  cancelSchedule: (scheduleId, reason) =>
    request(`/api/admin/schedules/${scheduleId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || null }),
    }),
  getAISettings: () => request("/api/admin/ai-settings"),
  updateAISettings: (providers) =>
    request("/api/admin/ai-settings", {
      method: "PUT",
      body: JSON.stringify({ providers }),
    }),
  getWhatsAppSettings: () => request("/api/admin/whatsapp-settings"),
  getMonitoring: () => request("/api/admin/monitoring"),
  getAuditLogs: (limit = 100) => request(`/api/admin/audit-logs?limit=${limit}`),
};
