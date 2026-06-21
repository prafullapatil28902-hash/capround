import { create } from "zustand";

const TOKEN_KEY = "cap_token";

export interface AuthUser {
  id: number;
  email: string;
  name?: string | null;
  role: string;
  plan: string;
  email_verified?: boolean;
}

interface AuthState {
  token: string | null;
  user: AuthUser | null;
  ready: boolean;            // session-restore attempt finished
  setAuth: (token: string, user: AuthUser) => void;
  setUser: (user: AuthUser | null) => void;
  setReady: (b: boolean) => void;
  clear: () => void;
}

function initialToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export const useAuth = create<AuthState>((set) => ({
  token: initialToken(),
  user: null,
  ready: false,
  setAuth: (token, user) => {
    if (typeof window !== "undefined") localStorage.setItem(TOKEN_KEY, token);
    set({ token, user });
  },
  setUser: (user) => set({ user }),
  setReady: (b) => set({ ready: b }),
  clear: () => {
    if (typeof window !== "undefined") localStorage.removeItem(TOKEN_KEY);
    set({ token: null, user: null });
  },
}));

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}
