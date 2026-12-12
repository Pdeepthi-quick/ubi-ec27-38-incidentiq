// Who is logged in, shared with every page through React context.

import { createContext, useContext, useEffect, useState } from "react";

import { api, getToken, setToken } from "./api.js";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  // If a token is saved from before a reload, check it before showing pages.
  const [checking, setChecking] = useState(Boolean(getToken()));

  useEffect(() => {
    if (getToken()) {
      api("/auth/me")
        .then(setUser)
        .catch(() => setToken(null))
        .finally(() => setChecking(false));
    }
    const onLogout = () => setUser(null);
    window.addEventListener("incidentiq:logout", onLogout);
    return () => window.removeEventListener("incidentiq:logout", onLogout);
  }, []);

  async function login(username, password) {
    const { access_token } = await api("/auth/token", {
      method: "POST",
      form: { username, password },
    });
    setToken(access_token);
    setUser(await api("/auth/me"));
  }

  function logout() {
    setToken(null);
    setUser(null);
  }

  return (
    <AuthContext.Provider value={{ user, checking, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}