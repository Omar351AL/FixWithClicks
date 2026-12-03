/**
 * Internationalisation. English is complete; Arabic is partial and falls back to
 * English per key. The document direction follows the language (Arabic = RTL).
 * Technical identifiers (designators, pins, units, part numbers) are never translated.
 */
import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import ar from "./locales/ar.json";
import en from "./locales/en.json";

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, ar: { translation: ar } },
  lng: "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
  returnNull: false,
});

export function applyLanguage(language: "en" | "ar"): void {
  void i18n.changeLanguage(language);
  document.documentElement.lang = language;
  document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
}

export default i18n;
