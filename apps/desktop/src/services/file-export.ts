/**
 * Save text to a user-chosen file. In the desktop app a native "Save as" dialog is shown
 * by the Rust side and the file is written only to the path the user picked. In a plain
 * browser preview the content is downloaded instead.
 */
import { invoke, isTauri } from "@tauri-apps/api/core";

export async function saveTextFile(defaultName: string, content: string, mime: string): Promise<boolean> {
  if (isTauri()) {
    return invoke<boolean>("save_text_file", { defaultName, content });
  }
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const a = document.createElement("a");
  a.href = url;
  a.download = defaultName;
  a.click();
  URL.revokeObjectURL(url);
  return true;
}
