// The desktop window: a Tauri shell around the panel. No console window on Windows in release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    lore_desktop_lib::run()
}
