// A small helper around fetch() for the IncidentIQ API.
//
// Every call goes to /api/... (the Vite dev server forwards it to FastAPI),
// sends the login token, and turns the API's error format
// {"error": {"code", "message", "request_id"}} into a normal JavaScript Error.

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

  const response = await fetch(`/api${path}`, { method, headers, body: payload });
  const data = await response.json().catch(() => null);

  if (!response.ok) {
    if (response.status === 401 && token) {
      // The token expired or is invalid: log out everywhere in the app.
      setToken(null);
      window.dispatchEvent(new Event("incidentiq:logout"));
    }
    const error = data?.error;
    throw new ApiError(
      response.status,
      error?.message || `Request failed (${response.status})`,
      error?.request_id,
    );
  }
  return data;
}