//! Investment OS — macOS desktop shell.
//!
//! Responsibilities (design-brief-desktop/03 §组件图):
//!   * own the window, the Dock icon and application lifetime;
//!   * spawn the Python bridge sidecar, capture its logs, and terminate it on quit;
//!   * hand the webview the loopback port + per-session token it needs, and nothing else.
//!
//! The webview never gets shell access: it can only reach the token-protected loopback
//! port. All money is computed by the Python ledger, never by the UI.

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::net::TcpListener;
use std::path::PathBuf;
use std::sync::Mutex;

use tauri::{Manager, RunEvent, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

/// Must match `investment_os/api/__main__.py`; used only to redact the token from logs.
const HANDSHAKE_PREFIX: &str = "INVESTMENT_OS_BRIDGE ";

/// Owns the sidecar process so it can be killed on exit.
struct BridgeProcess(Mutex<Option<CommandChild>>);

/// `~/Library/Application Support/com.investmentos.desktop`, overridable for testing.
fn app_data_dir() -> PathBuf {
    if let Ok(dir) = std::env::var("INVESTMENT_OS_DATA_DIR") {
        return PathBuf::from(dir);
    }
    let home = std::env::var("HOME").unwrap_or_else(|_| ".".to_string());
    PathBuf::from(home)
        .join("Library")
        .join("Application Support")
        .join("com.investmentos.desktop")
}

/// Ask the OS for an unused loopback port. The sidecar binds it a moment later; if
/// something races us the UI shows an honest connection error rather than bad data.
fn pick_free_port() -> u16 {
    TcpListener::bind("127.0.0.1:0")
        .ok()
        .and_then(|listener| listener.local_addr().ok())
        .map(|addr| addr.port())
        .unwrap_or(0)
}

/// A fresh 256-bit session token. Never written to the log, never in a URL.
fn new_token() -> String {
    format!("{}{}", uuid::Uuid::new_v4().simple(), uuid::Uuid::new_v4().simple())
}

fn append_log(path: &PathBuf, line: &str) {
    if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(file, "{line}");
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _argv, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_shell::init())
        .manage(BridgeProcess(Mutex::new(None)))
        .setup(|app| {
            let handle = app.handle().clone();
            let data_dir = app_data_dir();
            let dirs_ok = fs::create_dir_all(data_dir.join("data")).is_ok()
                && fs::create_dir_all(data_dir.join("logs")).is_ok();

            let db_path = std::env::var("INVESTMENT_OS_DB")
                .map(PathBuf::from)
                .unwrap_or_else(|_| data_dir.join("data").join("investment_os.db"));
            let log_path = data_dir.join("logs").join("bridge.log");
            let port = pick_free_port();
            let token = new_token();

            let mut bridge_started = false;
            if dirs_ok && port != 0 {
                let args = [
                    "--db".to_string(),
                    db_path.to_string_lossy().to_string(),
                    "--port".to_string(),
                    port.to_string(),
                    "--token".to_string(),
                    token.clone(),
                    // The sidecar exits when this pid disappears, so a crashed shell can
                    // never leave a headless service (and its port) behind.
                    "--parent-pid".to_string(),
                    std::process::id().to_string(),
                ];
                match handle
                    .shell()
                    .sidecar("investment-os-bridge")
                    .and_then(|command| command.args(args).spawn())
                {
                    Ok((mut rx, child)) => {
                        *app.state::<BridgeProcess>().0.lock().unwrap() = Some(child);
                        bridge_started = true;
                        let log_target = log_path.clone();
                        append_log(&log_target, "[shell] bridge sidecar spawned");
                        tauri::async_runtime::spawn(async move {
                            while let Some(event) = rx.recv().await {
                                match event {
                                    CommandEvent::Stdout(bytes) | CommandEvent::Stderr(bytes) => {
                                        let text = String::from_utf8_lossy(&bytes);
                                        for line in text.lines() {
                                            // The bridge handshake carries the session token; it must
                                            // never reach a log file on disk.
                                            if line.starts_with(HANDSHAKE_PREFIX) {
                                                append_log(&log_target, "[shell] bridge handshake received");
                                            } else {
                                                append_log(&log_target, line);
                                            }
                                        }
                                    }
                                    CommandEvent::Terminated(payload) => {
                                        append_log(&log_target, &format!("[shell] bridge exited: {payload:?}"));
                                    }
                                    _ => {}
                                }
                            }
                        });
                    }
                    Err(error) => {
                        append_log(&log_path, &format!("[shell] failed to spawn bridge: {error}"));
                        eprintln!("failed to spawn bridge sidecar: {error}");
                    }
                }
            }

            // The desktop flag is ALWAYS set: if the bridge is missing, the UI must say so
            // rather than silently fall back to design-demo numbers.
            let init_script = if bridge_started {
                format!(
                    "window.__INVESTMENT_OS_DESKTOP__ = true;\nwindow.__INVESTMENT_OS_BRIDGE__ = {{ port: {}, token: {}, db: {} }};",
                    port,
                    serde_json::to_string(&token).unwrap_or_else(|_| "\"\"".into()),
                    serde_json::to_string(&db_path.to_string_lossy().to_string())
                        .unwrap_or_else(|_| "null".into()),
                )
            } else {
                "window.__INVESTMENT_OS_DESKTOP__ = true;".to_string()
            };

            let window = WebviewWindowBuilder::new(&handle, "main", WebviewUrl::App("index.html".into()))
                .title("Investment OS")
                .inner_size(1440.0, 900.0)
                .min_inner_size(1040.0, 660.0)
                .initialization_script(&init_script)
                .build()?;
            let _ = window.set_focus();
            Ok(())
        })
        .on_window_event(|window, event| {
            // Gate 1 semantics: closing the main window quits the app and the sidecar.
            // Background/tray residency is a P1 feature and must be opt-in, never implicit.
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                window.app_handle().exit(0);
            }
        })
        .build(tauri::generate_context!())
        .expect("failed to build Investment OS")
        .run(|handle, event| {
            if matches!(event, RunEvent::ExitRequested { .. } | RunEvent::Exit) {
                if let Some(bridge) = handle.try_state::<BridgeProcess>() {
                    if let Some(child) = bridge.0.lock().unwrap().take() {
                        let _ = child.kill();
                    }
                }
            }
        });
}
