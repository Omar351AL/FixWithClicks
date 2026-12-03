/**
 * Refresh-token persistence.
 *
 * In the desktop app the token is stored in the operating system credential store
 * (Windows Credential Manager, macOS Keychain, Linux keyutils) through Rust commands.
 * In a plain browser (development preview) nothing is persisted: the user signs in again.
 */
import { invoke, isTauri } from "@tauri-apps/api/core";

export const secureStorage = {
  available(): boolean {
    return isTauri();
  },

  async getRefreshToken(): Promise<string | null> {
    if (!isTauri()) return null;
    try {
      return await invoke<string | null>("credential_get");
    } catch (error) {
      console.warn("Secure storage read failed", error);
      return null;
    }
  },

  async setRefreshToken(token: string): Promise<void> {
    if (!isTauri()) return;
    await invoke("credential_set", { value: token });
  },

  async clearRefreshToken(): Promise<void> {
    if (!isTauri()) return;
    try {
      await invoke("credential_delete");
    } catch (error) {
      console.warn("Secure storage delete failed", error);
    }
  },
};
