/**
 * Safe DOM helpers, formatters, badges, order stepper, modals, and toasts.
 */

export function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function safeImageUrl(url) {
  if (!url || typeof url !== "string") return null;
  const trimmed = url.trim();
  if (trimmed.startsWith("https://") || trimmed.startsWith("http://")) {
    return trimmed;
  }
  return null;
}

export function formatINR(amount) {
  const num = Number(amount || 0);
  return `₹${num.toFixed(2)}`;
}

export function formatDateTime(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function getInitials(name) {
  if (!name) return "CB";
  const parts = String(name).trim().split(/\s+/);
  return (parts[0][0] + (parts[1] ? parts[1][0] : "")).toUpperCase();
}

export function renderAvatar(user, large = false) {
  const cls = large ? "avatar avatar-lg" : "avatar";
  const url = safeImageUrl(user && user.profile_url);
  const initials = escapeHtml(getInitials(user && user.full_name));
  if (url) {
    return `<img class="${cls}" src="${escapeHtml(url)}" alt="${initials}" onerror="this.outerHTML='<span class=&quot;${cls}&quot;>${initials}</span>'" />`;
  }
  return `<span class="${cls}">${initials}</span>`;
}

export function statusBadgeClass(status) {
  switch (status) {
    case "delivered":
    case "paid":
    case "approved":
      return "badge-success";
    case "pending":
    case "placed":
    case "requested":
    case "unpaid":
      return "badge-warning";
    case "cancelled":
    case "rejected":
    case "refund_rejected":
      return "badge-danger";
    case "accepted":
    case "preparing":
    case "ready":
    case "assigned":
    case "out_for_delivery":
    case "refunded":
      return "badge-info";
    default:
      return "badge-neutral";
  }
}

export function formatStatusLabel(status) {
  return String(status || "").replace(/_/g, " ");
}

const ORDER_FLOW = [
  "pending",
  "placed",
  "accepted",
  "preparing",
  "ready",
  "assigned",
  "out_for_delivery",
  "delivered",
];

export function renderOrderStepper(currentStatus) {
  if (currentStatus === "cancelled") {
    return `<div class="stepper"><span class="badge badge-danger">Order Cancelled</span></div>`;
  }
  const idx = ORDER_FLOW.indexOf(currentStatus);
  const nodes = ORDER_FLOW.map((step, i) => {
    let cls = "step-node";
    if (i < idx) cls += " done";
    else if (i === idx) cls += " current";
    return `<span class="${cls}">${escapeHtml(formatStatusLabel(step))}</span>`;
  }).join("");
  return `<div class="stepper">${nodes}</div>`;
}

export function showToast(message, type = "info") {
  const stack = document.getElementById("toast-stack");
  if (!stack) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  stack.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 3800);
}

export function openModal(innerHtml) {
  const overlay = document.getElementById("modal-overlay");
  const card = document.getElementById("modal-card");
  if (!overlay || !card) return;
  card.innerHTML = innerHtml;
  overlay.classList.remove("hidden");
}

export function closeModal() {
  const overlay = document.getElementById("modal-overlay");
  const card = document.getElementById("modal-card");
  if (!overlay || !card) return;
  overlay.classList.add("hidden");
  card.innerHTML = "";
}
