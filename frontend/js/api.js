/**
 * REST API client for CampusBite FastAPI backend with automatic JWT refresh retry.
 */

import { clientLogger } from "./logger.js";
import { clearAuth, saveAuth, state } from "./state.js";

function getBaseUrl() {
  return (window.CAMPUSBITE_CONFIG && window.CAMPUSBITE_CONFIG.API_BASE_URL) || "http://127.0.0.1:8000";
}

export class ApiError extends Error {
  constructor(message, status, payload = null) {
    super(message);
    this.status = status;
    this.payload = payload;
  }
}

let refreshPromise = null;

async function tryRefreshSession() {
  if (!state.refreshToken) return false;
  if (!refreshPromise) {
    refreshPromise = fetch(`${getBaseUrl()}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: state.refreshToken }),
    })
      .then(async (resp) => {
        if (!resp.ok) return false;
        const data = await resp.json().catch(() => null);
        if (!data || !data.access_token) return false;
        saveAuth(data.access_token, data.user, data.refresh_token);
        return true;
      })
      .catch(() => false)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

async function request(path, options = {}, _retried = false) {
  const url = `${getBaseUrl()}${path}`;
  const headers = { ...(options.headers || {}) };
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (state.token) {
    headers["Authorization"] = `Bearer ${state.token}`;
  }

  let response;
  try {
    response = await fetch(url, {
      ...options,
      headers,
      body: options.body && typeof options.body !== "string" ? JSON.stringify(options.body) : options.body,
    });
  } catch (networkErr) {
    clientLogger.error(`Network failure calling ${options.method || "GET"} ${path}`, {
      detail: String(networkErr),
    });
    throw new ApiError("Unable to reach CampusBite API server. Check backend connection.", 0);
  }

  if (
    response.status === 401 &&
    !_retried &&
    !path.startsWith("/auth/") &&
    state.refreshToken
  ) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return request(path, options, true);
    }
  }

  if (response.status === 204) {
    return null;
  }

  let data = null;
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await response.json().catch(() => null);
  }

  if (!response.ok) {
    const detail =
      (data && (data.detail || data.message)) ||
      (response.status === 429
        ? "Too many requests (rate limit exceeded). Please pause a second."
        : `Request failed with status ${response.status}`);

    if (response.status === 401 && path !== "/auth/login" && path !== "/auth/register" && path !== "/auth/signup") {
      clearAuth();
    }

    if (response.status >= 500 || response.status === 429) {
      clientLogger.error(`API ${response.status} on ${options.method || "GET"} ${path}`, {
        detail,
      });
    } else {
      clientLogger.warn(`API ${response.status} on ${options.method || "GET"} ${path}`, {
        detail,
      });
    }
    throw new ApiError(typeof detail === "string" ? detail : JSON.stringify(detail), response.status, data);
  }

  return data;
}

function buildQuery(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && String(v).trim() !== "") {
      qs.set(k, String(v).trim());
    }
  });
  const s = qs.toString();
  return s ? `?${s}` : "";
}

export const api = {
  health: () => request("/health"),

  // Auth
  signup: (payload) => request("/auth/register", { method: "POST", body: payload }),
  login: (payload) => request("/auth/login", { method: "POST", body: payload }),
  refresh: (refresh_token) => request("/auth/refresh", { method: "POST", body: { refresh_token } }),
  logout: (refresh_token = null) => request("/auth/logout", { method: "POST", body: { refresh_token } }),
  changePassword: (payload) => request("/auth/change-password", { method: "POST", body: payload }),

  // Users
  getMe: () => request("/users/me"),
  updateProfile: (payload) => request("/users/me", { method: "PATCH", body: payload }),
  updateUser: (id, payload) => request(`/users/${id}`, { method: "PATCH", body: payload }),
  deleteUser: (id) => request(`/users/${id}`, { method: "DELETE" }),

  // Restaurants & Menus
  listRestaurants: (params) => request(`/restaurants${buildQuery(params)}`),
  createRestaurant: (payload) => request("/restaurants", { method: "POST", body: payload }),
  updateRestaurant: (id, payload) => request(`/restaurants/${id}`, { method: "PATCH", body: payload }),
  deleteRestaurant: (id) => request(`/restaurants/${id}`, { method: "DELETE" }),
  getMenu: (restaurantId, params) => request(`/restaurants/${restaurantId}/menu${buildQuery(params)}`),
  createMenuItem: (restaurantId, payload) =>
    request(`/restaurants/${restaurantId}/menu/items`, { method: "POST", body: payload }),
  updateMenuItem: (itemId, payload) => request(`/menu/items/${itemId}`, { method: "PATCH", body: payload }),
  deleteMenuItem: (itemId) => request(`/menu/items/${itemId}`, { method: "DELETE" }),
  getRestaurantReviews: (restaurantId) => request(`/restaurants/${restaurantId}/reviews`),

  // Orders, Deliveries & Payments
  createOrder: (payload) => request("/orders", { method: "POST", body: payload }),
  getOrder: (orderId) => request(`/orders/${orderId}`),
  updateOrder: (orderId, payload) => request(`/orders/${orderId}`, { method: "PATCH", body: payload }),
  deleteOrder: (orderId) => request(`/orders/${orderId}`, { method: "DELETE" }),
  payOrder: (payload) => request("/payment", { method: "POST", body: payload }),
  updateOrderStatus: (orderId, status) =>
    request(`/orders/${orderId}/status`, { method: "PATCH", body: { status } }),
  getDeliveryAvailability: () => request("/deliveries/availability"),
  getDelivery: (orderId) => request(`/deliveries/${orderId}`),
  assignDeliveryPartner: (order_id, delivery_partner_id) =>
    request("/deliveries/assign", {
      method: "POST",
      body: { order_id, delivery_partner_id },
    }),
  updateDeliveryStatus: (orderId, status) =>
    request(`/deliveries/${orderId}/status`, { method: "PATCH", body: { status } }),
  submitReview: (order_id, payload) =>
    request("/review", { method: "POST", body: { order_id, ...payload } }),
  requestReturn: (orderId, reason) =>
    request(`/orders/${orderId}/return`, { method: "POST", body: { reason } }),
  decideReturn: (orderId, decision, note = "") =>
    request(`/orders/${orderId}/return`, { method: "PATCH", body: { decision, note } }),

  // Dashboard, Reminders & AI
  getDashboard: (filters) => request(`/dashboard${buildQuery(filters)}`),
  getReminders: () => request("/reminders"),
  markReminderRead: (id) => request(`/reminders/${id}/read`, { method: "PATCH" }),
  triggerReminderCheck: (thresholdMinutes = null) =>
    request(`/reminders/check${buildQuery({ threshold_minutes: thresholdMinutes })}`, {
      method: "POST",
    }),
  getInsights: (payload) => request("/insights", { method: "POST", body: payload }),
  getSummary: (payload = { prompt_type: "summary", order_limit: 5 }) =>
    request("/ai/summary", { method: "POST", body: payload }),
  getRecommendations: (months = 2, focus = null, prompt_type = "insights", order_limit = 5) =>
    request(`/ai/recommendations${buildQuery({ prompt_type, months, order_limit, focus })}`),
  aiChat: (messages, months = 2) =>
    request("/ai/chat", { method: "POST", body: { messages, months } }),
  predictDemand: (payload = {}) =>
    request("/ai/predictions/demand", { method: "POST", body: payload }),
};
