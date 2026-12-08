import { useCallback, useEffect, useState } from "react";
import { adminApi, clearStoredToken, getStoredToken, setStoredToken } from "../services/api";

export function useAuth() {
  const [ownerId, setOwnerId] = useState(null);
  const [checking, setChecking] = useState(() => Boolean(getStoredToken()));
  const [authError, setAuthError] = useState("");

  const verifySession = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setOwnerId(null);
      setChecking(false);
      return;
    }
    setChecking(true);
    try {
      const session = await adminApi.getSession();
      setOwnerId(session.owner_id);
      setAuthError("");
    } catch {
      clearStoredToken();
      setOwnerId(null);
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    verifySession();
  }, [verifySession]);

  const login = useCallback(async (username, password) => {
    setAuthError("");
    const tokenRes = await adminApi.login(username, password);
    setStoredToken(tokenRes.access_token);
    const session = await adminApi.getSession();
    setOwnerId(session.owner_id);
    return session;
  }, []);

  const logout = useCallback(() => {
    clearStoredToken();
    setOwnerId(null);
    setAuthError("");
  }, []);

  return {
    ownerId,
    isAuthenticated: Boolean(ownerId),
    checking,
    authError,
    setAuthError,
    login,
    logout,
  };
}
