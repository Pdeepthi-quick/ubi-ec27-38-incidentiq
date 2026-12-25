// A small helper around fetch() for the IncidentIQ API.
//
// Every call goes to API_BASE + path, sends the login token, and turns the
// API's error format {"error": {"code", "message", "request_id"}} into a
// normal JavaScript Error.
//
// API_BASE comes from VITE_API_BASE_URL (frontend/.env, or the Docker build
// argument); it is never hard-coded in the pages. The default "/api" works
// with both the Vite dev server and nginx, which forward /api/... to FastAPI.

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api").replace(
  /\/$/,
  "",
);

const TOKEN_KEY = "incidentiq.token";

// The token lives in sessionStorage: it survives a page reload but is
// forgotten when the browser tab is closed.
export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(status, message, requestId) {
    super(message);
    this.status = status;
    this.requestId = requestId;
  }
}

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload;
  if (form) {
    payload = new URLSearchParams(form); // the login endpoint expects a form
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  const response = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: payload,
  });
  const data = await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 401 && token) {
      // The token expired or is invalid: log out everywhere in the app.
      setToken(null);
      window.dispatchEvent(new Event("incidentiq:logout"));
    }
    const error = data?.error;
    let message = error?.message || `Request failed (${response.status})`;
    // A 422 lists each wrong field: show which one and why, for example
    // "question: String should have at least 3 characters".
    if (Array.isArray(error?.details) && error.details.length > 0) {
      const reasons = error.details.map(
        (d) => `${String(d.field).split(".").pop()}: ${d.message}`,
      );
      message = `${message} (${reasons.join("; ")})`;
    }
    throw new ApiError(response.status, message, error?.request_id);
  }
  return data;
}
