/**
 * CampusBite Frontend Runtime Configuration
 * Update RENDER_API_URL before deploying frontend/ to Vercel.
 */
window.CAMPUSBITE_CONFIG = (function () {
  const host = window.location.hostname;
  const isLocal = host === "localhost" || host === "127.0.0.1" || host === "";
  // Replace with your deployed Render FastAPI URL, or run build.sh with API_BASE_URL on Vercel
  const RENDER_API_URL = "https://campusbite-api.onrender.com".replace(/\/+$/, "");

  return {
    API_BASE_URL: isLocal
      ? `${window.location.protocol === "https:" ? "https:" : "http:"}//${host || "127.0.0.1"}:8000`
      : RENDER_API_URL,
  };
})();
