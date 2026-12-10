# Lore desktop

The panel as a desktop window, built with Tauri 2. The React code in `ui/src` is the page; this folder is the shell.

## Build it once

Windows: install Rust from https://rustup.rs, the Visual Studio Build Tools with the "Desktop development with C++"
workload, and Node 20 or later. WebView2 is already part of Windows 10 and 11.
Mac: `xcode-select --install`, Rust from https://rustup.rs, Node 20 or later.

Then, in `ui/`: `npm install`.

## Run it

From `ui/`, with the assistant, the API and `npm run dev` reachable at the server address you will enter:

    npm run desktop

The window opens on the sign-in screen: the server address (the front door, or `http://127.0.0.1:5173` when the
Vite dev server runs on this machine) and, until the identity provider exists, which dev user you are. Both are
remembered; "Sign out" in the header forgets them.

## In the tray

The window lives in the tray: closing it hides it, a click on the tray icon or "Open Lore" on its menu brings it
back, and Ctrl+Shift+L (Cmd+Shift+L on a Mac) brings it to the front from anywhere with the cursor in the message
box. "Quit Lore" on the tray menu ends it.

## Installers

    npm run desktop:build

The installer lands under `src-tauri/target/release/bundle/`: an NSIS `.exe` on Windows, a `.dmg` on Mac. The
window calls the server address with its own origin, so the assistant and the API allow it through
`LORE_CORS_ORIGINS` (see `.env.example`). Signing and auto-update are later steps.
