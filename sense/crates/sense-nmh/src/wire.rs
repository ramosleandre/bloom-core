//! The two wire formats `sense-nmh` sits between, and what may cross from one to the other.
//!
//! - Browser side: native messaging. Each message is a 32-bit length in native byte order,
//!   then that many bytes of UTF-8 JSON. A host may send at most 1 MiB to the browser.
//! - Daemon side: the source protocol, newline-delimited JSON-RPC 2.0 (`spec/02-sources.md`).
//!
//! Both directions are a closed set: anything not listed here is dropped, so neither side can
//! use the bridge to say something the protocol does not allow.

use std::io::{self, Read, Write};

use sense_schema::protocol::{Patch, ReadResult, SourceHello};
use sense_schema::Channel;
use serde_json::{json, Value};

/// Largest message accepted from the browser. The extension caps each text near the engine's
/// 64 KiB, so a normal answer is well under 1 MiB; a larger one is a bug or an attack, and is
/// skipped (the read it answers times out), not relayed.
pub const MAX_FROM_BROWSER: usize = 8 * 1024 * 1024;
/// Largest message a native-messaging host may send to the browser.
pub const MAX_TO_BROWSER: usize = 1024 * 1024;

/// The source this bridge announces. It is fixed here, not taken from the extension.
pub const SOURCE_ID: &str = "ext.browser";
pub const PROVIDES: [&str; 5] = ["browser", "document", "document.text", "selection", "focus.element"];

/// One message read from the browser.
#[derive(Debug, PartialEq)]
pub enum Frame {
    Message(Value),
    /// A whole frame that cannot be used (too large, or not JSON). It was read to its end, so
    /// the stream is still in step and the next frame can be read.
    Skipped(&'static str),
}

/// Read one message from the browser. `Ok(None)` on a clean end of stream (the browser closed
/// the port, or exited). An error means the stream itself is broken (cut inside a frame).
pub fn read_frame(r: &mut impl Read) -> io::Result<Option<Frame>> {
    let mut len = [0u8; 4];
    match r.read_exact(&mut len) {
        Ok(()) => {}
        Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(None),
        Err(e) => return Err(e),
    }
    let len = u32::from_ne_bytes(len) as usize;
    if len > MAX_FROM_BROWSER {
        // Never buffered: read past it, and stay in step with the stream.
        let skipped = io::copy(&mut r.by_ref().take(len as u64), &mut io::sink())?;
        if skipped < len as u64 {
            return Err(io::ErrorKind::UnexpectedEof.into());
        }
        return Ok(Some(Frame::Skipped("message too large")));
    }
    let mut body = vec![0u8; len];
    r.read_exact(&mut body)?;
    Ok(Some(match serde_json::from_slice(&body) {
        Ok(v) => Frame::Message(v),
        Err(_) => Frame::Skipped("message is not JSON"),
    }))
}

/// Write one message to the browser, and flush it.
pub fn write_frame(w: &mut impl Write, value: &Value) -> io::Result<()> {
    let body = value.to_string();
    if body.len() > MAX_TO_BROWSER {
        return Err(io::Error::new(io::ErrorKind::InvalidInput, "message too large"));
    }
    w.write_all(&(body.len() as u32).to_ne_bytes())?;
    w.write_all(body.as_bytes())?;
    w.flush()
}

/// The first line sent to the daemon on every connection.
pub fn hello() -> Value {
    let hello = SourceHello {
        id: SOURCE_ID.into(),
        version: env!("CARGO_PKG_VERSION").into(),
        channel: Channel::AppExtension,
        provides: PROVIDES.map(String::from).to_vec(),
    };
    json!({ "jsonrpc": "2.0", "id": 0, "method": "source.hello", "params": hello })
}

/// A message from the extension, as it may be forwarded to the daemon. Only answers to reads
/// and observations pass, re-encoded from the typed protocol so nothing unknown slips through.
pub fn from_browser(msg: &Value) -> Option<Value> {
    let params = msg.get("params")?;
    match msg.get("method")?.as_str()? {
        "source.result" => {
            let result: ReadResult = serde_json::from_value(params.clone()).ok()?;
            Some(json!({ "jsonrpc": "2.0", "method": "source.result", "params": result }))
        }
        "source.observe" => {
            let patches: Vec<Patch> = serde_json::from_value(params.get("patches")?.clone()).ok()?;
            Some(json!({ "jsonrpc": "2.0", "method": "source.observe", "params": { "patches": patches } }))
        }
        _ => None,
    }
}

/// A line from the daemon, as it may be forwarded to the extension: the welcome (the answer to
/// our hello, renamed so the extension sees a plain notification) and read requests.
pub fn from_daemon(msg: &Value) -> Option<Value> {
    if msg.get("id") == Some(&json!(0)) {
        let result = msg.get("result")?;
        return Some(json!({ "method": "source.welcome", "params": result }));
    }
    match msg.get("method")?.as_str()? {
        "source.read" => {
            let p = msg.get("params")?;
            Some(json!({ "method": "source.read", "params": {
                "request_id": p.get("request_id")?.as_u64()?,
                "signals": p.get("signals")?.as_array()?.iter()
                    .filter_map(Value::as_str).collect::<Vec<_>>(),
                "deadline_ms": p.get("deadline_ms").and_then(Value::as_u64).unwrap_or(50),
            } }))
        }
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Cursor;

    fn framed(values: &[Value]) -> Vec<u8> {
        let mut out = Vec::new();
        for v in values {
            write_frame(&mut out, v).unwrap();
        }
        out
    }

    #[test]
    fn frames_round_trip_in_native_byte_order() {
        let a = json!({ "method": "source.result", "params": { "request_id": 1, "patches": [] } });
        let b = json!({ "text": "é and 日本" });
        let bytes = framed(&[a.clone(), b.clone()]);
        let len = a.to_string().len() as u32;
        assert_eq!(&bytes[..4], &len.to_ne_bytes());
        let mut r = Cursor::new(bytes);
        assert_eq!(read_frame(&mut r).unwrap(), Some(Frame::Message(a)));
        assert_eq!(read_frame(&mut r).unwrap(), Some(Frame::Message(b)));
        assert_eq!(read_frame(&mut r).unwrap(), None, "clean end of stream");
    }

    #[test]
    fn a_truncated_frame_is_an_error() {
        let mut bytes = framed(&[json!({ "a": 1 })]);
        bytes.pop();
        assert!(read_frame(&mut Cursor::new(bytes)).is_err());

        let mut cut = ((MAX_FROM_BROWSER + 1) as u32).to_ne_bytes().to_vec();
        cut.extend_from_slice(b"only a few bytes");
        assert!(read_frame(&mut Cursor::new(cut)).is_err());
    }

    #[test]
    fn an_oversized_or_malformed_frame_is_skipped_and_the_next_one_is_read() {
        let next = json!({ "method": "source.result", "params": { "request_id": 2, "patches": [] } });
        let mut bytes = ((MAX_FROM_BROWSER + 1) as u32).to_ne_bytes().to_vec();
        bytes.resize(4 + MAX_FROM_BROWSER + 1, b'x');
        bytes.extend_from_slice(&3u32.to_ne_bytes());
        bytes.extend_from_slice(b"{x}");
        bytes.extend(framed(std::slice::from_ref(&next)));
        let mut r = Cursor::new(bytes);
        assert_eq!(read_frame(&mut r).unwrap(), Some(Frame::Skipped("message too large")));
        assert_eq!(read_frame(&mut r).unwrap(), Some(Frame::Skipped("message is not JSON")));
        assert_eq!(read_frame(&mut r).unwrap(), Some(Frame::Message(next)));
        assert_eq!(read_frame(&mut r).unwrap(), None);
    }

    #[test]
    fn nothing_larger_than_the_browser_accepts_is_sent() {
        let big = json!({ "s": "x".repeat(MAX_TO_BROWSER) });
        let mut out = Vec::new();
        assert!(write_frame(&mut out, &big).is_err());
        assert!(out.is_empty());
    }

    #[test]
    fn the_hello_is_fixed_by_the_bridge() {
        let h = hello();
        assert_eq!(h["method"], "source.hello");
        assert_eq!(h["params"]["id"], "ext.browser");
        assert_eq!(h["params"]["channel"], "app_extension");
    }

    #[test]
    fn only_answers_and_observations_reach_the_daemon() {
        let result = json!({ "method": "source.result", "params": { "request_id": 7, "patches": [
            { "type": "browser_tab", "window": "1", "tab": "2", "focused": true, "selection": "hi" } ] } });
        let out = from_browser(&result).unwrap();
        assert_eq!(out["jsonrpc"], "2.0");
        assert_eq!(out["params"]["patches"][0]["selection"], "hi");

        // The extension cannot announce itself as another source, nor call the client API.
        for msg in [
            json!({ "method": "source.hello", "params": { "id": "linux.gnome" } }),
            json!({ "method": "capture", "params": {} }),
            json!({ "method": "source.result", "params": { "request_id": 1, "patches": [{ "type": "nope" }] } }),
            json!({ "method": "source.result" }),
            json!("source.result"),
        ] {
            assert_eq!(from_browser(&msg), None, "{msg}");
        }
    }

    #[test]
    fn only_the_welcome_and_reads_reach_the_extension() {
        let welcome =
            json!({ "jsonrpc": "2.0", "id": 0, "result": { "accepted": true, "config": { "level": "on_request" } } });
        assert_eq!(
            from_daemon(&welcome).unwrap(),
            json!({ "method": "source.welcome", "params": { "accepted": true, "config": { "level": "on_request" } } })
        );
        let read = json!({ "jsonrpc": "2.0", "method": "source.read", "params": {
            "request_id": 3, "signals": ["selection", 4], "deadline_ms": 40, "extra": "dropped" } });
        assert_eq!(
            from_daemon(&read).unwrap(),
            json!({ "method": "source.read", "params": { "request_id": 3, "signals": ["selection"], "deadline_ms": 40 } })
        );
        for msg in [
            json!({ "jsonrpc": "2.0", "id": 0, "error": { "code": "bad_request" } }),
            json!({ "jsonrpc": "2.0", "method": "eval", "params": { "code": "1" } }),
            json!({ "jsonrpc": "2.0", "method": "source.read", "params": { "signals": [] } }),
        ] {
            assert_eq!(from_daemon(&msg), None, "{msg}");
        }
    }
}
