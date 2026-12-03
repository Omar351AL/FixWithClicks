import { create } from "zustand";
import type { TokenResponse, User } from "@/types/api";
import { secureStorage } from "./secure-storage";

/**
 * Authentication state. The access token lives in memory only. The refresh token is
 * kept in memory and, when "keep me signed in" is chosen, in the OS credential store.
 */
interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
  remember: boolean;
  status: "unknown" | "signed_out" | "signed_in";
  applyTokens: (tokens: TokenResponse, remember?: boolean) => Promise<void>;
  setUser: (user: User) => void;
  signOut: () => Promise<void>;
  markSignedOut: () => void;
}

export const useAuth = create<AuthState>((set, get) => ({
  user: null,
  accessToken: null,
  refreshToken: null,
  remember: false,
  status: "unknown",
  applyTokens: async (tokens, remember) => {
    const keep = remember ?? get().remember;
    set({
      user: tokens.user,
      accessToken: tokens.access_token,
      refreshToken: tokens.refresh_token,
      remember: keep,
      status: "signed_in",
    });
    if (keep) await secureStorage.setRefreshToken(tokens.refresh_token);
    else await secureStorage.clearRefreshToken();
  },
  setUser: (user) => set({ user }),
  signOut: async () => {
    await secureStorage.clearRefreshToken();
    set({ user: null, accessToken: null, refreshToken: null, status: "signed_out" });
  },
  markSignedOut: () => set({ user: null, accessToken: null, refreshToken: null, status: "signed_out" }),
}));

export const isAdministrator = (user: User | null): boolean => user?.role === "administrator";
