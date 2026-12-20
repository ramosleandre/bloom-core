use std::sync::Mutex;
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

#[derive(Default)]
pub struct ExecutionWindows(Mutex<Vec<String>>);

#[tauri::command]
pub fn close_execution(window: tauri::WebviewWindow) -> Result<(), String> {
    if !window.label().starts_with("run-") {
        return Err("Only execution windows can be closed this way".into());
    }
    window.close().map_err(|error| error.to_string())
}

#[tauri::command]
pub fn hide_execution(app: tauri::AppHandle, execution_id: String) -> Result<(), String> {
    if !valid_id(&execution_id) { return Err("Invalid execution identifier".into()); }
    if let Some(window) = app.get_webview_window(&format!("run-{execution_id}")) {
        window.hide().map_err(|error| error.to_string())?;
    }
    Ok(())
}

fn valid_id(id: &str) -> bool {
    id.len() == 36
        && id.bytes().enumerate().all(|(i, b)| {
            if [8, 13, 18, 23].contains(&i) {
                b == b'-'
            } else {
                b.is_ascii_hexdigit()
            }
        })
}

fn present(window: &tauri::WebviewWindow) -> Result<(), String> {
    // Background focus requests may be rejected by the desktop. Keep the newly
    // presented window above ordinary apps until it receives focus, then release it.
    window.set_always_on_top(true).map_err(|e| e.to_string())?;
    window.show().map_err(|e| e.to_string())?;
    window.unminimize().map_err(|e| e.to_string())?;
    window.set_focus().map_err(|e| e.to_string())?;
    if window.is_focused().map_err(|e| e.to_string())? {
        window.set_always_on_top(false).map_err(|e| e.to_string())?;
    }
    Ok(())
}

// Async window creation also avoids re-entering WebView2's IPC handler on Windows.
#[tauri::command]
pub async fn open_execution(
    app: tauri::AppHandle,
    execution_id: String,
    active_execution_id: Option<String>,
) -> Result<(), String> {
    if !valid_id(&execution_id) {
        return Err("Invalid execution identifier".into());
    }
    let label = format!("run-{execution_id}");
    let registry = app.state::<ExecutionWindows>();
    let mut windows = registry.0.lock().map_err(|e| e.to_string())?;
    windows.retain(|old| old != &label && app.get_webview_window(old).is_some());
    // Only the latest presentation has priority; old unactivated results must not
    // cover a newer result or remain pinned after another window is requested.
    for old in windows.iter() {
        if let Some(window) = app.get_webview_window(old) {
            window.set_always_on_top(false).map_err(|e| e.to_string())?;
        }
    }
    if let Some(window) = app.get_webview_window(&label) {
        windows.push(label);
        return present(&window);
    }
    // A WebKit view has a significant footprint. Keep at most three result windows and
    // release the oldest view, preserving its persisted result and the active question.
    if windows.len() >= 3 {
        let protected = active_execution_id.map(|id| format!("run-{id}"));
        let oldest = windows
            .iter()
            .position(|old| Some(old) != protected.as_ref())
            .ok_or("Close a result window before opening another")?;
        if let Some(window) = app.get_webview_window(&windows.remove(oldest)) {
            window.destroy().map_err(|e| e.to_string())?;
        }
    }
    let launch = std::env::var("BLOOM_UI_URL").map_err(|e| e.to_string())?;
    let mut url = launch.parse::<tauri::Url>().map_err(|e| e.to_string())?;
    if url.host_str() != Some("127.0.0.1") || url.scheme() != "http" {
        return Err("Local Bloom server required".into());
    }
    url.query_pairs_mut()
        .append_pair("view", "run")
        .append_pair("execution", &execution_id);
    let window = WebviewWindowBuilder::new(&app, &label, WebviewUrl::External(url))
        .title("Bloom · Your action")
        .inner_size(560.0, 680.0)
        .min_inner_size(400.0, 420.0)
        .visible_on_all_workspaces(true)
        .visible(false)
        .build()
        .map_err(|e| e.to_string())?;
    let handle = window.clone();
    window.on_window_event(move |event| {
        if let tauri::WindowEvent::Focused(true) = event {
            let _ = handle.set_always_on_top(false);
        }
    });
    windows.push(label);
    present(&window)
}

#[cfg(test)]
mod tests {
    use super::valid_id;
    #[test]
    fn window_ids_cannot_change_the_url_or_label() {
        assert!(valid_id("9b7ad920-6e8f-4fbf-b5ab-651f3f66b475"));
        assert!(!valid_id("../main?token=secret"));
        assert!(!valid_id("00000000_0000-0000-0000-000000000000"));
    }
}
