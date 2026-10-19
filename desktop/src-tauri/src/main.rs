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

use tauri::{LogicalPosition, LogicalSize, Manager, RunEvent, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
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

/// Persisted window geometry. Stored in **logical** points so a Retina display does not
/// double the size on the next launch; the monitor work area is converted to points too.
#[derive(serde::Serialize, serde::Deserialize, Clone, Copy, Debug)]
struct WindowState {
    width: f64,
    height: f64,
    x: f64,
    y: f64,
    maximized: bool,
}

fn window_state_path() -> PathBuf {
    app_data_dir().join("window-state.json")
}

fn load_window_state() -> Option<WindowState> {
    let text = fs::read_to_string(window_state_path()).ok()?;
    serde_json::from_str(&text).ok()
}

/// Save only on a normal close/quit. A fullscreen state is deliberately not persisted:
/// the next launch must never be forced into fullscreen.
fn save_window_state(window: &WebviewWindow) {
    if window.label() != "main" || window.is_fullscreen().unwrap_or(false) {
        return;
    }
    let (Ok(size), Ok(position)) = (window.inner_size(), window.outer_position()) else {
        return;
    };
    let scale = window.scale_factor().unwrap_or(1.0);
    let state = WindowState {
        width: size.width as f64 / scale,
        height: size.height as f64 / scale,
        x: position.x as f64 / scale,
        y: position.y as f64 / scale,
        maximized: window.is_maximized().unwrap_or(false),
    };
    let path = window_state_path();
    if let Some(parent) = path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    match serde_json::to_string_pretty(&state) {
        Ok(text) => {
            if let Err(error) = fs::write(&path, text) {
                append_log(
                    &app_data_dir().join("logs").join("bridge.log"),
                    &format!("[shell] window state save failed: {error}"),
                );
            }
        }
        Err(error) => append_log(
            &app_data_dir().join("logs").join("bridge.log"),
            &format!("[shell] window state encode failed: {error}"),
        ),
    }
}

/// Keep a restored window on a real screen. If the saved monitor is gone, fall back to
/// the first available monitor and clamp both size and origin into its work area.
fn clamp_window_to_monitor(window: &WebviewWindow, state: WindowState) -> (f64, f64, f64, f64) {
    let monitors = window.available_monitors().unwrap_or_default();
    if monitors.is_empty() {
        return (state.width, state.height, state.x, state.y);
    }

    let mut chosen = &monitors[0];
    for monitor in &monitors {
        let scale = monitor.scale_factor();
        let area = monitor.work_area();
        let left = area.position.x as f64 / scale;
        let top = area.position.y as f64 / scale;
        let right = left + area.size.width as f64 / scale;
        let bottom = top + area.size.height as f64 / scale;
        let centre_x = state.x + state.width / 2.0;
        let centre_y = state.y + 40.0;
        if centre_x >= left && centre_x <= right && centre_y >= top && centre_y <= bottom {
            chosen = monitor;
            break;
        }
    }

    let scale = chosen.scale_factor();
    let area = chosen.work_area();
    let left = area.position.x as f64 / scale;
    let top = area.position.y as f64 / scale;
    let area_width = area.size.width as f64 / scale;
    let area_height = area.size.height as f64 / scale;
    let max_width = area_width.max(1040.0);
    let max_height = area_height.max(660.0);
    let width = state.width.min(max_width).max(1040.0);
    let height = state.height.min(max_height).max(660.0);
    // A window larger than the screen fills the work area; otherwise keep at least
    // 240 pt of width and 44 pt of title bar visible so it can always be dragged back.
    let x = if width >= area_width - 40.0 {
        left
    } else {
        state
            .x
            .clamp(left - width + 240.0, left + area_width - 240.0)
    };
    let y = if height >= area_height - 40.0 {
        top
    } else {
        state.y.clamp(top, top + area_height - 44.0)
    };
    (width, height, x, y)
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, argv, _cwd| {
            // A second launch with `--quit` is a deterministic, TCC-free way to ask the
            // running instance to save its window state and exit. Used by maintenance
            // scripts and the window-state acceptance test.
            if argv.iter().any(|arg| arg == "--quit") {
                if let Some(window) = app.get_webview_window("main") {
                    save_window_state(&window);
                }
                app.exit(0);
                return;
            }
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
                    // SECURITY (L-21): the session token is NOT passed on the command line.
                    // Anything in argv is visible to every process of the same user via
                    // `ps`, so the token is written to the sidecar's stdin instead.
                    "--token-stdin".to_string(),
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
                    Ok((mut rx, mut child)) => {
                        // Hand the token over the pipe and close it by dropping our side.
                        // The sidecar reads exactly one line during startup.
                        match child.write(format!("{token}\n").as_bytes()) {
                            Ok(()) => {}
                            Err(error) => append_log(
                                &log_path,
                                &format!("[shell] failed to hand the session token to the bridge: {error}"),
                            ),
                        }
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

            let saved_state = load_window_state();
            let window = WebviewWindowBuilder::new(&handle, "main", WebviewUrl::App("index.html".into()))
                .title("Investment OS")
                .inner_size(1120.0, 720.0)
                .min_inner_size(1040.0, 660.0)
                .visible(false)
                .initialization_script(&init_script)
                .build()?;

            let _ = window.show();
            match saved_state {
                Some(state) => {
                    let (width, height, x, y) = clamp_window_to_monitor(&window, state);
                    let _ = window.set_size(LogicalSize::new(width, height));
                    let _ = window.set_position(LogicalPosition::new(x, y));
                    if state.maximized {
                        let _ = window.maximize();
                    }
                    append_log(
                        &log_path,
                        &format!(
                            "[shell] window restored: {width:.0}x{height:.0} at ({x:.0},{y:.0}) maximized={}",
                            state.maximized
                        ),
                    );
                }
                None => {
                    let _ = window.center();
                    append_log(&log_path, "[shell] window default: 1120x720 centered");
                }
            }
            let _ = window.set_focus();
            Ok(())
        })
        .on_window_event(|window, event| {
            // Gate 1 semantics: closing the main window quits the app and the sidecar.
            // Background/tray residency is a P1 feature and must be opt-in, never implicit.
            if let tauri::WindowEvent::CloseRequested { .. } = event {
                if let Some(main) = window.app_handle().get_webview_window("main") {
                    save_window_state(&main);
                }
                window.app_handle().exit(0);
            }
        })
        .build(tauri::generate_context!())
        .expect("failed to build Investment OS")
        .run(|handle, event| {
            if matches!(event, RunEvent::ExitRequested { .. } | RunEvent::Exit) {
                if let Some(window) = handle.get_webview_window("main") {
                    save_window_state(&window);
                }
                if let Some(bridge) = handle.try_state::<BridgeProcess>() {
                    if let Some(child) = bridge.0.lock().unwrap().take() {
                        let _ = child.kill();
                    }
                }
            }
        });
}
