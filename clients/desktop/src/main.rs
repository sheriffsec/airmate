//! One desktop request. Only parent pipes carry requests and decisions.
//! Closing stdin stops the session, including during typing.
use std::io::{self, BufRead, Write};
use std::sync::{
    Arc,
    atomic::{AtomicBool, Ordering},
    mpsc,
};
use std::time::{Duration, Instant};

use freefall_client_core::backend::Backends;
use freefall_client_core::privacy::CaptureScope;
use freefall_client_core::protocol::{BrainEvent, Mode};
use freefall_client_core::safety::{UserEvent, UserEventKind};
use freefall_client_core::session::UserMonitor;
use freefall_client_core::transport::WsTransport;
use freefall_client_core::{Client, ClientConfig, fakes, owner};
#[cfg(target_os = "linux")]
use freefall_linux::CLIENT_NAME;
#[cfg(windows)]
use freefall_windows::CLIENT_NAME;
use serde::Deserialize;
use serde_json::{Value, json};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Request {
    provider: String,
    mode: Mode,
    target: Option<String>,
    text: String,
    share: bool,
    control: bool,
}

impl Request {
    fn validate(&self) -> Result<bool, String> {
        let fake = self.provider == "fake:demo";
        if self.text.trim().is_empty() || self.text.len() > 8192 {
            return Err("Enter a request up to 8192 bytes".into());
        }
        if fake && (self.mode != Mode::DryRun || self.target.is_some() || self.control || self.share) {
            return Err("Demo only supports simulated dry runs".into());
        }
        if !fake && (!self.share || self.control == self.mode.posts_nothing()) {
            return Err("Screen or input permission is missing".into());
        }
        if self.mode == Mode::Drive && self.target.is_some() {
            return Err("Drive can only control the full desktop".into());
        }
        if self.mode == Mode::Background && self.target.as_ref().is_none_or(|s| s.trim().is_empty()) {
            return Err("Background requires a running app name".into());
        }
        Ok(fake)
    }
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Reply {
    id: String,
    approved: bool,
}

fn emit(event: Value) -> Result<(), String> {
    writeln!(io::stdout().lock(), "{event}").map_err(|_| "The window closed".into())
}

#[cfg(target_os = "linux")]
fn desktop(cfg: &mut ClientConfig, target: Option<String>, compact: bool) -> Result<(Backends, UserMonitor), String> {
    use freefall_linux::{pixels, real_backends, require_monitor, user_monitor, with_cause};
    pixels::set_frame_width(if compact { 960 } else { 1920 });
    let real = real_backends(cfg.mode, target.as_deref())?;
    let monitor = require_monitor(cfg.mode, real.monitor).map_err(|why| with_cause(why, real.monitor_error))?;
    if let Some(name) = target {
        cfg.scope = CaptureScope::Private {
            display: 1,
            binding: real.target.ok_or("App unavailable")?,
            name,
        };
    }
    Ok((real.backends, user_monitor(monitor)))
}

#[cfg(windows)]
fn desktop(cfg: &mut ClientConfig, target: Option<String>, _compact: bool) -> Result<(Backends, UserMonitor), String> {
    use freefall_client_core::privacy::private_display;
    use freefall_windows::win;
    win::init()?;
    let binding = target.as_deref().map(win::find_target).transpose()?;
    let backends = win::backends(binding, cfg.mode == Mode::Background)?;
    if let (Some(name), Some(binding)) = (target, binding) {
        let displays = backends.capture.displays();
        let display = match displays.as_slice() {
            [only] => only.id,
            _ => private_display(binding, &displays, &backends.capture.windows())
                .ok_or("No display contains the chosen window")?,
        };
        cfg.scope = CaptureScope::Private { display, binding, name };
    }
    let monitor = win::monitor::Monitor::start()?;
    Ok((backends, Box::new(move || monitor.drain())))
}

fn run() -> Result<(), String> {
    let mut init = String::new();
    io::stdin().read_line(&mut init).map_err(|e| e.to_string())?;
    let req: Request = serde_json::from_str(&init).map_err(|_| "Invalid desktop request")?;
    let fake = req.validate()?;
    let url = std::env::var("FREEFALL_OWNER_BRAIN").map_err(|_| "Start from Airmate Desktop")?;
    let token = owner::from_env(&url).ok_or("No owner token")?;
    let mut cfg = ClientConfig::new(CLIENT_NAME);
    cfg.owner_token = Some(token);
    cfg.mode = req.mode;
    cfg.drive_consent = req.mode == Mode::Drive && req.control;
    let (tx, rx) = mpsc::channel();
    let stopped = Arc::new(AtomicBool::new(false));
    let flag = stopped.clone();
    std::thread::spawn(move || {
        for line in io::stdin().lock().lines() {
            let Ok(line) = line else { break };
            let Ok(reply) = serde_json::from_str::<Reply>(&line) else {
                break;
            };
            if tx.send(reply).is_err() {
                break;
            }
        }
        flag.store(true, Ordering::Release);
    });

    let compact = std::env::var("FREEFALL_LOW_MEMORY").as_deref() == Ok("1");
    let interval = Duration::from_millis(if compact { 667 } else { 250 });
    let (backends, mut monitor): (Backends, UserMonitor) = if fake {
        (fakes::backends(None).0, Box::new(Vec::new))
    } else {
        emit(json!({"status":"Waiting for desktop access…"}))?;
        desktop(&mut cfg, req.target, compact)?
    };
    let timeout = Duration::from_secs(6);
    let mut client = Client::new(cfg, WsTransport::connect(&url, timeout)?, backends);
    client.set_user_monitor(Box::new(move || {
        let mut events = monitor();
        if stopped.load(Ordering::Acquire) {
            events.extend(
                [UserEvent {
                    kind: UserEventKind::KeyDown { escape: true },
                    t: 0.,
                    tag: 0,
                }; 2],
            );
        }
        events
    }));
    client.enable_dialogs();
    let created = client.start(timeout)?;
    if created.provider.as_deref() != Some(&req.provider)
        || created.decider.as_deref() != Some("local")
        || created.stt.as_deref() != Some("off")
    {
        return Err("The model settings changed. No screen sent.".into());
    }
    let start = Instant::now();
    let mut sent = false;
    let mut last = None;
    let mut waiting = None;
    let mut errors = false;
    loop {
        client.poll_user()?;
        if client.stopped() {
            return emit(json!({"stopped":true}));
        }
        if start.elapsed() > Duration::from_secs(360) {
            return Err("Request timed out".into());
        }
        if let Ok(reply) = rx.try_recv() {
            client.answer_dialog(&reply.id, reply.approved)?;
            waiting = None;
        }
        if waiting.is_some_and(|deadline| Instant::now() >= deadline) {
            return Err("Confirmation expired. No approval sent.".into());
        }
        if waiting.is_none() && last.is_none_or(|at: Instant| at.elapsed() >= interval) {
            if client.capture_once()? {
                if !sent {
                    client.send_text(&req.text)?;
                    emit(json!({"status":"Working…"}))?;
                    sent = true;
                }
            } else if sent || start.elapsed() >= Duration::from_secs(5) {
                return Err(client
                    .log
                    .pop()
                    .unwrap_or("No usable screen. Check the shared window.".into()));
            }
            last = Some(Instant::now());
        }
        let event = client.pump(Duration::from_millis(40))?;
        for result in client.results.drain(..) {
            if let Some(error) = result.error {
                errors = true;
                emit(json!({"warning":error}))?;
            }
        }
        match event {
            Some(BrainEvent::ConfirmRequest(q)) => {
                waiting = Some(Instant::now() + Duration::from_secs_f64(q.countdown_s.clamp(0., 59.)));
                emit(json!({"confirm":q.summary,"id":q.confirm_id}))?;
            }
            Some(BrainEvent::Say(s)) => emit(json!({"say":s.text}))?,
            Some(BrainEvent::Commands(batch)) => {
                for cmd in batch.cmds {
                    emit(json!({"command":cmd.line}))?;
                }
            }
            Some(BrainEvent::Error(err)) => return Err(err.message),
            Some(BrainEvent::TaskUpdated(t)) if t.state == "done" || t.state == "stopped" => {
                client.release_input();
                return emit(json!({"finished":t.state,"notes":t.notes,"warnings":errors}));
            }
            _ => {}
        }
    }
}

fn main() {
    if let Err(err) = run() {
        let _ = emit(json!({"error":err}));
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn acting_is_explicit_and_demo_stays_offline() {
        let mut req = Request {
            provider: "fake:demo".into(),
            mode: Mode::DryRun,
            text: "hello".into(),
            target: None,
            share: false,
            control: false,
        };
        assert_eq!(req.validate(), Ok(true));
        req.mode = Mode::Drive;
        req.share = true;
        req.control = true;
        assert!(req.validate().is_err());
        req.provider = "chatgpt:".into();
        assert_eq!(req.validate(), Ok(false));
        req.control = false;
        assert!(req.validate().is_err());
        req.mode = Mode::Background;
        req.control = true;
        assert!(req.validate().is_err());
        req.target = Some("editor".into());
        assert_eq!(req.validate(), Ok(false));
        req.mode = Mode::Drive;
        assert!(req.validate().is_err());
    }
}
