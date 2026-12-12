/**
 * Client-side application state (auth session, single-restaurant cart, filters).
 */

const TOKEN_KEY = "campusbite_token";
const REFRESH_KEY = "campusbite_refresh_token";
const USER_KEY = "campusbite_user";
const CART_KEY = "campusbite_cart";

function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export const state = {
  token: localStorage.getItem(TOKEN_KEY) || null,
  refreshToken: localStorage.getItem(REFRESH_KEY) || null,
  user: readJson(USER_KEY, null),
  cart: readJson(CART_KEY, { restaurantId: null, restaurantName: null, items: [] }),
  restaurants: [],
  selectedRestaurant: null,
  selectedMenu: [],
  selectedReviews: [],
  dashboard: null,
  reminders: [],
  deliveryAvailability: [],
  insights: null,
  aiChat: null,
  demandForecast: null,
  filters: {
    status: "",
    payment_status: "",
    return_status: "",
    date_from: "",
    date_to: "",
    sort: "placed_at_desc",
    search: "",
  },
  adminTab: "orders",
};

export function saveAuth(token, user, refreshToken = null) {
  state.token = token;
  state.user = user;
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
  if (refreshToken) {
    state.refreshToken = refreshToken;
    localStorage.setItem(REFRESH_KEY, refreshToken);
  }
}

export function updateStoredUser(user) {
  state.user = user;
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuth() {
  state.token = null;
  state.refreshToken = null;
  state.user = null;
  state.dashboard = null;
  state.reminders = [];
  state.insights = null;
  state.aiChat = null;
  state.demandForecast = null;
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(REFRESH_KEY);
  localStorage.removeItem(USER_KEY);
}

export function saveCart() {
  localStorage.setItem(CART_KEY, JSON.stringify(state.cart));
}

export function clearCart() {
  state.cart = { restaurantId: null, restaurantName: null, items: [] };
  saveCart();
}

export function getCartCount() {
  return state.cart.items.reduce((sum, item) => sum + item.quantity, 0);
}

export function getCartSubtotal() {
  return state.cart.items.reduce((sum, item) => sum + item.price * item.quantity, 0);
}
