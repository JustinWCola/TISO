#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::{
    io::{self, BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{mpsc, Mutex},
    thread,
    time::{Duration, Instant},
};
#[cfg(target_os = "linux")]
use tauri::menu::Submenu;
use tauri::{
    menu::{Menu, MenuItem},
    path::BaseDirectory,
    tray::TrayIconBuilder,
    webview::PageLoadEvent,
    AppHandle, Manager, RunEvent, WebviewUrl, WebviewWindowBuilder, WindowEvent,
};
use tauri_plugin_dialog::{DialogExt, MessageDialogKind};
use tauri_plugin_opener::OpenerExt;

const TRAY_ID: &str = "tiso-tray";

struct Backend(Child);

impl Backend {
    fn start(binary: &Path, data_dir: &Path) -> io::Result<(Self, u16)> {
        let mut command = Command::new(binary);
        command
            .arg(data_dir)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::null());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }

        let mut backend = Self(command.spawn()?);
        let stdout = backend.0.stdout.take().expect("piped stdout");
        let (send, receive) = mpsc::channel();
        thread::spawn(move || {
            let mut line = String::new();
            let port = BufReader::new(stdout)
                .read_line(&mut line)
                .ok()
                .and_then(|_| line.trim().parse::<u16>().ok())
                .filter(|port| *port > 0);
            let _ = send.send(port);
        });
        let port = receive
            .recv_timeout(Duration::from_secs(30))
            .ok()
            .flatten()
            .ok_or_else(|| io::Error::other("TISO service did not start"))?;
        Ok((backend, port))
    }
}

impl Drop for Backend {
    fn drop(&mut self) {
        drop(self.0.stdin.take());
        let deadline = Instant::now() + Duration::from_secs(5);
        while matches!(self.0.try_wait(), Ok(None)) && Instant::now() < deadline {
            thread::sleep(Duration::from_millis(25));
        }
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn show_window(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn setup_tray(app: &AppHandle) -> tauri::Result<()> {
    let open = MenuItem::with_id(app, "open", "打开 TISO", true, None::<&str>)?;
    let quit = MenuItem::with_id(app, "quit", "退出 TISO", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&open, &quit])?;
    TrayIconBuilder::with_id(TRAY_ID)
        .icon(app.default_window_icon().unwrap().clone())
        .tooltip("TISO")
        .menu(&menu)
        .build(app)?;
    Ok(())
}

fn open_window(app: &AppHandle, port: u16, smoke_test: bool) -> tauri::Result<()> {
    let origin = format!("http://127.0.0.1:{port}/")
        .parse::<tauri::Url>()
        .expect("loopback URL");
    let trusted_origin = origin.origin();
    let external = app.clone();
    let mut window = WebviewWindowBuilder::new(app, "main", WebviewUrl::External(origin.clone()))
        .title("TISO")
        .inner_size(1280.0, 800.0)
        .min_inner_size(800.0, 560.0)
        .on_navigation(move |url| url.origin() == trusted_origin)
        .on_new_window(move |url, _| {
            if url.scheme() == "https"
                && matches!(
                    url.host_str(),
                    Some("lbs.amap.com" | "www.openstreetmap.org")
                )
            {
                let _ = external.opener().open_url(url.as_str(), None::<&str>);
            }
            tauri::webview::NewWindowResponse::Deny
        });
    if smoke_test {
        window = window.on_page_load(move |webview, payload| {
            if payload.event() == PageLoadEvent::Finished && payload.url() == &origin {
                let expected_menu = cfg!(target_os = "linux");
                webview
                    .app_handle()
                    .exit(i32::from(webview.menu().is_some() != expected_menu));
            }
        });
    }
    window.build()?;
    Ok(())
}

fn main() {
    let mut args = std::env::args_os().skip(1);
    let smoke_dir = (args.next().as_deref() == Some(std::ffi::OsStr::new("--smoke-test")))
        .then(|| PathBuf::from(args.next().expect("smoke test data directory")));
    let smoke_test = smoke_dir.is_some();
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            show_window(app)
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Mutex::<Option<Backend>>::default())
        .on_menu_event(|app, event| match event.id().as_ref() {
            "open" => show_window(app),
            "quit" => app.exit(0),
            _ => {}
        })
        .setup(move |app| {
            #[cfg(target_os = "linux")]
            {
                let quit = MenuItem::with_id(app, "quit", "退出 TISO", true, Some("Ctrl+Q"))?;
                let menu = Submenu::with_items(app, "TISO", true, &[&quit])?;
                app.set_menu(Menu::with_items(app, &[&menu])?)?;
            }
            let data_dir = match smoke_dir {
                Some(path) => path,
                None => app.path().app_local_data_dir()?,
            };
            let binary = app.path().resolve(
                format!("tiso-server/tiso-server{}", std::env::consts::EXE_SUFFIX),
                BaseDirectory::Resource,
            )?;
            let handle = app.handle().clone();
            thread::spawn(move || {
                let result = Backend::start(&binary, &data_dir);
                let ui = handle.clone();
                let _ = handle.run_on_main_thread(move || {
                    let opened =
                        result
                            .map_err(|err| err.to_string())
                            .and_then(|(backend, port)| {
                                *ui.state::<Mutex<Option<Backend>>>().lock().unwrap() =
                                    Some(backend);
                                if !smoke_test {
                                    let _ = setup_tray(&ui);
                                }
                                open_window(&ui, port, smoke_test).map_err(|err| err.to_string())
                            });
                    if let Err(error) = opened {
                        if smoke_test {
                            ui.exit(1);
                        } else {
                            ui.dialog()
                                .message(format!("无法启动 TISO。\n{error}"))
                                .title("TISO")
                                .kind(MessageDialogKind::Error)
                                .show(move |_| ui.exit(1));
                        }
                    }
                });
            });
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if window.app_handle().tray_by_id(TRAY_ID).is_some() || window.menu().is_some() {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("failed to initialize TISO");

    app.run(|app, event| {
        if let RunEvent::Exit = event {
            let backend = app.state::<Mutex<Option<Backend>>>().lock().unwrap().take();
            drop(backend);
        }
    });
}
