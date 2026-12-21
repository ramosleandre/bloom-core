//! The relay: browser stdio on one side, the daemon socket on the other.
//!
//! The browser starts this process when the extension opens its native port and ends it by
//! closing stdin. The daemon may be absent, start later, or restart: the relay reconnects with
//! backoff and stays quiet, so the browser never shows an error (`spec/extensions.md`).

use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde_json::Value;

use crate::wire;

const RETRY_MS: [u64; 4] = [200, 1_000, 3_000, 10_000];
/// A daemon that has not taken a message within this time has stopped reading: the connection
/// is dropped and made again, so the bridge never freezes behind it.
const WRITE_TIMEOUT: Duration = Duration::from_secs(1);

/// The daemon's socket: `SENSE_SOCKET`, else `$XDG_RUNTIME_DIR/sense/sense.sock`, as the daemon
/// and the other extensions resolve it.
pub fn default_socket() -> PathBuf {
    if let Some(s) = std::env::var_os("SENSE_SOCKET").filter(|s| !s.is_empty()) {
        return PathBuf::from(s);
    }
    std::env::var_os("XDG_RUNTIME_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(std::env::temp_dir)
        .join("sense")
        .join("sense.sock")
}

pub fn debug_enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("SENSE_DEBUG").is_some())
}

/// The current daemon connection. The lock is held only to take or replace the handle, never
/// while writing to it.
type Daemon = Arc<Mutex<Option<Arc<UnixStream>>>>;

/// Relay until the browser closes its side. Returns when stdin ends.
pub fn run<R, W>(mut browser_in: R, browser_out: W, socket: PathBuf)
where
    R: Read,
    W: Write + Send + 'static,
{
    let out = Arc::new(Mutex::new(browser_out));
    let daemon: Daemon = Arc::new(Mutex::new(None));
    let stop = Arc::new(AtomicBool::new(false));
    let worker = {
        let (out, daemon, stop) = (out.clone(), daemon.clone(), stop.clone());
        std::thread::spawn(move || daemon_loop(&socket, &out, &daemon, &stop))
    };

    loop {
        let msg = match wire::read_frame(&mut browser_in) {
            Ok(Some(wire::Frame::Message(m))) => m,
            Ok(Some(wire::Frame::Skipped(why))) => {
                eprintln!("sense-nmh: skipped a message from the browser: {why}");
                continue;
            }
            Ok(None) => break,
            Err(e) => {
                eprintln!("sense-nmh: stopping, unreadable message from the browser: {e}");
                break;
            }
        };
        let Some(forward) = wire::from_browser(&msg) else {
            if debug_enabled() {
                eprintln!("sense-nmh: dropped a message from the browser that is not in the protocol");
            }
            continue;
        };
        let mut line = forward.to_string();
        line.push('\n');
        if debug_enabled() {
            eprintln!("sense-nmh: browser → daemon, {} bytes", line.len());
        }
        // No daemon: nobody asked, nothing to deliver. The message is dropped.
        let Some(stream) = daemon.lock().unwrap().clone() else {
            continue;
        };
        if (&*stream).write_all(line.as_bytes()).is_err() {
            // Gone, or stopped reading for `WRITE_TIMEOUT`: end this connection. The reader
            // thread sees it end and connects again.
            if debug_enabled() {
                eprintln!("sense-nmh: the daemon did not take a message, reconnecting");
            }
            let _ = stream.shutdown(std::net::Shutdown::Both);
        }
    }

    stop.store(true, Ordering::SeqCst);
    if let Some(s) = daemon.lock().unwrap().as_ref() {
        let _ = s.shutdown(std::net::Shutdown::Both);
    }
    let _ = worker.join();
}

fn daemon_loop<W: Write>(socket: &Path, out: &Arc<Mutex<W>>, daemon: &Daemon, stop: &AtomicBool) {
    let mut attempt = 0usize;
    while !stop.load(Ordering::SeqCst) {
        if let Some(stream) = connect(socket) {
            attempt = 0;
            serve(stream, out, daemon, stop);
            *daemon.lock().unwrap() = None;
            if debug_enabled() {
                eprintln!("sense-nmh: daemon connection closed");
            }
        }
        let wait = Duration::from_millis(RETRY_MS[attempt.min(RETRY_MS.len() - 1)]);
        attempt += 1;
        let until = Instant::now() + wait;
        while Instant::now() < until && !stop.load(Ordering::SeqCst) {
            std::thread::sleep(Duration::from_millis(50));
        }
    }
}

fn connect(socket: &Path) -> Option<UnixStream> {
    let mut stream = UnixStream::connect(socket).ok()?;
    stream.set_write_timeout(Some(WRITE_TIMEOUT)).ok()?;
    let mut line = wire::hello().to_string();
    line.push('\n');
    stream.write_all(line.as_bytes()).ok()?;
    if debug_enabled() {
        eprintln!("sense-nmh: connected to the daemon as {}", wire::SOURCE_ID);
    }
    Some(stream)
}

fn serve<W: Write>(stream: UnixStream, out: &Arc<Mutex<W>>, daemon: &Daemon, stop: &AtomicBool) {
    let Ok(reader) = stream.try_clone() else { return };
    *daemon.lock().unwrap() = Some(Arc::new(stream));
    if stop.load(Ordering::SeqCst) {
        return;
    }
    for line in BufReader::new(reader).lines() {
        let Ok(line) = line else { return };
        let Ok(msg) = serde_json::from_str::<Value>(&line) else {
            continue;
        };
        let Some(forward) = wire::from_daemon(&msg) else {
            continue;
        };
        if debug_enabled() {
            eprintln!("sense-nmh: daemon → browser, {} bytes", line.len());
        }
        if wire::write_frame(&mut *out.lock().unwrap(), &forward).is_err() {
            // The browser is gone; stdin will end too.
            return;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::os::unix::net::UnixListener;

    fn frame(r: &mut UnixStream) -> Value {
        match wire::read_frame(r).unwrap().unwrap() {
            wire::Frame::Message(v) => v,
            other => panic!("{other:?}"),
        }
    }

    fn read_line(r: &mut BufReader<UnixStream>) -> Value {
        let mut line = String::new();
        r.read_line(&mut line).unwrap();
        serde_json::from_str(&line).unwrap()
    }

    /// The whole chain without a browser or a daemon: a fake daemon on a socket in a temporary
    /// directory, and a socket pair standing for the browser's pipes.
    #[test]
    fn relays_both_ways_and_reconnects_when_the_daemon_restarts() {
        let dir = std::env::temp_dir().join(format!("sense-nmh-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let socket = dir.join("sense.sock");
        let listener = UnixListener::bind(&socket).unwrap();

        let (mut browser, host_side) = UnixStream::pair().unwrap();
        browser.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
        let host_in = host_side.try_clone().unwrap();
        let relay = std::thread::spawn(move || run(host_in, host_side, socket));

        for round in 0..2 {
            let (conn, _) = listener.accept().unwrap();
            conn.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
            let mut from_relay = BufReader::new(conn.try_clone().unwrap());
            let mut to_relay = conn;

            let hello = read_line(&mut from_relay);
            assert_eq!(hello["method"], "source.hello", "round {round}");
            assert_eq!(hello["params"]["id"], "ext.browser");
            writeln!(
                to_relay,
                "{}",
                json!({ "jsonrpc": "2.0", "id": 0, "result": { "accepted": true, "config": { "level": "on_request" } } })
            )
            .unwrap();
            assert_eq!(frame(&mut browser)["method"], "source.welcome");

            writeln!(
                to_relay,
                "{}",
                json!({ "jsonrpc": "2.0", "method": "source.read", "params": { "request_id": 9, "signals": ["selection"], "deadline_ms": 50 } })
            )
            .unwrap();
            let read = frame(&mut browser);
            assert_eq!(read["params"]["request_id"], 9);

            // Something outside the protocol is dropped; the answer goes through.
            wire::write_frame(&mut browser, &json!({ "method": "capture", "params": {} })).unwrap();
            // So is a message too large to relay: the bridge reads past it and goes on.
            let huge = wire::MAX_FROM_BROWSER + 1;
            browser.write_all(&(huge as u32).to_ne_bytes()).unwrap();
            browser.write_all(&vec![b' '; huge]).unwrap();
            wire::write_frame(
                &mut browser,
                &json!({ "method": "source.result", "params": { "request_id": 9, "patches": [
                    { "type": "browser_tab", "window": "1", "tab": "2", "focused": true, "selection": "picked" } ] } }),
            )
            .unwrap();
            let result = read_line(&mut from_relay);
            assert_eq!(result["method"], "source.result");
            assert_eq!(result["params"]["patches"][0]["selection"], "picked");
            // The daemon goes away: the next round checks that the relay comes back.
            drop(from_relay);
            drop(to_relay);
        }

        // The browser closes the port: the relay ends.
        browser.shutdown(std::net::Shutdown::Both).unwrap();
        relay.join().unwrap();
        let _ = std::fs::remove_dir_all(&dir);
    }

    /// A daemon that accepts the connection and then never reads: the bridge must not freeze
    /// behind it. It gives up on that connection and makes a new one.
    #[test]
    fn a_daemon_that_stops_reading_does_not_freeze_the_bridge() {
        let dir = std::env::temp_dir().join(format!("sense-nmh-stuck-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let socket = dir.join("sense.sock");
        let listener = UnixListener::bind(&socket).unwrap();

        let (browser, host_side) = UnixStream::pair().unwrap();
        let host_in = host_side.try_clone().unwrap();
        let relay = std::thread::spawn(move || run(host_in, host_side, socket));

        let (stuck, _) = listener.accept().unwrap();
        let answer = json!({ "method": "source.result", "params": { "request_id": 1, "patches": [
            { "type": "browser_tab", "window": "1", "tab": "2", "focused": true, "selection": "x".repeat(200_000) } ] } });
        // Far more than the socket buffers hold. Without the timeout this blocks for ever.
        let started = Instant::now();
        let writer = {
            let mut browser = browser.try_clone().unwrap();
            std::thread::spawn(move || {
                for _ in 0..40 {
                    wire::write_frame(&mut browser, &answer).unwrap();
                }
            })
        };
        let (fresh, _) = listener.accept().unwrap();
        assert!(started.elapsed() < Duration::from_secs(3), "{:?}", started.elapsed());
        // The new connection is read: the messages still coming from the browser reach it.
        fresh.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
        let mut fresh = BufReader::new(fresh);
        assert_eq!(read_line(&mut fresh)["method"], "source.hello");
        assert_eq!(read_line(&mut fresh)["method"], "source.result");
        let drain = std::thread::spawn(move || std::io::copy(&mut fresh, &mut std::io::sink()));
        writer.join().unwrap();
        drop(stuck);

        browser.shutdown(std::net::Shutdown::Both).unwrap();
        relay.join().unwrap();
        let _ = drain.join();
        let _ = std::fs::remove_dir_all(&dir);
    }
}
