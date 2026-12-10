//! Lore's desktop window. The shell opens one window on the panel's pages; everything the person does runs in
//! the page and reaches the assistant and the API over the network, as the browser panel does.
//!
//! The window lives in the tray: closing it hides it, the tray icon or its menu brings it back, and a hotkey,
//! Ctrl+Shift+L (Cmd+Shift+L on a Mac), brings it to the front from anywhere and tells the page to put the cursor
//! in the message box. Quit is on the tray menu. Native confirmation of decisions comes in a later step.

use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, Manager, WindowEvent};
use tauri_plugin_global_shortcut::ShortcutState;

const HOTKEY: &str = "CmdOrCtrl+Shift+L";
const FOCUS_EVENT: &str = "lore:focus"; // the page listens and focuses the message box

/// Shows the window, brings it to the front and asks the page for the cursor in the message box.
fn bring_up(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
        let _ = window.emit(FOCUS_EVENT, ());
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_shortcuts([HOTKEY])
                .expect("the hotkey is a valid shortcut")
                .with_handler(|app, _shortcut, event| {
                    if matches!(event.state, ShortcutState::Pressed) {
                        bring_up(app);
                    }
                })
                .build(),
        )
        .setup(|app| {
            let open = MenuItem::with_id(app, "open", "Open Lore", true, Some(HOTKEY))?;
            let quit = MenuItem::with_id(app, "quit", "Quit Lore", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&open, &quit])?;
            TrayIconBuilder::with_id("lore")
                .icon(app.default_window_icon().expect("the bundle has an icon").clone())
                .tooltip("Lore")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, event| match event.id.as_ref() {
                    "open" => bring_up(app),
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = event {
                        bring_up(tray.app_handle());
                    }
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close(); // closing hides; Quit is on the tray menu
                let _ = window.hide();
            }
        })
        .run(tauri::generate_context!())
        .expect("Lore could not open its window");
}
