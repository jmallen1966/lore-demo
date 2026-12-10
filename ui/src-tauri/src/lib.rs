//! Lore's desktop window. The shell opens one window on the panel's pages; everything the person does runs in
//! the page and reaches the assistant and the API over the network, as the browser panel does. Tray, hotkey and
//! native confirmation of decisions come in later steps.

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("Lore could not open its window");
}
