import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { govApi, type GovRoleCode, type GovUser } from "../services/govApi";

interface GovAuthContextValue {
  user: GovUser | null;
  loading: boolean;
  unreadNotifications: number;
  refreshSession: () => Promise<void>;
  login: (
    username: string,
    password: string,
    expectedRole?: GovRoleCode
  ) => Promise<{ user: GovUser; redirectTo: string }>;
  logout: () => Promise<void>;
}

const GovAuthContext = createContext<GovAuthContextValue | null>(null);

export const GovAuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<GovUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [unreadNotifications, setUnreadNotifications] = useState(0);

  const refreshSession = useCallback(async () => {
    try {
      const res = await govApi.me();
      setUser(res.user);
      setUnreadNotifications(res.unread_notifications);
    } catch {
      setUser(null);
      setUnreadNotifications(0);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshSession();
  }, [refreshSession]);

  const login = async (username: string, password: string, expectedRole?: GovRoleCode) => {
    const res = await govApi.login(username, password, expectedRole);
    setUser(res.user);
    await refreshSession();
    return { user: res.user, redirectTo: res.redirect_to };
  };

  const logout = async () => {
    try {
      await govApi.logout();
    } finally {
      setUser(null);
      setUnreadNotifications(0);
    }
  };

  return (
    <GovAuthContext.Provider
      value={{ user, loading, unreadNotifications, refreshSession, login, logout }}
    >
      {children}
    </GovAuthContext.Provider>
  );
};

export function useGovAuth(): GovAuthContextValue {
  const ctx = useContext(GovAuthContext);
  if (!ctx) {
    throw new Error("useGovAuth must be used inside GovAuthProvider");
  }
  return ctx;
}
