/**
 * Non-secret local preferences (backend URL, theme, language).
 * Secrets never go here: refresh tokens use the OS credential store via Tauri.
 */
import { create } from "zustand";
import { persist } from "zustand/middleware";

export type ThemePreference = "system" | "dark" | "light";
export type Language = "en" | "ar";

/** Backend chosen at build time: local in development mode, the deployed server in production mode. */
export const DEFAULT_BACKEND_URL = import.meta.env.VITE_FWC_BACKEND_URL ?? "http://127.0.0.1:8000";
export const ENVIRONMENT_LABEL: string = import.meta.env.VITE_FWC_ENVIRONMENT_LABEL ?? import.meta.env.MODE;

interface Preferences {
  backendUrl: string;
  theme: ThemePreference;
  language: Language;
  defaultInstructionLanguage: Language;
  setBackendUrl: (url: string) => void;
  setTheme: (theme: ThemePreference) => void;
  setLanguage: (language: Language) => void;
  setDefaultInstructionLanguage: (language: Language) => void;
}

export const usePreferences = create<Preferences>()(
  persist(
    (set) => ({
      backendUrl: DEFAULT_BACKEND_URL,
      theme: "dark",
      language: "en",
      defaultInstructionLanguage: "en",
      setBackendUrl: (backendUrl) => set({ backendUrl: normaliseBackendUrl(backendUrl) }),
      setTheme: (theme) => set({ theme }),
      setLanguage: (language) => set({ language }),
      setDefaultInstructionLanguage: (defaultInstructionLanguage) => set({ defaultInstructionLanguage }),
    }),
    // Separate storage per build mode so local and production settings never mix.
    { name: `fwc.preferences.${import.meta.env.MODE}`, version: 1 },
  ),
);

export function normaliseBackendUrl(url: string): string {
  return url.trim().replace(/\/+$/, "");
}

export function isValidBackendUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function resolveTheme(pref: ThemePreference): "dark" | "light" {
  if (pref !== "system") return pref;
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}
