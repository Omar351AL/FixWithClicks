# i18n

i18next configuration. `locales/en.json` is the complete source of UI strings; `locales/ar.json` is partial and falls back to English per key. `applyLanguage()` sets `lang` and `dir` (Arabic is right-to-left).

Technical identifiers (designators, pins, units, part numbers, protocol names) are never translated. The diagnostic instruction language is chosen per session and sent to the backend separately from the UI language.
