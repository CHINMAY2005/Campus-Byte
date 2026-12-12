/**
 * Client-side structured logger with localStorage persistence and server shipping.
 */

const STORAGE_KEY = "campusbite_client_logs";
const MAX_LOGS = 200;

function getApiBase() {
  return (window.CAMPUSBITE_CONFIG && window.CAMPUSBITE_CONFIG.API_BASE_URL) || "http://127.0.0.1:8000";
}

function readLogs() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function saveLogs(entries) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(entries.slice(-MAX_LOGS)));
  } catch {
    // Ignore quota errors
  }
}

function shipToServer(entry) {
  if (entry.level !== "error" && entry.level !== "warn") {
    return;
  }
  try {
    fetch(`${getApiBase()}/logs/client`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        level: entry.level,
        message: entry.message,
        route: entry.route,
        context: entry.context,
      }),
      keepalive: true,
    }).catch(() => {});
  } catch {
    // Never throw from logger
  }
}

export const clientLogger = {
  log(level, message, context = {}) {
    const entry = {
      timestamp: new Date().toISOString(),
      level,
      route: window.location.pathname,
      message: String(message),
      context,
    };
    const entries = readLogs();
    entries.push(entry);
    saveLogs(entries);

    const consoleFn = level === "error" ? console.error : level === "warn" ? console.warn : console.info;
    consoleFn(`[CampusBite:${level.toUpperCase()}]`, entry.message, context);
    shipToServer(entry);
    return entry;
  },

  info(message, context) {
    return this.log("info", message, context);
  },

  warn(message, context) {
    return this.log("warn", message, context);
  },

  error(message, context) {
    return this.log("error", message, context);
  },

  getAll() {
    return readLogs().slice().reverse();
  },

  clear() {
    localStorage.removeItem(STORAGE_KEY);
  },
};

export function installGlobalErrorHandlers() {
  window.addEventListener("error", (event) => {
    clientLogger.error(event.message || "Unhandled window error", {
      filename: event.filename,
      lineno: event.lineno,
      colno: event.colno,
    });
  });

  window.addEventListener("unhandledrejection", (event) => {
    const reason = event.reason && event.reason.message ? event.reason.message : String(event.reason);
    clientLogger.error(`Unhandled promise rejection: ${reason}`);
  });
}
