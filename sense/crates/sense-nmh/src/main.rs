//! `sense-nmh`: the native-messaging bridge of the browser extension (`ext.browser`).
//!
//! Browsers only let an extension talk to a local program through native messaging: the
//! browser starts this program and speaks to it over stdin and stdout. It relays between that
//! and the daemon's socket, speaking the source protocol (`sense/spec/02-sources.md`,
//! `extensions.md`). It holds no state, stores nothing and logs no content.
//!
//! Not written yet: the install-time token sources must present (`04-privacy-security.md`,
//! "Who may connect"); the daemon does not check one yet either. The socket is user-only.

#[cfg_attr(not(unix), allow(dead_code))]
mod wire;

#[cfg(unix)]
mod relay;

#[cfg(unix)]
fn main() -> std::process::ExitCode {
    // The browser passes the caller's identity as arguments (the extension origin, or the
    // manifest path and extension id). Which extensions may start this program is decided by
    // the browser from the manifest's allow list, so the arguments are not needed here.
    relay::run(std::io::stdin(), std::io::stdout(), relay::default_socket());
    std::process::ExitCode::SUCCESS
}

#[cfg(not(unix))]
fn main() -> std::process::ExitCode {
    eprintln!("sense-nmh: this slice only supports Unix sockets; the named-pipe transport is not written yet");
    std::process::ExitCode::FAILURE
}
