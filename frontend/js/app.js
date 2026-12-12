/**
 * CampusBite Vanilla JS Frontend Application
 */

import { api } from "./api.js";
import { clientLogger, installGlobalErrorHandlers } from "./logger.js";
import {
  clearAuth,
  clearCart,
  getCartCount,
  getCartSubtotal,
  saveAuth,
  saveCart,
  state,
  updateStoredUser,
} from "./state.js";
import {
  closeModal,
  escapeHtml,
  formatDateTime,
  formatINR,
  formatStatusLabel,
  openModal,
  renderAvatar,
  renderOrderStepper,
  showToast,
  statusBadgeClass,
} from "./ui.js";

const PRESET_AVATARS = [
  "https://api.dicebear.com/9.x/thumbs/svg?seed=Campus1",
  "https://api.dicebear.com/9.x/thumbs/svg?seed=Campus2",
  "https://api.dicebear.com/9.x/thumbs/svg?seed=Campus3",
  "https://api.dicebear.com/9.x/thumbs/svg?seed=Campus4",
];

let bellOpen = false;
let reminderTimer = null;

function currentPath() {
  return window.location.pathname || "/";
}

export function navigate(path) {
  if (currentPath() !== path) {
    window.history.pushState({}, "", path);
  }
  bellOpen = false;
  renderApp();
}

function unwrapItems(res) {
  if (Array.isArray(res)) return res;
  return (res && res.items) || [];
}

function getCuisineEmoji(cuisine = "") {
  const c = cuisine.toLowerCase();
  if (c.includes("cafe") || c.includes("coffee") || c.includes("bakery")) return "☕";
  if (c.includes("wrap") || c.includes("healthy") || c.includes("bowl")) return "🥗";
  if (c.includes("indian") || c.includes("spice")) return "🍛";
  return "🍽️";
}

/* ==================== TOPBAR & SHELL ==================== */

function renderTopbar() {
  const topbar = document.getElementById("topbar");
  const path = currentPath();
  const user = state.user;
  const cartCount = getCartCount();
  const showBell = user && (user.role === "restaurant_owner" || user.role === "admin");
  const unreadCount = (state.reminders || []).filter((r) => !r.is_read).length;

  const userArea = user
    ? `
      ${
        showBell
          ? `<div class="bell-wrapper">
               <button type="button" class="bell-btn" id="bell-toggle-btn" title="Order Reminders">
                 🔔
                 ${unreadCount > 0 ? `<span class="bell-badge">${unreadCount}</span>` : ""}
               </button>
               ${bellOpen ? renderBellDropdown() : ""}
             </div>`
          : ""
      }
      <div class="user-chip" id="open-profile-btn" title="Edit Profile & Avatar">
        ${renderAvatar(user)}
        <span class="user-chip-name">${escapeHtml(user.full_name)}</span>
        <span class="role-pill">${escapeHtml(formatStatusLabel(user.role))}</span>
      </div>
      <button type="button" class="btn btn-outline btn-sm" id="logout-btn">Logout</button>
    `
    : `
      <button type="button" class="btn btn-outline btn-sm" id="nav-login-btn">Login</button>
      <button type="button" class="btn btn-primary btn-sm" id="nav-signup-btn">Sign Up</button>
    `;

  const showCartBtn = !user || user.role === "customer";

  topbar.innerHTML = `
    <div class="topbar-inner">
      <div class="brand" id="brand-home-btn" role="button" tabindex="0">
        <div class="brand-mark">CB</div>
        <div>
          <span class="brand-title">CampusBite</span>
          <span class="brand-sub">Campus Ordering & Delivery</span>
        </div>
      </div>

      <nav class="nav-links">
        <button type="button" class="nav-btn ${path === "/" || path.startsWith("/restaurants/") ? "active" : ""}" id="nav-explore-btn">
          Explore Restaurants
        </button>
        <button type="button" class="nav-btn ${path === "/dashboard" ? "active" : ""}" id="nav-dashboard-btn">
          Dashboard
        </button>
      </nav>

      <div class="topbar-right">
        ${
          showCartBtn
            ? `<button type="button" class="btn btn-outline btn-sm" id="open-cart-btn">
                 🛒 Cart (${cartCount})
               </button>`
            : ""
        }
        ${userArea}
      </div>
    </div>
  `;

  document.getElementById("brand-home-btn")?.addEventListener("click", () => navigate("/"));
  document.getElementById("nav-explore-btn")?.addEventListener("click", () => navigate("/"));
  document.getElementById("nav-dashboard-btn")?.addEventListener("click", () => navigate("/dashboard"));
  document.getElementById("open-cart-btn")?.addEventListener("click", openCartDrawer);
  document.getElementById("nav-login-btn")?.addEventListener("click", () => navigate("/login"));
  document.getElementById("nav-signup-btn")?.addEventListener("click", () => navigate("/signup"));
  document.getElementById("logout-btn")?.addEventListener("click", handleLogout);
  document.getElementById("open-profile-btn")?.addEventListener("click", openProfileModal);
  document.getElementById("bell-toggle-btn")?.addEventListener("click", async (e) => {
    e.stopPropagation();
    bellOpen = !bellOpen;
    if (bellOpen) {
      try {
        state.reminders = unwrapItems(await api.getReminders());
      } catch (err) {
        showToast(err.message, "error");
      }
    }
    renderTopbar();
  });

  if (bellOpen) {
    attachBellDropdownEvents();
  }
}

function renderBellDropdown() {
  const reminders = state.reminders || [];
  const itemsHtml = reminders.length
    ? reminders
        .map(
          (r) => `
          <div class="reminder-item ${r.is_read ? "" : "unread"}">
            <div class="row-between" style="margin-bottom:4px;">
              <strong style="font-size:0.8rem;">${escapeHtml(r.restaurant_name || "Restaurant")}</strong>
              <span class="muted" style="font-size:0.74rem;">${escapeHtml(formatDateTime(r.created_at))}</span>
            </div>
            <p style="margin:0 0 6px;font-size:0.82rem;">${escapeHtml(r.message)}</p>
            <div class="row-gap">
              <button type="button" class="btn btn-outline btn-sm bell-view-order-btn" data-order-id="${escapeHtml(r.order_id)}">View Order</button>
              ${
                r.is_read
                  ? `<span class="badge badge-neutral">Read</span>`
                  : `<button type="button" class="btn btn-outline btn-sm mark-reminder-btn" data-id="${r.id}">Mark as Read</button>`
              }
            </div>
          </div>
        `
        )
        .join("")
    : `<p class="muted" style="margin:8px 0;">No stale order reminders right now.</p>`;

  return `
    <div class="bell-dropdown" id="bell-dropdown">
      <div class="row-between" style="margin-bottom:10px;">
        <strong>Stale Order Nudges</strong>
        <button type="button" class="btn btn-outline btn-sm" id="check-stale-now-btn">Check Now</button>
      </div>
      ${itemsHtml}
    </div>
  `;
}

function attachBellDropdownEvents() {
  document.getElementById("check-stale-now-btn")?.addEventListener("click", async () => {
    try {
      const created = await api.triggerReminderCheck();
      state.reminders = unwrapItems(await api.getReminders());
      showToast(
        created.length ? `Created ${created.length} new reminder(s).` : "No newly stalled orders found.",
        "info"
      );
      renderTopbar();
      if (currentPath() === "/dashboard") renderDashboardView();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.querySelectorAll(".bell-view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      navigate(`/orders/${btn.getAttribute("data-order-id")}`);
    });
  });

  document.querySelectorAll(".mark-reminder-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const id = btn.getAttribute("data-id");
      try {
        await api.markReminderRead(id);
        state.reminders = unwrapItems(await api.getReminders());
        renderTopbar();
        if (currentPath() === "/dashboard") loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

async function handleLogout() {
  try {
    if (state.token) {
      await api.logout(state.refreshToken);
    }
  } catch {
    // Proceed with local logout even if token already expired
  }
  clientLogger.info("User logged out");
  clearAuth();
  showToast("Logged out successfully.");
  navigate("/");
}

/* ==================== EXPLORE RESTAURANTS & MENU ==================== */

async function renderExploreView() {
  const main = document.getElementById("main-content");
  main.innerHTML = `
    <section class="hero">
      <div>
        <h1>Fresh campus meals, delivered right to your hostel or lab.</h1>
        <p>Browse campus kitchens, order from a single restaurant cart, pay with dummy UPI/Wallet/COD, and get AI order insights powered by Gemini.</p>
      </div>
      <div class="row-gap">
        ${
          state.user
            ? `<button type="button" class="btn btn-primary" id="hero-dash-btn">Go to My Dashboard</button>`
            : `<button type="button" class="btn btn-primary" id="hero-login-btn">Sign In / Demo Accounts</button>`
        }
      </div>
    </section>

    <div class="filter-bar" id="explore-filters">
      <div>
        <label for="rest-search">Search Kitchens</label>
        <input id="rest-search" type="search" placeholder="Spice Junction, Cafe, Wrap..." />
      </div>
      <div>
        <label for="rest-cuisine">Cuisine</label>
        <input id="rest-cuisine" type="text" placeholder="Indian, Cafe, Healthy..." />
      </div>
      <div>
        <label for="rest-open-only">Availability</label>
        <select id="rest-open-only">
          <option value="false">All Restaurants</option>
          <option value="true">Open Now Only</option>
        </select>
      </div>
      <div style="display:flex;align-items:flex-end;">
        <button type="button" class="btn btn-secondary" id="apply-rest-filter-btn" style="width:100%;">Search</button>
      </div>
    </div>

    <div id="restaurants-grid" class="grid-3">
      <div class="card">Loading campus restaurants...</div>
    </div>
  `;

  document.getElementById("hero-dash-btn")?.addEventListener("click", () => navigate("/dashboard"));
  document.getElementById("hero-login-btn")?.addEventListener("click", () => navigate("/login"));
  document.getElementById("apply-rest-filter-btn")?.addEventListener("click", loadRestaurantsGrid);
  document.getElementById("rest-search")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") loadRestaurantsGrid();
  });

  await loadRestaurantsGrid();
}

async function loadRestaurantsGrid() {
  const grid = document.getElementById("restaurants-grid");
  if (!grid) return;

  const search = document.getElementById("rest-search")?.value || "";
  const cuisine = document.getElementById("rest-cuisine")?.value || "";
  const only_open = document.getElementById("rest-open-only")?.value === "true";

  try {
    const restaurants = unwrapItems(await api.listRestaurants({ search, cuisine, only_open }));
    state.restaurants = restaurants;
    if (!restaurants.length) {
      grid.innerHTML = `<div class="card"><p class="muted">No restaurants match your filter.</p></div>`;
      return;
    }

    grid.innerHTML = restaurants
      .map(
        (r) => `
        <article class="card">
          <div class="restaurant-banner">
            <span class="restaurant-icon">${getCuisineEmoji(r.cuisine)}</span>
            <span class="badge ${r.is_open ? "badge-success" : "badge-danger"}">
              ${r.is_open ? "Open Now" : "Closed"}
            </span>
          </div>
          <div class="row-between" style="margin-bottom:6px;">
            <h3 style="margin:0;">${escapeHtml(r.name)}</h3>
            <span class="badge badge-info">${
              r.avg_rating ? `★ ${r.avg_rating} (${r.review_count})` : "New"
            }</span>
          </div>
          <p class="muted" style="margin:0 0 10px;">${escapeHtml(r.description || "")}</p>
          <div class="row-between muted" style="font-size:0.8rem;margin-bottom:14px;">
            <span>${escapeHtml(r.cuisine)} &middot; ~${r.prep_time_minutes} min</span>
            <span>${escapeHtml(r.address)}</span>
          </div>
          <button type="button" class="btn btn-primary view-menu-btn" data-id="${escapeHtml(r.id)}" style="width:100%;">
            Browse Menu
          </button>
        </article>
      `
      )
      .join("");

    grid.querySelectorAll(".view-menu-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        navigate(`/restaurants/${btn.getAttribute("data-id")}`);
      });
    });
  } catch (err) {
    grid.innerHTML = `<div class="card"><p class="muted">${escapeHtml(err.message)}</p></div>`;
  }
}

async function renderRestaurantDetailView(restaurantId) {
  const main = document.getElementById("main-content");
  main.innerHTML = `<div class="card">Loading menu...</div>`;

  try {
    const [restaurantsRes, menuRes, reviewsRes] = await Promise.all([
      state.restaurants.length ? Promise.resolve(state.restaurants) : api.listRestaurants(),
      api.getMenu(restaurantId),
      api.getRestaurantReviews(restaurantId),
    ]);
    const restaurants = unwrapItems(restaurantsRes);
    const menu = unwrapItems(menuRes);
    const reviews = unwrapItems(reviewsRes);
    state.restaurants = restaurants;
    const restaurant = restaurants.find((r) => r.id === restaurantId);
    if (!restaurant) {
      main.innerHTML = `<div class="card"><h3>Restaurant not found</h3><button class="btn btn-outline" id="back-home-btn">Back to Restaurants</button></div>`;
      document.getElementById("back-home-btn")?.addEventListener("click", () => navigate("/"));
      return;
    }

    state.selectedRestaurant = restaurant;
    state.selectedMenu = menu;
    state.selectedReviews = reviews;
    paintRestaurantDetail(restaurant, menu, reviews);
  } catch (err) {
    main.innerHTML = `<div class="card"><p>${escapeHtml(err.message)}</p></div>`;
  }
}

function paintRestaurantDetail(restaurant, menu, reviews) {
  const main = document.getElementById("main-content");
  const categories = [...new Set(menu.map((m) => m.category))];

  main.innerHTML = `
    <div style="margin-bottom:16px;">
      <button type="button" class="btn btn-outline btn-sm" id="back-explore-btn">&larr; All Restaurants</button>
    </div>

    <div class="card" style="margin-bottom:22px;">
      <div class="row-between">
        <div>
          <div class="row-gap">
            <h1 style="margin:0;">${getCuisineEmoji(restaurant.cuisine)} ${escapeHtml(restaurant.name)}</h1>
            <span class="badge ${restaurant.is_open ? "badge-success" : "badge-danger"}">
              ${restaurant.is_open ? "Open" : "Closed"}
            </span>
          </div>
          <p class="muted" style="margin:6px 0 4px;">${escapeHtml(restaurant.description || "")}</p>
          <p class="muted" style="margin:0;font-size:0.82rem;">
            ${escapeHtml(restaurant.cuisine)} &middot; ${escapeHtml(restaurant.address)} &middot; Prep ~${restaurant.prep_time_minutes} min
          </p>
        </div>
        <div style="text-align:right;">
          <div class="badge badge-info" style="font-size:0.9rem;padding:6px 12px;">
            ${restaurant.avg_rating ? `★ ${restaurant.avg_rating} (${restaurant.review_count} reviews)` : "No reviews yet"}
          </div>
        </div>
      </div>
    </div>

    <div class="filter-bar">
      <div>
        <label for="menu-category-filter">Category</label>
        <select id="menu-category-filter">
          <option value="">All Categories</option>
          ${categories.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label for="menu-veg-filter">Dietary</label>
        <select id="menu-veg-filter">
          <option value="">Veg & Non-Veg</option>
          <option value="true">Pure Veg Only</option>
          <option value="false">Non-Veg Only</option>
        </select>
      </div>
    </div>

    <div id="menu-items-grid" class="grid-3" style="margin-bottom:32px;"></div>

    <section class="card">
      <h3 style="margin-top:0;">Verified Customer Reviews (${reviews.length})</h3>
      ${
        reviews.length
          ? reviews
              .map(
                (rev) => `
              <div style="border-top:1px solid var(--border);padding:12px 0;">
                <div class="row-between">
                  <strong>${escapeHtml(rev.customer_name || "Customer")}</strong>
                  <span class="badge badge-warning">★ ${rev.rating}/5</span>
                </div>
                <p style="margin:6px 0 2px;">${escapeHtml(rev.comment || "Rated order.")}</p>
                <span class="muted" style="font-size:0.76rem;">${escapeHtml(formatDateTime(rev.created_at))}</span>
              </div>
            `
              )
              .join("")
          : `<p class="muted">No reviews submitted yet for this restaurant.</p>`
      }
    </section>
  `;

  document.getElementById("back-explore-btn")?.addEventListener("click", () => navigate("/"));
  const catSel = document.getElementById("menu-category-filter");
  const vegSel = document.getElementById("menu-veg-filter");

  const renderFilteredMenu = () => {
    const cat = catSel.value;
    const veg = vegSel.value;
    const filtered = menu.filter((item) => {
      if (cat && item.category !== cat) return false;
      if (veg === "true" && !item.is_veg) return false;
      if (veg === "false" && item.is_veg) return false;
      return true;
    });

    const grid = document.getElementById("menu-items-grid");
    if (!filtered.length) {
      grid.innerHTML = `<div class="card"><p class="muted">No menu items match these filters.</p></div>`;
      return;
    }

    const canOrder = (!state.user || state.user.role === "customer") && restaurant.is_open;
    grid.innerHTML = filtered
      .map(
        (item) => `
        <article class="card" style="display:flex;flex-direction:column;justify-content:space-between;">
          <div>
            <div class="row-between" style="margin-bottom:6px;">
              <div class="row-gap">
                <span class="veg-dot ${item.is_veg ? "" : "nonveg"}" title="${item.is_veg ? "Veg" : "Non-Veg"}"></span>
                <span class="badge badge-neutral">${escapeHtml(item.category)}</span>
              </div>
              ${item.is_available ? "" : `<span class="badge badge-danger">Unavailable</span>`}
            </div>
            <h4 style="margin:6px 0;">${escapeHtml(item.name)}</h4>
            <p class="muted" style="margin:0 0 12px;">${escapeHtml(item.description || "")}</p>
          </div>
          <div class="row-between" style="margin-top:8px;">
            <strong style="font-size:1.05rem;">${formatINR(item.price)}</strong>
            <button
              type="button"
              class="btn btn-primary btn-sm add-cart-btn"
              data-id="${escapeHtml(item.id)}"
              ${!item.is_available || !canOrder ? "disabled" : ""}
            >
              ${item.is_available ? "+ Add to Cart" : "Sold Out"}
            </button>
          </div>
        </article>
      `
      )
      .join("");

    grid.querySelectorAll(".add-cart-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const item = menu.find((m) => m.id === btn.getAttribute("data-id"));
        if (item) addToCart(restaurant, item);
      });
    });
  };

  catSel.addEventListener("change", renderFilteredMenu);
  vegSel.addEventListener("change", renderFilteredMenu);
  renderFilteredMenu();
}

/* ==================== SINGLE-RESTAURANT CART & DUMMY PAYMENT ==================== */

function addToCart(restaurant, menuItem) {
  if (state.user && state.user.role !== "customer") {
    showToast("Only customer accounts can add items and place orders.", "error");
    return;
  }

  if (state.cart.items.length > 0 && state.cart.restaurantId !== restaurant.id) {
    openModal(`
      <h3 style="margin-top:0;">Switch Restaurant Cart?</h3>
      <p>Your cart currently has items from <strong>${escapeHtml(state.cart.restaurantName)}</strong>. CampusBite allows one restaurant per order.</p>
      <p class="muted">Clear your existing cart and add <strong>${escapeHtml(menuItem.name)}</strong> from <strong>${escapeHtml(restaurant.name)}</strong>?</p>
      <div class="row-gap" style="justify-content:flex-end;margin-top:16px;">
        <button type="button" class="btn btn-outline" id="cancel-switch-cart">Keep Current Cart</button>
        <button type="button" class="btn btn-primary" id="confirm-switch-cart">Clear & Add Item</button>
      </div>
    `);
    document.getElementById("cancel-switch-cart")?.addEventListener("click", closeModal);
    document.getElementById("confirm-switch-cart")?.addEventListener("click", () => {
      clearCart();
      closeModal();
      commitCartItem(restaurant, menuItem);
    });
    return;
  }

  commitCartItem(restaurant, menuItem);
}

function commitCartItem(restaurant, menuItem) {
  state.cart.restaurantId = restaurant.id;
  state.cart.restaurantName = restaurant.name;
  const existing = state.cart.items.find((i) => i.menu_item_id === menuItem.id);
  if (existing) {
    existing.quantity += 1;
  } else {
    state.cart.items.push({
      menu_item_id: menuItem.id,
      name: menuItem.name,
      price: Number(menuItem.price),
      quantity: 1,
      is_veg: menuItem.is_veg,
    });
  }
  saveCart();
  renderTopbar();
  showToast(`Added ${menuItem.name} to cart`, "success");
}

function openCartDrawer() {
  const drawer = document.getElementById("cart-drawer");
  const backdrop = document.getElementById("drawer-backdrop");
  drawer.classList.remove("hidden");
  backdrop.classList.remove("hidden");
  renderCartDrawer();
}

function closeCartDrawer() {
  document.getElementById("cart-drawer")?.classList.add("hidden");
  document.getElementById("drawer-backdrop")?.classList.add("hidden");
}

function renderCartDrawer() {
  const drawer = document.getElementById("cart-drawer");
  const cart = state.cart;
  const subtotal = getCartSubtotal();

  drawer.innerHTML = `
    <div class="row-between" style="margin-bottom:16px;">
      <h3 style="margin:0;">Your Order Cart</h3>
      <button type="button" class="btn btn-outline btn-sm" id="close-cart-btn">Close</button>
    </div>
    ${
      cart.items.length === 0
        ? `<p class="muted">Your cart is empty. Browse campus restaurants to add food items.</p>`
        : `
        <div class="badge badge-info" style="margin-bottom:12px;">
          From: ${escapeHtml(cart.restaurantName)}
        </div>
        <div style="flex:1;">
          ${cart.items
            .map(
              (item) => `
              <div class="row-between" style="padding:10px 0;border-bottom:1px solid var(--border);">
                <div>
                  <strong style="font-size:0.9rem;">${escapeHtml(item.name)}</strong>
                  <div class="muted" style="font-size:0.8rem;">${formatINR(item.price)} each</div>
                </div>
                <div class="row-gap">
                  <button type="button" class="btn btn-outline btn-sm cart-dec-btn" data-id="${escapeHtml(item.menu_item_id)}">-</button>
                  <strong>${item.quantity}</strong>
                  <button type="button" class="btn btn-outline btn-sm cart-inc-btn" data-id="${escapeHtml(item.menu_item_id)}">+</button>
                </div>
              </div>
            `
            )
            .join("")}
        </div>
        <div style="margin-top:16px;">
          <div class="row-between" style="margin-bottom:14px;font-size:1.05rem;">
            <strong>Subtotal</strong>
            <strong>${formatINR(subtotal)}</strong>
          </div>
          <form id="checkout-form">
            <div class="form-group">
              <label for="checkout-address">Campus Delivery Address</label>
              <input id="checkout-address" required minlength="4" placeholder="e.g. Hostel H3, Room 214" />
            </div>
            <div class="form-group">
              <label for="checkout-notes">Cooking / Delivery Notes (optional)</label>
              <textarea id="checkout-notes" rows="2" placeholder="e.g. Make it spicy, call at gate"></textarea>
            </div>
            <button type="submit" class="btn btn-primary" style="width:100%;">
              ${state.user ? "Place Order & Pay" : "Sign In to Place Order"}
            </button>
          </form>
          <button type="button" class="btn btn-outline btn-sm" id="clear-cart-btn" style="width:100%;margin-top:8px;">
            Clear Cart
          </button>
        </div>
      `
    }
  `;

  document.getElementById("close-cart-btn")?.addEventListener("click", closeCartDrawer);
  document.getElementById("clear-cart-btn")?.addEventListener("click", () => {
    clearCart();
    renderCartDrawer();
    renderTopbar();
  });

  drawer.querySelectorAll(".cart-inc-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const it = state.cart.items.find((i) => i.menu_item_id === btn.getAttribute("data-id"));
      if (it) it.quantity += 1;
      saveCart();
      renderCartDrawer();
      renderTopbar();
    });
  });

  drawer.querySelectorAll(".cart-dec-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-id");
      const idx = state.cart.items.findIndex((i) => i.menu_item_id === id);
      if (idx >= 0) {
        state.cart.items[idx].quantity -= 1;
        if (state.cart.items[idx].quantity <= 0) state.cart.items.splice(idx, 1);
        if (state.cart.items.length === 0) clearCart();
        else saveCart();
      }
      renderCartDrawer();
      renderTopbar();
    });
  });

  document.getElementById("checkout-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.user) {
      closeCartDrawer();
      showToast("Please sign in as a customer to place your order.", "info");
      navigate("/login");
      return;
    }
    const address = document.getElementById("checkout-address").value.trim();
    const notes = document.getElementById("checkout-notes").value.trim();
    try {
      const order = await api.createOrder({
        restaurant_id: state.cart.restaurantId,
        delivery_address: address,
        notes: notes || null,
        items: state.cart.items.map((i) => ({
          menu_item_id: i.menu_item_id,
          quantity: i.quantity,
        })),
      });
      clearCart();
      closeCartDrawer();
      renderTopbar();
      openDummyPaymentModal(order);
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function openDummyPaymentModal(order) {
  openModal(`
    <h3 style="margin-top:0;">Complete Dummy Payment</h3>
    <p class="muted">Order #${escapeHtml(String(order.id).slice(0, 8))} &middot; Total: <strong>${formatINR(order.subtotal)}</strong></p>
    <p class="muted" style="font-size:0.82rem;">CampusBite uses a dummy payment gateway (<code>POST /payment</code>) and writes a charge entry to <code>payment_ledger</code>.</p>
    <form id="dummy-payment-form">
      <div class="form-group">
        <label for="pay-method">Select Payment Method</label>
        <select id="pay-method">
          <option value="upi">UPI (Instant)</option>
          <option value="wallet">Campus Wallet</option>
          <option value="cod">Cash on Delivery (COD)</option>
        </select>
      </div>
      <div class="row-gap" style="justify-content:flex-end;">
        <button type="button" class="btn btn-outline" id="pay-later-btn">Pay Later</button>
        <button type="submit" class="btn btn-success">Confirm & Pay ${formatINR(order.subtotal)}</button>
      </div>
    </form>
  `);

  document.getElementById("pay-later-btn")?.addEventListener("click", () => {
    closeModal();
    navigate("/dashboard");
  });

  document.getElementById("dummy-payment-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const method = document.getElementById("pay-method").value;
    try {
      const res = await api.payOrder({ order_id: order.id, method });
      closeModal();
      showToast(res.message, "success");
      navigate("/dashboard");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

/* ==================== AUTHENTICATION VIEWS ==================== */

function renderLoginView() {
  const main = document.getElementById("main-content");
  main.innerHTML = `
    <div class="card auth-card">
      <h2 style="margin-top:0;">Sign In to CampusBite</h2>
      <p class="muted">One unified <code>/dashboard</code> adapts to your role automatically.</p>
      <form id="login-form">
        <div class="form-group">
          <label for="login-email">Email</label>
          <input id="login-email" type="email" required placeholder="customer@campusbite.edu" />
        </div>
        <div class="form-group">
          <label for="login-password">Password</label>
          <input id="login-password" type="password" required placeholder="••••••••" />
        </div>
        <button type="submit" class="btn btn-primary" style="width:100%;">Login</button>
      </form>

      <div style="margin-top:20px;padding-top:16px;border-top:1px solid var(--border);">
        <strong style="font-size:0.84rem;">Quick Demo Login (Password: Campus123!)</strong>
        <div class="demo-grid">
          <button type="button" class="btn btn-outline btn-sm demo-fill-btn" data-email="customer@campusbite.edu">Customer (Aarav)</button>
          <button type="button" class="btn btn-outline btn-sm demo-fill-btn" data-email="owner.spice@campusbite.edu">Owner (Spice Junction)</button>
          <button type="button" class="btn btn-outline btn-sm demo-fill-btn" data-email="driver1@campusbite.edu">Delivery (Rohan)</button>
          <button type="button" class="btn btn-outline btn-sm demo-fill-btn" data-email="admin@campusbite.edu">Admin</button>
        </div>
      </div>

      <p class="muted" style="margin-top:16px;text-align:center;">
        New to CampusBite? <button type="button" class="btn-link" id="goto-signup-btn">Create an account</button>
      </p>
    </div>
  `;

  document.getElementById("goto-signup-btn")?.addEventListener("click", () => navigate("/signup"));
  document.querySelectorAll(".demo-fill-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const email = btn.getAttribute("data-email");
      document.getElementById("login-email").value = email;
      document.getElementById("login-password").value = "Campus123!";
      await performLogin(email, "Campus123!");
    });
  });

  document.getElementById("login-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = document.getElementById("login-email").value.trim();
    const password = document.getElementById("login-password").value;
    await performLogin(email, password);
  });
}

async function performLogin(email, password) {
  try {
    const res = await api.login({ email, password });
    saveAuth(res.access_token, res.user, res.refresh_token);
    clientLogger.info("User signed in", { role: res.user.role });
    showToast(`Welcome back, ${res.user.full_name}!`, "success");
    navigate("/dashboard");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderSignupView() {
  const main = document.getElementById("main-content");
  main.innerHTML = `
    <div class="card auth-card">
      <h2 style="margin-top:0;">Create CampusBite Account</h2>
      <form id="signup-form">
        <div class="form-group">
          <label for="signup-name">Full Name</label>
          <input id="signup-name" required minlength="2" placeholder="Your full name" />
        </div>
        <div class="form-group">
          <label for="signup-email">Email</label>
          <input id="signup-email" type="email" required placeholder="you@campus.edu" />
        </div>
        <div class="form-group">
          <label for="signup-password">Password (min 6 chars)</label>
          <input id="signup-password" type="password" required minlength="6" />
        </div>
        <div class="form-group">
          <label for="signup-role">Role</label>
          <select id="signup-role">
            <option value="customer">Customer</option>
            <option value="restaurant_owner">Restaurant Owner</option>
            <option value="delivery_partner">Delivery Partner</option>
          </select>
        </div>

        <div id="owner-extra-fields" class="hidden" style="padding:12px;background:var(--surface-muted);border-radius:10px;margin-bottom:14px;">
          <div class="form-group">
            <label for="signup-rest-name">Restaurant Name</label>
            <input id="signup-rest-name" placeholder="e.g. Hostel Night Canteen" />
          </div>
          <div class="form-group">
            <label for="signup-rest-cuisine">Cuisine</label>
            <input id="signup-rest-cuisine" value="Multi-Cuisine" />
          </div>
          <div class="form-group" style="margin-bottom:0;">
            <label for="signup-rest-address">Campus Location</label>
            <input id="signup-rest-address" value="Campus Food Court" />
          </div>
        </div>

        <div class="form-group">
          <label for="signup-profile-url">Profile Image URL (optional)</label>
          <input id="signup-profile-url" type="url" placeholder="https://..." />
          <div class="row-gap" style="margin-top:6px;">
            ${PRESET_AVATARS.map(
              (url, idx) =>
                `<button type="button" class="btn btn-outline btn-sm preset-avatar-btn" data-url="${url}">Avatar ${idx + 1}</button>`
            ).join("")}
          </div>
        </div>

        <button type="submit" class="btn btn-primary" style="width:100%;">Create Account</button>
      </form>
      <p class="muted" style="margin-top:14px;text-align:center;">
        Already registered? <button type="button" class="btn-link" id="goto-login-btn">Login</button>
      </p>
    </div>
  `;

  document.getElementById("goto-login-btn")?.addEventListener("click", () => navigate("/login"));
  const roleSelect = document.getElementById("signup-role");
  const ownerFields = document.getElementById("owner-extra-fields");
  roleSelect.addEventListener("change", () => {
    ownerFields.classList.toggle("hidden", roleSelect.value !== "restaurant_owner");
  });

  document.querySelectorAll(".preset-avatar-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("signup-profile-url").value = btn.getAttribute("data-url");
    });
  });

  document.getElementById("signup-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const role = roleSelect.value;
    const payload = {
      full_name: document.getElementById("signup-name").value.trim(),
      email: document.getElementById("signup-email").value.trim(),
      password: document.getElementById("signup-password").value,
      role,
      profile_url: document.getElementById("signup-profile-url").value.trim() || null,
    };
    if (role === "restaurant_owner") {
      payload.restaurant_name = document.getElementById("signup-rest-name").value.trim();
      payload.restaurant_cuisine = document.getElementById("signup-rest-cuisine").value.trim();
      payload.restaurant_address = document.getElementById("signup-rest-address").value.trim();
    }
    try {
      const res = await api.signup(payload);
      saveAuth(res.access_token, res.user, res.refresh_token);
      showToast("Account created!", "success");
      navigate("/dashboard");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

/* ==================== UNIFIED /dashboard VIEW ==================== */

async function renderDashboardView() {
  const main = document.getElementById("main-content");
  if (!state.token || !state.user) {
    main.innerHTML = `
      <div class="card auth-card" style="text-align:center;">
        <h2 style="margin-top:0;">Sign In to Access /dashboard</h2>
        <p class="muted">The server inspects your JWT token on <code>GET /dashboard</code> to serve customer, restaurant owner, delivery partner, or admin data.</p>
        <button type="button" class="btn btn-primary" id="dash-signin-btn">Go to Login</button>
      </div>
    `;
    document.getElementById("dash-signin-btn")?.addEventListener("click", () => navigate("/login"));
    return;
  }

  main.innerHTML = `<div class="card">Loading your ${escapeHtml(formatStatusLabel(state.user.role))} dashboard...</div>`;
  await loadDashboardData();
}

async function loadDashboardData() {
  try {
    const data = await api.getDashboard(state.filters);
    state.dashboard = data;
    state.user = data.user;
    updateStoredUser(data.user);
    if (data.reminders) state.reminders = data.reminders;
    if (data.role === "restaurant_owner" || data.role === "admin") {
      try {
        state.deliveryAvailability = unwrapItems(await api.getDeliveryAvailability());
      } catch {
        state.deliveryAvailability = [];
      }
    }
    renderTopbar();
    paintDashboard(data);
  } catch (err) {
    if (err.status === 401) {
      navigate("/login");
      return;
    }
    const main = document.getElementById("main-content");
    if (main) {
      main.innerHTML = `<div class="card"><p>${escapeHtml(err.message)}</p></div>`;
    }
  }
}

function renderFilterBar() {
  const f = state.filters;
  const statuses = [
    "pending",
    "placed",
    "accepted",
    "preparing",
    "ready",
    "assigned",
    "out_for_delivery",
    "delivered",
    "cancelled",
  ];
  return `
    <div class="filter-bar">
      <div>
        <label for="f-status">Order Status</label>
        <select id="f-status">
          <option value="">All Statuses</option>
          ${statuses
            .map(
              (s) =>
                `<option value="${s}" ${f.status === s ? "selected" : ""}>${escapeHtml(formatStatusLabel(s))}</option>`
            )
            .join("")}
        </select>
      </div>
      <div>
        <label for="f-payment">Payment</label>
        <select id="f-payment">
          <option value="">All Payments</option>
          ${["unpaid", "paid", "refunded", "refund_rejected"]
            .map(
              (p) =>
                `<option value="${p}" ${f.payment_status === p ? "selected" : ""}>${escapeHtml(formatStatusLabel(p))}</option>`
            )
            .join("")}
        </select>
      </div>
      <div>
        <label for="f-return">Return / Refund</label>
        <select id="f-return">
          <option value="">All</option>
          ${["none", "requested", "approved", "rejected"]
            .map(
              (r) =>
                `<option value="${r}" ${f.return_status === r ? "selected" : ""}>${escapeHtml(formatStatusLabel(r))}</option>`
            )
            .join("")}
        </select>
      </div>
      <div>
        <label for="f-date-from">From Date</label>
        <input id="f-date-from" type="date" value="${escapeHtml(f.date_from)}" />
      </div>
      <div>
        <label for="f-date-to">To Date</label>
        <input id="f-date-to" type="date" value="${escapeHtml(f.date_to)}" />
      </div>
      <div>
        <label for="f-sort">Sort By</label>
        <select id="f-sort">
          <option value="placed_at_desc" ${f.sort === "placed_at_desc" ? "selected" : ""}>Newest First</option>
          <option value="placed_at_asc" ${f.sort === "placed_at_asc" ? "selected" : ""}>Oldest First</option>
          <option value="subtotal_desc" ${f.sort === "subtotal_desc" ? "selected" : ""}>Amount High-Low</option>
          <option value="subtotal_asc" ${f.sort === "subtotal_asc" ? "selected" : ""}>Amount Low-High</option>
          <option value="updated_at_desc" ${f.sort === "updated_at_desc" ? "selected" : ""}>Recently Updated</option>
        </select>
      </div>
      <div>
        <label for="f-search">Search</label>
        <input id="f-search" type="search" placeholder="Order, dish, address..." value="${escapeHtml(f.search)}" />
      </div>
      <div class="row-gap" style="align-items:flex-end;">
        <button type="button" class="btn btn-primary btn-sm" id="apply-filters-btn">Apply</button>
        <button type="button" class="btn btn-outline btn-sm" id="reset-filters-btn">Reset</button>
      </div>
    </div>
  `;
}

function attachFilterEvents() {
  document.getElementById("apply-filters-btn")?.addEventListener("click", () => {
    state.filters = {
      status: document.getElementById("f-status").value,
      payment_status: document.getElementById("f-payment").value,
      return_status: document.getElementById("f-return").value,
      date_from: document.getElementById("f-date-from").value,
      date_to: document.getElementById("f-date-to").value,
      sort: document.getElementById("f-sort").value,
      search: document.getElementById("f-search").value,
    };
    loadDashboardData();
  });

  document.getElementById("reset-filters-btn")?.addEventListener("click", () => {
    state.filters = {
      status: "",
      payment_status: "",
      return_status: "",
      date_from: "",
      date_to: "",
      sort: "placed_at_desc",
      search: "",
    };
    loadDashboardData();
  });
}

function paintDashboard(data) {
  const main = document.getElementById("main-content");
  const role = data.role;

  const headerHtml = `
    <div class="row-between" style="margin-bottom:18px;">
      <div class="row-gap">
        ${renderAvatar(data.user, true)}
        <div>
          <h1 style="margin:0;font-size:1.5rem;">${escapeHtml(data.user.full_name)}</h1>
          <div class="row-gap" style="margin-top:4px;">
            <span class="role-pill">${escapeHtml(formatStatusLabel(role))} Dashboard</span>
            <span class="muted">${escapeHtml(data.user.email)}</span>
          </div>
        </div>
      </div>
      <div class="row-gap">
        <button type="button" class="btn btn-outline btn-sm" id="refresh-dash-btn">Refresh</button>
      </div>
    </div>
  `;

  if (role === "customer") {
    main.innerHTML = headerHtml + renderCustomerDashboard(data);
    attachFilterEvents();
    attachCustomerEvents(data);
  } else if (role === "restaurant_owner") {
    main.innerHTML = headerHtml + renderOwnerDashboard(data);
    attachFilterEvents();
    attachOwnerEvents(data);
  } else if (role === "delivery_partner") {
    main.innerHTML = headerHtml + renderDeliveryDashboard(data);
    attachFilterEvents();
    attachDeliveryEvents();
  } else {
    main.innerHTML = headerHtml + renderAdminDashboard(data);
    attachFilterEvents();
    attachAdminEvents(data);
  }

  document.getElementById("refresh-dash-btn")?.addEventListener("click", loadDashboardData);
}

/* --- Customer Dashboard --- */

function renderCustomerDashboard(data) {
  const s = data.stats || {};
  const ordersHtml = data.orders.length
    ? data.orders.map((o) => renderCustomerOrderCard(o)).join("")
    : `<div class="card"><p class="muted">No orders found matching these filters.</p></div>`;

  return `
    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">Total Orders</div><div class="kpi-value">${s.total_orders || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Active Orders</div><div class="kpi-value">${s.active_orders || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Delivered</div><div class="kpi-value">${s.delivered_orders || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Spent</div><div class="kpi-value">${formatINR(s.total_spent_inr || 0)}</div></div>
    </div>

    <section class="insights-card">
      <div class="row-between" style="margin-bottom:10px;">
        <div>
          <h3 style="margin:0;">✨ Gemini Order Summaries & Insights</h3>
          <p class="muted" style="margin:2px 0 0;">Summarize your last 5 orders or get personalized campus dish insights (up to 10 requests/hour).</p>
        </div>
        <div class="row-gap">
          <select id="insights-months" style="width:auto;">
            <option value="1">Past 1 Month</option>
            <option value="2" selected>Past 2 Months</option>
            <option value="6">Past 6 Months</option>
          </select>
          <button type="button" class="btn btn-outline btn-sm" id="run-summary-btn">Summarize Last 5 Orders</button>
          <button type="button" class="btn btn-secondary btn-sm" id="run-insights-btn">Get AI Insights</button>
        </div>
      </div>
      <div class="form-group" style="margin-bottom:10px;">
        <input id="insights-focus" placeholder="Optional prompt focus, e.g. What do I order most and what veg snack should I try?" />
      </div>
      <div id="insights-result">${renderInsightsContent(state.insights)}</div>
      <div style="margin-top:12px;padding-top:12px;border-top:1px solid #bfdbfe;">
        <div class="row-gap">
          <input id="ai-chat-input" placeholder="Ask CampusBite AI anything about campus food or your history..." style="flex:1;" />
          <button type="button" class="btn btn-primary btn-sm" id="ai-chat-send-btn">Ask AI</button>
        </div>
        <div id="ai-chat-result" style="margin-top:8px;">${
          state.aiChat
            ? `<div style="background:#fff;border:1px solid #dbeafe;border-radius:10px;padding:10px;font-size:0.86rem;">
                 <strong>AI Reply (${escapeHtml(state.aiChat.source)}):</strong> ${escapeHtml(state.aiChat.reply)}
                 ${
                   state.aiChat.suggested_items && state.aiChat.suggested_items.length
                     ? `<div class="row-gap" style="margin-top:6px;">${state.aiChat.suggested_items
                         .map((s) => `<span class="badge badge-neutral">${escapeHtml(s)}</span>`)
                         .join("")}</div>`
                     : ""
                 }
               </div>`
            : ""
        }</div>
      </div>
    </section>

    <h2 style="margin:0 0 12px;">My Orders (${data.orders.length})</h2>
    ${renderFilterBar()}
    <div style="display:flex;flex-direction:column;gap:14px;">${ordersHtml}</div>
  `;
}

function renderInsightsContent(insights) {
  if (!insights) {
    return `<p class="muted" style="margin:0;">Choose <strong>Summarize Last 5 Orders</strong> or <strong>Get AI Insights</strong> to analyze your order history.</p>`;
  }
  const modeLabel = insights.prompt_type === "summary" ? "Last Orders Summary" : "Personalized Insights";
  return `
    <div style="background:#fff;border:1px solid #dbeafe;border-radius:12px;padding:14px;">
      <div class="row-between" style="margin-bottom:8px;">
        <strong>${modeLabel} (${insights.total_orders} orders &middot; ${formatINR(insights.total_spent_inr)})</strong>
        <div class="row-gap">
          <span class="badge badge-neutral">${escapeHtml(insights.prompt_type || "insights")}</span>
          <span class="badge badge-info">${insights.source === "gemini" ? "Gemini AI" : "Local Analytics"}</span>
        </div>
      </div>
      <p style="margin:0 0 10px;">${escapeHtml(insights.summary)}</p>
      ${
        insights.top_items.length
          ? `<div class="row-gap" style="margin-bottom:10px;">
               <span class="muted">Top Items:</span>
               ${insights.top_items
                 .map((it) => `<span class="badge badge-neutral">${escapeHtml(it.item_name)} (&times;${it.quantity})</span>`)
                 .join("")}
             </div>`
          : ""
      }
      <strong style="font-size:0.86rem;">Suggested For You:</strong>
      <ul style="margin:6px 0 0;padding-left:20px;">
        ${insights.recommendations.map((rec) => `<li>${escapeHtml(rec)}</li>`).join("")}
      </ul>
    </div>
  `;
}

function renderCustomerOrderCard(order) {
  const canPay = order.status === "pending" && order.payment_status === "unpaid";
  const canCancel = order.status === "pending" || order.status === "placed";
  const canReview = order.status === "delivered" && !order.review;
  const canReturn =
    order.status === "delivered" &&
    order.payment_status === "paid" &&
    order.return_status === "none";

  return `
    <article class="card">
      <div class="row-between">
        <div>
          <strong style="font-size:1.02rem;">${escapeHtml(order.restaurant_name || "Restaurant")}</strong>
          <span class="muted" style="margin-left:8px;">#${escapeHtml(String(order.id).slice(0, 8))}</span>
          <div class="muted" style="font-size:0.8rem;">Placed ${escapeHtml(formatDateTime(order.placed_at))} &middot; To: ${escapeHtml(order.delivery_address)}</div>
        </div>
        <div class="row-gap">
          <span class="badge ${statusBadgeClass(order.status)}">${escapeHtml(formatStatusLabel(order.status))}</span>
          <span class="badge ${statusBadgeClass(order.payment_status)}">${escapeHtml(formatStatusLabel(order.payment_status))}</span>
          ${
            order.return_status !== "none"
              ? `<span class="badge ${statusBadgeClass(order.return_status)}">Return: ${escapeHtml(order.return_status)}</span>`
              : ""
          }
          <strong>${formatINR(order.subtotal)}</strong>
        </div>
      </div>

      ${renderOrderStepper(order.status)}

      <div class="muted" style="font-size:0.84rem;margin-bottom:8px;">
        Items: ${order.items.map((i) => `${i.quantity}&times; ${escapeHtml(i.item_name)}`).join(", ")}
        ${order.delivery_partner_name ? ` &middot; Delivery Partner: <strong>${escapeHtml(order.delivery_partner_name)}</strong>` : ""}
      </div>

      ${
        order.review
          ? `<div style="background:var(--surface-muted);padding:8px 12px;border-radius:8px;margin-bottom:8px;font-size:0.84rem;">
               <strong>Your Review:</strong> ★ ${order.review.rating}/5 — ${escapeHtml(order.review.comment)}
             </div>`
          : ""
      }

      ${
        order.return_reason
          ? `<div style="background:var(--warning-soft);padding:8px 12px;border-radius:8px;margin-bottom:8px;font-size:0.84rem;">
               <strong>Return Reason:</strong> ${escapeHtml(order.return_reason)}
             </div>`
          : ""
      }

      <div class="row-gap">
        <button type="button" class="btn btn-outline btn-sm view-order-btn" data-id="${escapeHtml(order.id)}">Track / Details</button>
        ${canPay ? `<button type="button" class="btn btn-success btn-sm cust-pay-btn" data-id="${escapeHtml(order.id)}">Pay Now</button>` : ""}
        ${canCancel ? `<button type="button" class="btn btn-outline btn-sm cust-edit-addr-btn" data-id="${escapeHtml(order.id)}">Edit Address</button>` : ""}
        ${canCancel ? `<button type="button" class="btn btn-danger btn-sm cust-cancel-btn" data-id="${escapeHtml(order.id)}">Cancel Order</button>` : ""}
        ${canReview ? `<button type="button" class="btn btn-primary btn-sm cust-review-btn" data-id="${escapeHtml(order.id)}">Write Review</button>` : ""}
        ${canReturn ? `<button type="button" class="btn btn-outline btn-sm cust-return-btn" data-id="${escapeHtml(order.id)}">Request Return / Refund</button>` : ""}
      </div>
    </article>
  `;
}

function attachCustomerEvents(data) {
  const runCustomerAI = async (promptType) => {
    const months = Number(document.getElementById("insights-months").value || 2);
    const prompt_focus = document.getElementById("insights-focus").value.trim() || null;
    const target = document.getElementById("insights-result");
    target.innerHTML = `<p class="muted">Generating ${escapeHtml(promptType)}...</p>`;
    try {
      const insights = await api.getInsights({
        prompt_type: promptType,
        months,
        order_limit: 5,
        prompt_focus,
      });
      state.insights = insights;
      target.innerHTML = renderInsightsContent(insights);
    } catch (err) {
      target.innerHTML = `<p class="muted">${escapeHtml(err.message)}</p>`;
      showToast(err.message, "error");
    }
  };

  document.getElementById("run-summary-btn")?.addEventListener("click", () => runCustomerAI("summary"));
  document.getElementById("run-insights-btn")?.addEventListener("click", () => runCustomerAI("insights"));

  document.querySelectorAll(".cust-edit-addr-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const order = data.orders.find((o) => o.id === btn.getAttribute("data-id"));
      if (!order) return;
      openModal(`
        <h3 style="margin-top:0;">Update Delivery Address</h3>
        <form id="dash-addr-form">
          <div class="form-group">
            <label for="da-addr">Delivery Address</label>
            <input id="da-addr" required minlength="4" value="${escapeHtml(order.delivery_address)}" />
          </div>
          <div class="form-group">
            <label for="da-notes">Notes (optional)</label>
            <textarea id="da-notes" rows="2">${escapeHtml(order.notes || "")}</textarea>
          </div>
          <div class="row-gap" style="justify-content:flex-end;">
            <button type="button" class="btn btn-outline" id="cancel-da-modal">Cancel</button>
            <button type="submit" class="btn btn-primary">Save Address</button>
          </div>
        </form>
      `);
      document.getElementById("cancel-da-modal")?.addEventListener("click", closeModal);
      document.getElementById("dash-addr-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.updateOrder(order.id, {
            delivery_address: document.getElementById("da-addr").value.trim(),
            notes: document.getElementById("da-notes").value.trim() || null,
          });
          closeModal();
          showToast("Delivery address updated.", "success");
          await loadDashboardData();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  });

  document.getElementById("ai-chat-send-btn")?.addEventListener("click", async () => {
    const input = document.getElementById("ai-chat-input");
    const msg = input ? input.value.trim() : "";
    if (!msg) return;
    const target = document.getElementById("ai-chat-result");
    target.innerHTML = `<p class="muted">Thinking...</p>`;
    try {
      const res = await api.aiChat([{ role: "user", content: msg }], 2);
      state.aiChat = res;
      input.value = "";
      target.innerHTML = `
        <div style="background:#fff;border:1px solid #dbeafe;border-radius:10px;padding:10px;font-size:0.86rem;">
          <strong>AI Reply (${escapeHtml(res.source)}):</strong> ${escapeHtml(res.reply)}
          ${
            res.suggested_items && res.suggested_items.length
              ? `<div class="row-gap" style="margin-top:6px;">${res.suggested_items
                  .map((s) => `<span class="badge badge-neutral">${escapeHtml(s)}</span>`)
                  .join("")}</div>`
              : ""
          }
        </div>
      `;
    } catch (err) {
      target.innerHTML = `<p class="muted">${escapeHtml(err.message)}</p>`;
      showToast(err.message, "error");
    }
  });

  document.querySelectorAll(".view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => navigate(`/orders/${btn.getAttribute("data-id")}`));
  });

  document.querySelectorAll(".cust-pay-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const order = data.orders.find((o) => o.id === btn.getAttribute("data-id"));
      if (order) openDummyPaymentModal(order);
    });
  });

  document.querySelectorAll(".cust-cancel-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.updateOrderStatus(btn.getAttribute("data-id"), "cancelled");
        showToast("Order cancelled.", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.querySelectorAll(".cust-review-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const orderId = btn.getAttribute("data-id");
      openModal(`
        <h3 style="margin-top:0;">Rate Your Order</h3>
        <form id="review-form">
          <div class="form-group">
            <label for="rev-rating">Rating (1 to 5)</label>
            <select id="rev-rating">
              <option value="5">5 - Excellent</option>
              <option value="4">4 - Great</option>
              <option value="3">3 - Good</option>
              <option value="2">2 - Fair</option>
              <option value="1">1 - Poor</option>
            </select>
          </div>
          <div class="form-group">
            <label for="rev-comment">Comment</label>
            <textarea id="rev-comment" rows="3" placeholder="How was the food and delivery?"></textarea>
          </div>
          <div class="row-gap" style="justify-content:flex-end;">
            <button type="button" class="btn btn-outline" id="close-rev-modal">Cancel</button>
            <button type="submit" class="btn btn-primary">Submit Review</button>
          </div>
        </form>
      `);
      document.getElementById("close-rev-modal")?.addEventListener("click", closeModal);
      document.getElementById("review-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.submitReview(orderId, {
            rating: Number(document.getElementById("rev-rating").value),
            comment: document.getElementById("rev-comment").value.trim(),
          });
          closeModal();
          showToast("Thanks for your review!", "success");
          await loadDashboardData();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  });

  document.querySelectorAll(".cust-return-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const orderId = btn.getAttribute("data-id");
      openModal(`
        <h3 style="margin-top:0;">Request Return or Refund</h3>
        <form id="return-form">
          <div class="form-group">
            <label for="return-reason">Reason for Return / Refund</label>
            <textarea id="return-reason" required minlength="4" rows="3" placeholder="e.g. Missing item or cold food"></textarea>
          </div>
          <div class="row-gap" style="justify-content:flex-end;">
            <button type="button" class="btn btn-outline" id="close-ret-modal">Cancel</button>
            <button type="submit" class="btn btn-danger">Submit Request</button>
          </div>
        </form>
      `);
      document.getElementById("close-ret-modal")?.addEventListener("click", closeModal);
      document.getElementById("return-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.requestReturn(orderId, document.getElementById("return-reason").value.trim());
          closeModal();
          showToast("Return/refund request submitted to restaurant.", "success");
          await loadDashboardData();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  });
}

/* --- Restaurant Owner Dashboard --- */

function renderOwnerDashboard(data) {
  const s = data.stats || {};
  const rest = data.restaurants && data.restaurants[0];
  const partners = data.delivery_partners || [];

  const ordersHtml = data.orders.length
    ? data.orders
        .map((order) => {
          const nextMap = {
            placed: [
              { label: "Accept Order", status: "accepted", cls: "btn-success" },
              { label: "Cancel", status: "cancelled", cls: "btn-danger" },
            ],
            accepted: [
              { label: "Start Preparing", status: "preparing", cls: "btn-primary" },
              { label: "Cancel", status: "cancelled", cls: "btn-danger" },
            ],
            preparing: [
              { label: "Mark Ready for Delivery", status: "ready", cls: "btn-secondary" },
              { label: "Cancel", status: "cancelled", cls: "btn-danger" },
            ],
            ready: [
              { label: "Cancel", status: "cancelled", cls: "btn-danger" },
            ],
            assigned: [
              { label: "Out for Delivery", status: "out_for_delivery", cls: "btn-primary" },
              { label: "Cancel", status: "cancelled", cls: "btn-danger" },
            ],
          };
          const actions = nextMap[order.status] || [];
          const canAssign = ["placed", "accepted", "preparing", "ready", "assigned"].includes(order.status);

          return `
            <article class="card">
              <div class="row-between">
                <div>
                  <strong>Order #${escapeHtml(String(order.id).slice(0, 8))}</strong>
                  <span class="muted"> &middot; ${escapeHtml(order.customer_name || "Customer")}</span>
                  <div class="muted" style="font-size:0.8rem;">Placed ${escapeHtml(formatDateTime(order.placed_at))} &middot; ${escapeHtml(order.delivery_address)}</div>
                </div>
                <div class="row-gap">
                  <span class="badge ${statusBadgeClass(order.status)}">${escapeHtml(formatStatusLabel(order.status))}</span>
                  <span class="badge ${statusBadgeClass(order.payment_status)}">${escapeHtml(formatStatusLabel(order.payment_status))}</span>
                  <strong>${formatINR(order.subtotal)}</strong>
                </div>
              </div>

              <p class="muted" style="margin:8px 0;">
                Items: ${order.items.map((i) => `${i.quantity}&times; ${escapeHtml(i.item_name)}`).join(", ")}
                ${order.notes ? `<br/>Note: <em>${escapeHtml(order.notes)}</em>` : ""}
              </p>

              <div class="row-between" style="gap:12px;margin-top:8px;">
                <div class="row-gap">
                  <button type="button" class="btn btn-outline btn-sm view-order-btn" data-id="${escapeHtml(order.id)}">Details</button>
                  ${actions
                    .map(
                      (a) =>
                        `<button type="button" class="btn ${a.cls} btn-sm owner-status-btn" data-id="${escapeHtml(order.id)}" data-status="${a.status}">${a.label}</button>`
                    )
                    .join("")}
                </div>

                ${
                  canAssign
                    ? `<div class="row-gap">
                         <select class="assign-partner-select" data-order-id="${escapeHtml(order.id)}" style="width:auto;">
                           <option value="">Assign Delivery Partner...</option>
                           ${partners
                             .map((p) => {
                               const avail = (state.deliveryAvailability || []).find(
                                 (a) => a.partner && a.partner.id === p.id
                               );
                               const label = avail
                                 ? `${p.full_name} (${avail.active_deliveries} active · ${avail.is_available ? "Available" : "Busy"})`
                                 : p.full_name;
                               return `<option value="${escapeHtml(p.id)}" ${order.delivery_partner_id === p.id ? "selected" : ""}>${escapeHtml(label)}</option>`;
                             })
                             .join("")}
                         </select>
                         <button type="button" class="btn btn-outline btn-sm assign-partner-btn" data-order-id="${escapeHtml(order.id)}">Assign</button>
                       </div>`
                    : `<span class="muted">${order.delivery_partner_name ? `Driver: ${escapeHtml(order.delivery_partner_name)}` : ""}</span>`
                }
              </div>

              ${
                order.return_status === "requested"
                  ? `<div style="margin-top:12px;padding:10px;background:var(--warning-soft);border-radius:10px;">
                       <div class="row-between">
                         <div>
                           <strong>Return/Refund Requested:</strong>
                           <span>${escapeHtml(order.return_reason || "")}</span>
                         </div>
                         <div class="row-gap">
                           <button type="button" class="btn btn-success btn-sm return-decide-btn" data-id="${escapeHtml(order.id)}" data-decision="approved">Approve Refund</button>
                           <button type="button" class="btn btn-danger btn-sm return-decide-btn" data-id="${escapeHtml(order.id)}" data-decision="rejected">Reject</button>
                         </div>
                       </div>
                     </div>`
                  : ""
              }
            </article>
          `;
        })
        .join("")
    : `<div class="card"><p class="muted">No orders match your filter.</p></div>`;

  const menuRows = (data.menu_items || [])
    .map(
      (item) => `
      <tr>
        <td>
          <span class="veg-dot ${item.is_veg ? "" : "nonveg"}"></span>
          <strong>${escapeHtml(item.name)}</strong>
          <div class="muted" style="font-size:0.78rem;">${escapeHtml(item.description || "")}</div>
        </td>
        <td>${escapeHtml(item.category)}</td>
        <td>${formatINR(item.price)}</td>
        <td>
          <span class="badge ${item.is_available ? "badge-success" : "badge-danger"}">
            ${item.is_available ? "Available" : "Hidden"}
          </span>
        </td>
        <td>
          <div class="row-gap">
            <button type="button" class="btn btn-outline btn-sm edit-menu-btn" data-id="${escapeHtml(item.id)}">Edit</button>
            <button type="button" class="btn btn-outline btn-sm toggle-menu-btn" data-id="${escapeHtml(item.id)}" data-avail="${item.is_available}">
              ${item.is_available ? "Mark Sold Out" : "Enable"}
            </button>
            <button type="button" class="btn btn-danger btn-sm del-menu-btn" data-id="${escapeHtml(item.id)}">Delete</button>
          </div>
        </td>
      </tr>
    `
    )
    .join("");

  return `
    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">Incoming Placed</div><div class="kpi-value">${s.incoming_placed || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">In Progress</div><div class="kpi-value">${s.in_progress || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Return Requests</div><div class="kpi-value">${s.pending_returns || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Unread Reminders</div><div class="kpi-value">${s.unread_reminders || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Paid Revenue</div><div class="kpi-value">${formatINR(s.revenue_inr || 0)}</div></div>
    </div>

    ${
      rest
        ? `<div class="card row-between" style="margin-bottom:20px;">
             <div>
               <h3 style="margin:0;">${escapeHtml(rest.name)}</h3>
               <span class="muted">${escapeHtml(rest.cuisine)} &middot; ${escapeHtml(rest.address)}</span>
             </div>
             <div class="row-gap">
               <button type="button" class="btn btn-secondary btn-sm" id="owner-demand-btn">AI Demand Forecast</button>
               <button type="button" class="btn ${rest.is_open ? "btn-outline" : "btn-success"} btn-sm" id="toggle-rest-open-btn">
                 ${rest.is_open ? "Close Kitchen Temporarily" : "Reopen Kitchen"}
               </button>
             </div>
           </div>`
        : ""
    }
    <div id="owner-demand-box">${
      state.demandForecast
        ? `<section class="insights-card">
             <div class="row-between" style="margin-bottom:6px;">
               <strong>Kitchen Demand Forecast &middot; Next 24h (~${state.demandForecast.predicted_orders_next_window} orders)</strong>
               <span class="badge badge-info">${escapeHtml(state.demandForecast.source)}</span>
             </div>
             <p style="margin:0 0 8px;">${escapeHtml(state.demandForecast.forecast_summary)}</p>
             <ul style="margin:0;padding-left:20px;">
               ${state.demandForecast.prep_recommendations.map((t) => `<li>${escapeHtml(t)}</li>`).join("")}
             </ul>
           </section>`
        : ""
    }</div>

    <h2 style="margin:0 0 12px;">Incoming & Active Orders</h2>
    ${renderFilterBar()}
    <div style="display:flex;flex-direction:column;gap:14px;margin-bottom:28px;">${ordersHtml}</div>

    <section class="card">
      <div class="row-between" style="margin-bottom:14px;">
        <h2 style="margin:0;">Menu Management (CRUD)</h2>
        <button type="button" class="btn btn-primary btn-sm" id="add-menu-modal-btn">+ Add Menu Item</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Item</th><th>Category</th><th>Price</th><th>Status</th><th>Actions</th></tr>
          </thead>
          <tbody>${menuRows || `<tr><td colspan="5" class="muted">No menu items yet.</td></tr>`}</tbody>
        </table>
      </div>
    </section>
  `;
}

function attachOwnerEvents(data) {
  const rest = data.restaurants && data.restaurants[0];

  document.getElementById("owner-demand-btn")?.addEventListener("click", async () => {
    try {
      const forecast = await api.predictDemand({});
      state.demandForecast = forecast;
      paintDashboard(data);
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("toggle-rest-open-btn")?.addEventListener("click", async () => {
    if (!rest) return;
    try {
      await api.updateRestaurant(rest.id, { is_open: !rest.is_open });
      showToast(`Restaurant is now ${!rest.is_open ? "Open" : "Closed"}.`, "success");
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.querySelectorAll(".view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => navigate(`/orders/${btn.getAttribute("data-id")}`));
  });

  document.querySelectorAll(".owner-status-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.updateOrderStatus(btn.getAttribute("data-id"), btn.getAttribute("data-status"));
        showToast("Order status updated.", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.querySelectorAll(".assign-partner-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const orderId = btn.getAttribute("data-order-id");
      const select = document.querySelector(`.assign-partner-select[data-order-id="${orderId}"]`);
      if (!select || !select.value) {
        showToast("Please select a delivery partner first.", "error");
        return;
      }
      try {
        await api.assignDeliveryPartner(orderId, select.value);
        showToast("Delivery partner assigned.", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.querySelectorAll(".return-decide-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.decideReturn(btn.getAttribute("data-id"), btn.getAttribute("data-decision"));
        showToast(`Return request ${btn.getAttribute("data-decision")}.`, "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.getElementById("add-menu-modal-btn")?.addEventListener("click", () => {
    if (!rest) return;
    openMenuItemModal(rest.id, null);
  });

  document.querySelectorAll(".edit-menu-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const item = (data.menu_items || []).find((m) => m.id === btn.getAttribute("data-id"));
      if (item && rest) openMenuItemModal(rest.id, item);
    });
  });

  document.querySelectorAll(".toggle-menu-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const isAvail = btn.getAttribute("data-avail") === "true";
      try {
        await api.updateMenuItem(btn.getAttribute("data-id"), { is_available: !isAvail });
        showToast("Menu availability updated.", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.querySelectorAll(".del-menu-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.deleteMenuItem(btn.getAttribute("data-id"));
        showToast("Menu item deleted.", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

function openMenuItemModal(restaurantId, existing) {
  openModal(`
    <h3 style="margin-top:0;">${existing ? "Edit Menu Item" : "Add Menu Item"}</h3>
    <form id="menu-item-form">
      <div class="form-group">
        <label for="mi-name">Dish Name</label>
        <input id="mi-name" required minlength="2" value="${escapeHtml(existing ? existing.name : "")}" />
      </div>
      <div class="grid-2">
        <div class="form-group">
          <label for="mi-category">Category</label>
          <input id="mi-category" required value="${escapeHtml(existing ? existing.category : "Mains")}" />
        </div>
        <div class="form-group">
          <label for="mi-price">Price (INR)</label>
          <input id="mi-price" type="number" step="0.01" min="1" required value="${existing ? existing.price : ""}" />
        </div>
      </div>
      <div class="form-group">
        <label for="mi-desc">Description</label>
        <textarea id="mi-desc" rows="2">${escapeHtml(existing ? existing.description || "" : "")}</textarea>
      </div>
      <div class="grid-2">
        <div class="form-group">
          <label for="mi-veg">Dietary</label>
          <select id="mi-veg">
            <option value="true" ${!existing || existing.is_veg ? "selected" : ""}>Vegetarian</option>
            <option value="false" ${existing && !existing.is_veg ? "selected" : ""}>Non-Vegetarian</option>
          </select>
        </div>
        <div class="form-group">
          <label for="mi-avail">Available</label>
          <select id="mi-avail">
            <option value="true" ${!existing || existing.is_available ? "selected" : ""}>Yes</option>
            <option value="false" ${existing && !existing.is_available ? "selected" : ""}>No</option>
          </select>
        </div>
      </div>
      <div class="row-gap" style="justify-content:flex-end;">
        <button type="button" class="btn btn-outline" id="cancel-menu-modal">Cancel</button>
        <button type="submit" class="btn btn-primary">${existing ? "Save Changes" : "Create Item"}</button>
      </div>
    </form>
  `);

  document.getElementById("cancel-menu-modal")?.addEventListener("click", closeModal);
  document.getElementById("menu-item-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById("mi-name").value.trim(),
      category: document.getElementById("mi-category").value.trim(),
      price: Number(document.getElementById("mi-price").value),
      description: document.getElementById("mi-desc").value.trim() || null,
      is_veg: document.getElementById("mi-veg").value === "true",
      is_available: document.getElementById("mi-avail").value === "true",
    };
    try {
      if (existing) {
        await api.updateMenuItem(existing.id, payload);
        showToast("Menu item updated.", "success");
      } else {
        await api.createMenuItem(restaurantId, payload);
        showToast("Menu item created.", "success");
      }
      closeModal();
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

/* --- Delivery Partner Dashboard --- */

function renderDeliveryDashboard(data) {
  const s = data.stats || {};
  const ordersHtml = data.orders.length
    ? data.orders
        .map((order) => {
          const canPickup = order.status === "assigned";
          const canDeliver = order.status === "out_for_delivery";
          return `
            <article class="card">
              <div class="row-between">
                <div>
                  <strong>${escapeHtml(order.restaurant_name || "Restaurant")} &rarr; ${escapeHtml(order.customer_name || "Customer")}</strong>
                  <div class="muted" style="font-size:0.82rem;">Order #${escapeHtml(String(order.id).slice(0, 8))} &middot; Drop-off: <strong>${escapeHtml(order.delivery_address)}</strong></div>
                </div>
                <span class="badge ${statusBadgeClass(order.status)}">${escapeHtml(formatStatusLabel(order.status))}</span>
              </div>
              <p class="muted" style="margin:8px 0;">
                Items: ${order.items.map((i) => `${i.quantity}&times; ${escapeHtml(i.item_name)}`).join(", ")}
                ${order.notes ? `<br/>Customer Note: <em>${escapeHtml(order.notes)}</em>` : ""}
              </p>
              ${renderOrderStepper(order.status)}
              <div class="row-gap">
                <button type="button" class="btn btn-outline btn-sm view-order-btn" data-id="${escapeHtml(order.id)}">Details</button>
                ${
                  canPickup
                    ? `<button type="button" class="btn btn-primary btn-sm driver-status-btn" data-id="${escapeHtml(order.id)}" data-status="out_for_delivery">Picked Up / Out for Delivery</button>`
                    : ""
                }
                ${
                  canDeliver
                    ? `<button type="button" class="btn btn-success btn-sm driver-status-btn" data-id="${escapeHtml(order.id)}" data-status="delivered">Mark Delivered</button>`
                    : ""
                }
              </div>
            </article>
          `;
        })
        .join("")
    : `<div class="card"><p class="muted">No orders currently assigned to you.</p></div>`;

  return `
    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">Assigned Orders</div><div class="kpi-value">${s.assigned_orders || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Ready / Assigned</div><div class="kpi-value">${s.ready_assigned || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Out for Delivery</div><div class="kpi-value">${s.out_for_delivery || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Delivered</div><div class="kpi-value">${s.delivered || 0}</div></div>
    </div>

    <h2 style="margin:0 0 12px;">Assigned Deliveries</h2>
    ${renderFilterBar()}
    <div style="display:flex;flex-direction:column;gap:14px;">${ordersHtml}</div>
  `;
}

function attachDeliveryEvents() {
  document.querySelectorAll(".view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => navigate(`/orders/${btn.getAttribute("data-id")}`));
  });

  document.querySelectorAll(".driver-status-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.updateDeliveryStatus(btn.getAttribute("data-id"), btn.getAttribute("data-status"));
        showToast("Delivery status updated!", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

/* --- Admin Dashboard --- */

function renderAdminDashboard(data) {
  const s = data.stats || {};
  const tab = state.adminTab;

  let bodyHtml = "";
  if (tab === "orders") {
    bodyHtml = `
      ${renderFilterBar()}
      <div class="card table-wrap">
        <table>
          <thead><tr><th>Order</th><th>Restaurant</th><th>Customer</th><th>Status</th><th>Payment</th><th>Return</th><th>Subtotal</th><th>Details</th></tr></thead>
          <tbody>
            ${
              data.orders
                .map(
                  (o) => `
                  <tr>
                    <td>#${escapeHtml(String(o.id).slice(0, 8))}<div class="muted" style="font-size:0.75rem;">${escapeHtml(formatDateTime(o.placed_at))}</div></td>
                    <td>${escapeHtml(o.restaurant_name || "-")}</td>
                    <td>${escapeHtml(o.customer_name || "-")}</td>
                    <td><span class="badge ${statusBadgeClass(o.status)}">${escapeHtml(formatStatusLabel(o.status))}</span></td>
                    <td><span class="badge ${statusBadgeClass(o.payment_status)}">${escapeHtml(formatStatusLabel(o.payment_status))}</span></td>
                    <td>${escapeHtml(o.return_status)}</td>
                    <td><strong>${formatINR(o.subtotal)}</strong></td>
                    <td><button type="button" class="btn btn-outline btn-sm admin-view-order-btn" data-id="${escapeHtml(o.id)}">View</button></td>
                  </tr>
                `
                )
                .join("") || `<tr><td colspan="8" class="muted">No orders found.</td></tr>`
            }
          </tbody>
        </table>
      </div>
    `;
  } else if (tab === "restaurants") {
    bodyHtml = `
      <div class="row-between" style="margin-bottom:14px;">
        <h3 style="margin:0;">Platform Restaurants</h3>
        <button type="button" class="btn btn-primary btn-sm" id="admin-add-rest-btn">+ Add Restaurant</button>
      </div>
      <div class="grid-3">
        ${(data.restaurants || [])
          .map(
            (r) => `
            <div class="card">
              <div class="row-between">
                <strong>${escapeHtml(r.name)}</strong>
                <span class="badge ${r.is_open ? "badge-success" : "badge-danger"}">${r.is_open ? "Open" : "Closed"}</span>
              </div>
              <p class="muted" style="margin:6px 0;">${escapeHtml(r.cuisine)} &middot; ${escapeHtml(r.address)}</p>
              <div class="row-between" style="margin-top:10px;">
                <span class="badge badge-info">${r.avg_rating ? `★ ${r.avg_rating}` : "No ratings"}</span>
                <div class="row-gap">
                  <button type="button" class="btn btn-outline btn-sm admin-edit-rest-btn" data-id="${escapeHtml(r.id)}">Edit</button>
                  <button type="button" class="btn btn-danger btn-sm admin-del-rest-btn" data-id="${escapeHtml(r.id)}">Delete</button>
                </div>
              </div>
            </div>
          `
          )
          .join("")}
      </div>
    `;
  } else if (tab === "reminders") {
    bodyHtml = `
      <div class="row-between" style="margin-bottom:14px;">
        <h3 style="margin:0;">Stale Order Reminders</h3>
        <button type="button" class="btn btn-secondary btn-sm" id="admin-check-reminders-btn">Run Stale Check Now</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:10px;">
        ${
          (data.reminders || [])
            .map(
              (r) => `
              <div class="card">
                <div class="row-between">
                  <strong>${escapeHtml(r.restaurant_name || "Restaurant")}</strong>
                  <span class="badge ${r.is_read ? "badge-neutral" : "badge-warning"}">${r.is_read ? "Read" : "Unread"}</span>
                </div>
                <p style="margin:6px 0 4px;">${escapeHtml(r.message)}</p>
                <span class="muted" style="font-size:0.78rem;">${escapeHtml(formatDateTime(r.created_at))}</span>
              </div>
            `
            )
            .join("") || `<div class="card muted">No reminders recorded.</div>`
        }
      </div>
    `;
  } else if (tab === "ledger") {
    bodyHtml = `
      <div class="card table-wrap">
        <table>
          <thead><tr><th>Entry ID</th><th>Order</th><th>Type</th><th>Amount</th><th>Note</th><th>Timestamp</th></tr></thead>
          <tbody>
            ${
              (data.payment_ledger || [])
                .map(
                  (e) => `
                  <tr>
                    <td>#${escapeHtml(String(e.id).slice(0, 8))}</td>
                    <td>#${escapeHtml(String(e.order_id).slice(0, 8))}</td>
                    <td><span class="badge ${e.entry_type === "charge" ? "badge-success" : "badge-warning"}">${escapeHtml(e.entry_type)}</span></td>
                    <td><strong>${formatINR(e.amount)}</strong></td>
                    <td>${escapeHtml(e.note)}</td>
                    <td>${escapeHtml(formatDateTime(e.created_at))}</td>
                  </tr>
                `
                )
                .join("") || `<tr><td colspan="6" class="muted">No ledger entries yet.</td></tr>`
            }
          </tbody>
        </table>
      </div>
    `;
  } else {
    bodyHtml = `
      <div class="card table-wrap">
        <table>
          <thead><tr><th>User</th><th>Email</th><th>Role</th><th>Joined</th><th>Actions</th></tr></thead>
          <tbody>
            ${(data.users || [])
              .map(
                (u) => `
                <tr>
                  <td><div class="row-gap">${renderAvatar(u)}<strong>${escapeHtml(u.full_name)}</strong></div></td>
                  <td>${escapeHtml(u.email)}</td>
                  <td><span class="badge badge-info">${escapeHtml(formatStatusLabel(u.role))}</span></td>
                  <td>${escapeHtml(formatDateTime(u.created_at))}</td>
                  <td>
                    <div class="row-gap">
                      <button type="button" class="btn btn-outline btn-sm admin-edit-user-btn" data-id="${escapeHtml(u.id)}">Edit</button>
                      ${
                        data.user && u.id !== data.user.id
                          ? `<button type="button" class="btn btn-danger btn-sm admin-del-user-btn" data-id="${escapeHtml(u.id)}">Delete</button>`
                          : ""
                      }
                    </div>
                  </td>
                </tr>
              `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  }

  return `
    <div class="kpi-grid">
      <div class="kpi-card"><div class="kpi-label">Total Users</div><div class="kpi-value">${s.total_users || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Restaurants</div><div class="kpi-value">${s.total_restaurants || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Total Orders</div><div class="kpi-value">${s.total_orders || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Unread Reminders</div><div class="kpi-value">${s.unread_reminders || 0}</div></div>
      <div class="kpi-card"><div class="kpi-label">Paid Volume</div><div class="kpi-value">${formatINR(s.paid_volume_inr || 0)}</div></div>
    </div>

    <div class="tabs">
      ${[
        ["orders", "Orders"],
        ["restaurants", "Restaurants"],
        ["reminders", "Reminders"],
        ["ledger", "Payment Ledger"],
        ["users", "Users"],
      ]
        .map(
          ([key, label]) =>
            `<button type="button" class="tab-btn ${tab === key ? "active" : ""}" data-tab="${key}">${label}</button>`
        )
        .join("")}
    </div>
    ${bodyHtml}
  `;
}

function attachAdminEvents(data) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.adminTab = btn.getAttribute("data-tab");
      paintDashboard(data);
    });
  });

  document.getElementById("admin-check-reminders-btn")?.addEventListener("click", async () => {
    try {
      const created = await api.triggerReminderCheck();
      showToast(`Checked stale orders: ${created.length} new reminder(s).`, "info");
      await loadDashboardData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.querySelectorAll(".admin-view-order-btn").forEach((btn) => {
    btn.addEventListener("click", () => navigate(`/orders/${btn.getAttribute("data-id")}`));
  });

  document.querySelectorAll(".admin-edit-rest-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const rest = (data.restaurants || []).find((r) => r.id === btn.getAttribute("data-id"));
      if (!rest) return;
      openModal(`
        <h3 style="margin-top:0;">Edit Restaurant</h3>
        <form id="admin-edit-rest-form">
          <div class="form-group"><label for="aer-name">Name</label><input id="aer-name" required value="${escapeHtml(rest.name)}" /></div>
          <div class="form-group"><label for="aer-cuisine">Cuisine</label><input id="aer-cuisine" required value="${escapeHtml(rest.cuisine)}" /></div>
          <div class="form-group"><label for="aer-address">Address</label><input id="aer-address" required value="${escapeHtml(rest.address)}" /></div>
          <div class="form-group">
            <label for="aer-open">Status</label>
            <select id="aer-open">
              <option value="true" ${rest.is_open ? "selected" : ""}>Open</option>
              <option value="false" ${!rest.is_open ? "selected" : ""}>Closed</option>
            </select>
          </div>
          <div class="row-gap" style="justify-content:flex-end;">
            <button type="button" class="btn btn-outline" id="cancel-aer-modal">Cancel</button>
            <button type="submit" class="btn btn-primary">Save Restaurant</button>
          </div>
        </form>
      `);
      document.getElementById("cancel-aer-modal")?.addEventListener("click", closeModal);
      document.getElementById("admin-edit-rest-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.updateRestaurant(rest.id, {
            name: document.getElementById("aer-name").value.trim(),
            cuisine: document.getElementById("aer-cuisine").value.trim(),
            address: document.getElementById("aer-address").value.trim(),
            is_open: document.getElementById("aer-open").value === "true",
          });
          closeModal();
          showToast("Restaurant updated.", "success");
          await loadDashboardData();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  });

  document.querySelectorAll(".admin-del-rest-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.deleteRestaurant(btn.getAttribute("data-id"));
        showToast("Restaurant deleted.", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.querySelectorAll(".admin-edit-user-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetUser = (data.users || []).find((u) => u.id === btn.getAttribute("data-id"));
      if (!targetUser) return;
      openModal(`
        <h3 style="margin-top:0;">Edit User (${escapeHtml(targetUser.email)})</h3>
        <form id="admin-edit-user-form">
          <div class="form-group"><label for="aeu-name">Full Name</label><input id="aeu-name" required value="${escapeHtml(targetUser.full_name)}" /></div>
          <div class="form-group">
            <label for="aeu-role">Role</label>
            <select id="aeu-role">
              ${["customer", "restaurant_owner", "delivery_partner", "admin"]
                .map(
                  (r) =>
                    `<option value="${r}" ${targetUser.role === r ? "selected" : ""}>${escapeHtml(formatStatusLabel(r))}</option>`
                )
                .join("")}
            </select>
          </div>
          <div class="row-gap" style="justify-content:flex-end;">
            <button type="button" class="btn btn-outline" id="cancel-aeu-modal">Cancel</button>
            <button type="submit" class="btn btn-primary">Save User</button>
          </div>
        </form>
      `);
      document.getElementById("cancel-aeu-modal")?.addEventListener("click", closeModal);
      document.getElementById("admin-edit-user-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.updateUser(targetUser.id, {
            full_name: document.getElementById("aeu-name").value.trim(),
            role: document.getElementById("aeu-role").value,
          });
          closeModal();
          showToast("User updated.", "success");
          await loadDashboardData();
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  });

  document.querySelectorAll(".admin-del-user-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api.deleteUser(btn.getAttribute("data-id"));
        showToast("User deleted.", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });

  document.getElementById("admin-add-rest-btn")?.addEventListener("click", () => {
    openModal(`
      <h3 style="margin-top:0;">Create New Restaurant</h3>
      <form id="admin-rest-form">
        <div class="form-group"><label for="ar-name">Name</label><input id="ar-name" required minlength="2" /></div>
        <div class="form-group"><label for="ar-cuisine">Cuisine</label><input id="ar-cuisine" required value="Multi-Cuisine" /></div>
        <div class="form-group"><label for="ar-address">Campus Address</label><input id="ar-address" required /></div>
        <div class="form-group"><label for="ar-desc">Description</label><textarea id="ar-desc" rows="2"></textarea></div>
        <div class="row-gap" style="justify-content:flex-end;">
          <button type="button" class="btn btn-outline" id="cancel-ar-modal">Cancel</button>
          <button type="submit" class="btn btn-primary">Create Restaurant</button>
        </div>
      </form>
    `);
    document.getElementById("cancel-ar-modal")?.addEventListener("click", closeModal);
    document.getElementById("admin-rest-form")?.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await api.createRestaurant({
          name: document.getElementById("ar-name").value.trim(),
          cuisine: document.getElementById("ar-cuisine").value.trim(),
          address: document.getElementById("ar-address").value.trim(),
          description: document.getElementById("ar-desc").value.trim() || null,
        });
        closeModal();
        showToast("Restaurant created!", "success");
        await loadDashboardData();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

/* ==================== PROFILE & CLIENT LOGS MODALS ==================== */

function openProfileModal() {
  const user = state.user;
  if (!user) return;
  openModal(`
    <h3 style="margin-top:0;">Your Profile</h3>
    <div class="row-gap" style="margin-bottom:16px;">
      ${renderAvatar(user, true)}
      <div>
        <strong>${escapeHtml(user.full_name)}</strong>
        <div class="muted">${escapeHtml(user.email)} &middot; ${escapeHtml(formatStatusLabel(user.role))}</div>
      </div>
    </div>
    <form id="profile-edit-form">
      <div class="form-group">
        <label for="prof-name">Full Name</label>
        <input id="prof-name" required minlength="2" value="${escapeHtml(user.full_name)}" />
      </div>
      <div class="form-group">
        <label for="prof-url">Profile Image URL</label>
        <input id="prof-url" type="url" value="${escapeHtml(user.profile_url || "")}" placeholder="https://..." />
        <div class="row-gap" style="margin-top:6px;">
          ${PRESET_AVATARS.map(
            (url, idx) =>
              `<button type="button" class="btn btn-outline btn-sm prof-preset-btn" data-url="${url}">Preset ${idx + 1}</button>`
          ).join("")}
        </div>
      </div>
      <div class="row-gap" style="justify-content:flex-end;">
        <button type="button" class="btn btn-outline" id="close-prof-modal">Cancel</button>
        <button type="submit" class="btn btn-primary">Save Profile</button>
      </div>
    </form>

    <hr style="border:none;border-top:1px solid var(--border);margin:18px 0;" />
    <h4 style="margin:0 0 10px;">Change Password (Rotates JWTs)</h4>
    <form id="change-password-form">
      <div class="form-group">
        <label for="cp-current">Current Password</label>
        <input id="cp-current" type="password" required />
      </div>
      <div class="form-group">
        <label for="cp-new">New Password (min 6 chars)</label>
        <input id="cp-new" type="password" required minlength="6" />
      </div>
      <button type="submit" class="btn btn-secondary btn-sm">Update Password</button>
    </form>
  `);

  document.getElementById("close-prof-modal")?.addEventListener("click", closeModal);
  document.querySelectorAll(".prof-preset-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("prof-url").value = btn.getAttribute("data-url");
    });
  });

  document.getElementById("profile-edit-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const updated = await api.updateProfile({
        full_name: document.getElementById("prof-name").value.trim(),
        profile_url: document.getElementById("prof-url").value.trim() || null,
      });
      updateStoredUser(updated);
      closeModal();
      renderTopbar();
      if (currentPath() === "/dashboard") loadDashboardData();
      showToast("Profile updated!", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("change-password-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api.changePassword({
        current_password: document.getElementById("cp-current").value,
        new_password: document.getElementById("cp-new").value,
      });
      saveAuth(res.access_token, res.user, res.refresh_token);
      closeModal();
      showToast("Password updated and new session tokens issued.", "success");
    } catch (err) {
      showToast(err.message, "error");
    }
  });
}

function openClientLogsModal() {
  const logs = clientLogger.getAll();
  openModal(`
    <div class="row-between" style="margin-bottom:12px;">
      <h3 style="margin:0;">Client-Side Logs (${logs.length})</h3>
      <div class="row-gap">
        <button type="button" class="btn btn-outline btn-sm" id="clear-client-logs-btn">Clear</button>
        <button type="button" class="btn btn-outline btn-sm" id="close-logs-modal">Close</button>
      </div>
    </div>
    <p class="muted" style="margin-top:0;font-size:0.8rem;">Errors and warnings are automatically shipped to <code>POST /logs/client</code> on the FastAPI server.</p>
    <div style="max-height:360px;overflow-y:auto;display:flex;flex-direction:column;gap:8px;">
      ${
        logs.length
          ? logs
              .map(
                (entry) => `
              <div style="border:1px solid var(--border);border-radius:8px;padding:8px 10px;font-size:0.78rem;">
                <div class="row-between">
                  <span class="badge ${entry.level === "error" ? "badge-danger" : entry.level === "warn" ? "badge-warning" : "badge-info"}">${escapeHtml(entry.level)}</span>
                  <span class="muted">${escapeHtml(entry.timestamp)} &middot; ${escapeHtml(entry.route)}</span>
                </div>
                <div style="margin-top:4px;"><strong>${escapeHtml(entry.message)}</strong></div>
              </div>
            `
              )
              .join("")
          : `<p class="muted">No client logs captured yet.</p>`
      }
    </div>
  `);
  document.getElementById("close-logs-modal")?.addEventListener("click", closeModal);
  document.getElementById("clear-client-logs-btn")?.addEventListener("click", () => {
    clientLogger.clear();
    openClientLogsModal();
  });
}

/* ==================== ORDER & DELIVERY TRACKING VIEW ==================== */

async function renderOrderDetailView(orderId) {
  const main = document.getElementById("main-content");
  if (!state.token || !state.user) {
    main.innerHTML = `
      <div class="card auth-card" style="text-align:center;">
        <h2 style="margin-top:0;">Sign In to Track Order</h2>
        <button type="button" class="btn btn-primary" id="ord-login-btn">Go to Login</button>
      </div>
    `;
    document.getElementById("ord-login-btn")?.addEventListener("click", () => navigate("/login"));
    return;
  }

  main.innerHTML = `<div class="card">Loading order tracking details...</div>`;
  try {
    const [order, delivery] = await Promise.all([
      api.getOrder(orderId),
      api.getDelivery(orderId).catch(() => null),
    ]);

    const isCustomer = state.user.role === "customer" && order.customer_id === state.user.id;
    const canEditDraft = isCustomer && (order.status === "pending" || order.status === "placed");
    const canDeleteDraft = isCustomer && order.status === "pending" && order.payment_status === "unpaid";

    main.innerHTML = `
      <div style="margin-bottom:16px;">
        <button type="button" class="btn btn-outline btn-sm" id="back-dash-btn">&larr; Back to Dashboard</button>
      </div>

      <article class="card" style="margin-bottom:18px;">
        <div class="row-between">
          <div>
            <h1 style="margin:0;font-size:1.4rem;">Order #${escapeHtml(String(order.id).slice(0, 8))}</h1>
            <p class="muted" style="margin:4px 0 0;">
              ${escapeHtml(order.restaurant_name || "Restaurant")} &middot; Placed ${escapeHtml(formatDateTime(order.placed_at))}
            </p>
          </div>
          <div class="row-gap">
            <span class="badge ${statusBadgeClass(order.status)}">${escapeHtml(formatStatusLabel(order.status))}</span>
            <span class="badge ${statusBadgeClass(order.payment_status)}">${escapeHtml(formatStatusLabel(order.payment_status))}</span>
            <strong style="font-size:1.15rem;">${formatINR(order.subtotal)}</strong>
          </div>
        </div>

        ${renderOrderStepper(order.status)}

        <div class="grid-2" style="margin-top:14px;">
          <div class="card" style="box-shadow:none;">
            <h4 style="margin:0 0 8px;">Items Ordered</h4>
            ${order.items
              .map(
                (i) =>
                  `<div class="row-between" style="padding:4px 0;">
                     <span>${i.quantity}&times; ${escapeHtml(i.item_name)}</span>
                     <strong>${formatINR(i.unit_price * i.quantity)}</strong>
                   </div>`
              )
              .join("")}
            <hr style="border:none;border-top:1px solid var(--border);margin:8px 0;" />
            <div class="row-between"><strong>Total</strong><strong>${formatINR(order.subtotal)}</strong></div>
          </div>

          <div class="card" style="box-shadow:none;">
            <h4 style="margin:0 0 8px;">Delivery Details</h4>
            <p style="margin:4px 0;"><strong>Pickup:</strong> ${escapeHtml((delivery && delivery.pickup_address) || order.restaurant_name || "-")}</p>
            <p style="margin:4px 0;"><strong>Drop-off:</strong> ${escapeHtml(order.delivery_address)}</p>
            <p style="margin:4px 0;"><strong>Assigned Partner:</strong> ${escapeHtml(order.delivery_partner_name || "Not assigned yet")}</p>
            ${order.notes ? `<p style="margin:4px 0;"><strong>Notes:</strong> ${escapeHtml(order.notes)}</p>` : ""}
          </div>
        </div>

        <div class="row-gap" style="margin-top:14px;">
          ${canEditDraft ? `<button type="button" class="btn btn-outline btn-sm" id="ord-edit-btn">Edit Address / Notes</button>` : ""}
          ${canDeleteDraft ? `<button type="button" class="btn btn-danger btn-sm" id="ord-del-btn">Delete Unpaid Draft</button>` : ""}
          ${isCustomer && order.status === "pending" && order.payment_status === "unpaid" ? `<button type="button" class="btn btn-success btn-sm" id="ord-pay-btn">Pay Now</button>` : ""}
        </div>
      </article>

      <section class="card">
        <h3 style="margin-top:0;">Payment Ledger History (${order.payment_entries.length})</h3>
        ${
          order.payment_entries.length
            ? order.payment_entries
                .map(
                  (e) => `
                  <div class="row-between" style="padding:8px 0;border-top:1px solid var(--border);">
                    <div>
                      <span class="badge ${e.entry_type === "charge" ? "badge-success" : "badge-warning"}">${escapeHtml(e.entry_type)}</span>
                      <span style="margin-left:8px;">${escapeHtml(e.note)}</span>
                    </div>
                    <div class="row-gap">
                      <strong>${formatINR(e.amount)}</strong>
                      <span class="muted">${escapeHtml(formatDateTime(e.created_at))}</span>
                    </div>
                  </div>
                `
                )
                .join("")
            : `<p class="muted">No payment ledger entries recorded yet.</p>`
        }
      </section>
    `;

    document.getElementById("back-dash-btn")?.addEventListener("click", () => navigate("/dashboard"));
    document.getElementById("ord-pay-btn")?.addEventListener("click", () => openDummyPaymentModal(order));

    document.getElementById("ord-del-btn")?.addEventListener("click", async () => {
      try {
        await api.deleteOrder(order.id);
        showToast("Draft order deleted.", "success");
        navigate("/dashboard");
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    document.getElementById("ord-edit-btn")?.addEventListener("click", () => {
      openModal(`
        <h3 style="margin-top:0;">Update Delivery Details</h3>
        <form id="ord-edit-form">
          <div class="form-group">
            <label for="oe-addr">Delivery Address</label>
            <input id="oe-addr" required minlength="4" value="${escapeHtml(order.delivery_address)}" />
          </div>
          <div class="form-group">
            <label for="oe-notes">Notes</label>
            <textarea id="oe-notes" rows="2">${escapeHtml(order.notes || "")}</textarea>
          </div>
          <div class="row-gap" style="justify-content:flex-end;">
            <button type="button" class="btn btn-outline" id="cancel-oe-modal">Cancel</button>
            <button type="submit" class="btn btn-primary">Save</button>
          </div>
        </form>
      `);
      document.getElementById("cancel-oe-modal")?.addEventListener("click", closeModal);
      document.getElementById("ord-edit-form")?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await api.updateOrder(order.id, {
            delivery_address: document.getElementById("oe-addr").value.trim(),
            notes: document.getElementById("oe-notes").value.trim() || null,
          });
          closeModal();
          showToast("Order details updated.", "success");
          renderOrderDetailView(order.id);
        } catch (err) {
          showToast(err.message, "error");
        }
      });
    });
  } catch (err) {
    main.innerHTML = `<div class="card"><p>${escapeHtml(err.message)}</p><button class="btn btn-outline" id="back-err-dash">Back</button></div>`;
    document.getElementById("back-err-dash")?.addEventListener("click", () => navigate("/dashboard"));
  }
}

/* ==================== ROUTER & INIT ==================== */

async function renderApp() {
  renderTopbar();
  const path = currentPath();

  if (path === "/dashboard") {
    await renderDashboardView();
  } else if (path === "/login") {
    renderLoginView();
  } else if (path === "/signup" || path === "/register") {
    renderSignupView();
  } else if (path.startsWith("/orders/")) {
    const id = path.slice("/orders/".length).split("/")[0];
    await renderOrderDetailView(id);
  } else if (path.startsWith("/restaurants/")) {
    const id = path.slice("/restaurants/".length).split("/")[0];
    await renderRestaurantDetailView(id);
  } else {
    await renderExploreView();
  }
}

async function checkApiHealth() {
  const el = document.getElementById("api-status-indicator");
  if (!el) return;
  try {
    await api.health();
    el.textContent = "● API Connected";
    el.style.color = "var(--success)";
  } catch {
    el.textContent = "● API Offline";
    el.style.color = "var(--danger)";
  }
}

function startReminderPolling() {
  if (reminderTimer) clearInterval(reminderTimer);
  reminderTimer = setInterval(async () => {
    if (
      state.token &&
      state.user &&
      (state.user.role === "restaurant_owner" || state.user.role === "admin")
    ) {
      try {
        state.reminders = unwrapItems(await api.getReminders());
        renderTopbar();
      } catch {
        // Ignore transient polling failures
      }
    }
  }, 30000);
}

window.addEventListener("popstate", () => renderApp());
document.addEventListener("click", (e) => {
  if (bellOpen && !e.target.closest(".bell-wrapper")) {
    bellOpen = false;
    renderTopbar();
  }
});

document.addEventListener("DOMContentLoaded", async () => {
  installGlobalErrorHandlers();
  document.getElementById("drawer-backdrop")?.addEventListener("click", closeCartDrawer);
  document.getElementById("open-logs-btn")?.addEventListener("click", openClientLogsModal);
  document.getElementById("modal-overlay")?.addEventListener("click", (e) => {
    if (e.target.id === "modal-overlay") closeModal();
  });

  if (state.token) {
    try {
      const freshUser = await api.getMe();
      updateStoredUser(freshUser);
      if (freshUser.role === "restaurant_owner" || freshUser.role === "admin") {
        state.reminders = unwrapItems(await api.getReminders());
      }
    } catch {
      clearAuth();
    }
  }

  checkApiHealth();
  startReminderPolling();
  renderApp();
});
