# ADR 0002: Tauri 2 + React + TypeScript desktop application

- Status: Accepted
- Date: 2026-11-27

## Context

The product must be a native-installable Windows application, not a website, with a professional UI and access to OS facilities (credential store, file dialogs) and later local hardware.

## Alternatives considered

Electron (larger runtime, heavier); a browser-only web app (violates the requirement); native WinUI (no cross-platform path); Tauri 3 (alpha at the time of writing).

## Decision

Tauri 2.12 (stable line) with a React 19 + TypeScript 6 + Vite 8 + Tailwind 4 frontend. The Rust shell is kept minimal: OS credential store for the refresh token and a native save dialog for exports. TypeScript 6 is used instead of 7 because typescript-eslint supports < 6.1.

## Consequences

Small installers (NSIS/MSI) using the system WebView2. Native capabilities are explicit Rust commands, keeping the web view's privileges narrow.
