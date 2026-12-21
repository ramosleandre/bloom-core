//! The browser extension (`ext.browser`) against the engine: how its tab is attached to the
//! focused window, and how the opt-outs it reports are applied again in the core.
//! Scenarios of `sense/spec/05-testing.md` that need no desktop.

use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

use sense_core::engine::unknown_session;
use sense_core::{card, CaptureRequest, Config, Engine, Source};
use sense_schema::browser::{BrowserTab, ContextHint};
use sense_schema::protocol::{Observation, Patch, SourceHello};
use sense_schema::{Channel, Element, ExcludedBy, Level, Os, Quality, Reason, Role, Snapshot};

const PAGE: &str = "Release notes";
const URL: &str = "https://example.org/notes";
const PICKED: &str = "the exact words the user picked";

struct Fake {
    id: &'static str,
    channel: Channel,
    provides: &'static [&'static str],
    answers: Vec<Patch>,
    /// The signals each read asked for.
    asked: Mutex<Vec<Vec<String>>>,
}

impl Source for Fake {
    fn hello(&self) -> SourceHello {
        SourceHello {
            id: self.id.into(),
            version: "test".into(),
            channel: self.channel,
            provides: self.provides.iter().map(|s| s.to_string()).collect(),
        }
    }
    fn read_current(&self, signals: &[String], _deadline: Duration) -> Vec<Patch> {
        self.asked.lock().unwrap().push(signals.to_vec());
        self.answers.clone()
    }
}

fn compositor(raw_id: &str, title: &str) -> Fake {
    Fake {
        id: "fake.compositor",
        channel: Channel::Compositor,
        provides: &["focus", "windows"],
        answers: vec![
            Patch::AppSeen {
                pid: 10,
                raw_id: raw_id.into(),
                name: raw_id.into(),
            },
            Patch::WindowSeen {
                key: "w1".into(),
                pid: 10,
                title: Some(title.into()),
                fullscreen: false,
                private: false,
                capture_protected: false,
            },
        ],
        asked: Mutex::default(),
    }
}

fn accessibility(selection: &str) -> Fake {
    Fake {
        id: "fake.a11y",
        channel: Channel::Accessibility,
        provides: &["focus.element", "selection", "document"],
        answers: vec![Patch::Selection {
            text: Some(selection.into()),
            len: None,
            quality: Quality::Exact,
        }],
        asked: Mutex::default(),
    }
}

fn tab() -> BrowserTab {
    BrowserTab {
        window: "3".into(),
        tab: "41".into(),
        focused: true,
        private: false,
        context: None,
        url: Some(URL.into()),
        title: Some(PAGE.into()),
        audible: false,
        selection: Some(PICKED.into()),
        text: None,
        element: Some(element(Role::WebArea, false)),
    }
}

fn element(role: Role, secure: bool) -> Element {
    Element {
        role,
        raw_role: if secure {
            "input type=password".into()
        } else {
            "body".into()
        },
        label: None,
        editable: secure,
        multiline: false,
        secure,
        value_len: None,
        caret: None,
    }
}

fn browser(t: BrowserTab) -> Fake {
    Fake {
        id: "ext.browser",
        channel: Channel::AppExtension,
        provides: &["browser", "document", "document.text", "selection", "focus.element"],
        answers: vec![Patch::BrowserTab(t)],
        asked: Mutex::default(),
    }
}

fn engine(level: Level) -> Engine {
    let clock = Arc::new(AtomicU64::new(1_794_823_923_412));
    Engine::with_clock(
        Config {
            level,
            ..Config::default()
        },
        unknown_session(Os::Linux),
        Arc::new(move || clock.load(Ordering::SeqCst)),
    )
}

/// The compositor reports `raw_id` in front, with one focused window titled `title`; then a
/// capture asks every source.
fn capture_with(raw_id: &str, title: &str, others: &[&dyn Source]) -> Snapshot {
    capture_content(raw_id, title, others, &[])
}

/// The same, with deep reads (`content`) in the request.
fn capture_content(raw_id: &str, title: &str, others: &[&dyn Source], content: &[&str]) -> Snapshot {
    let mut e = engine(Level::OnRequest);
    let comp = compositor(raw_id, title);
    let mut sources: Vec<&dyn Source> = vec![&comp];
    sources.extend_from_slice(others);
    for s in &sources {
        e.register_source(s.hello());
    }
    for p in comp.answers.clone() {
        e.apply(Observation {
            via: "fake.compositor".into(),
            channel: Channel::Compositor,
            at: "t".into(),
            patch: p,
            on_request: false,
        });
    }
    e.apply(Observation {
        via: "fake.compositor".into(),
        channel: Channel::Compositor,
        at: "t".into(),
        patch: Patch::FocusChanged { key: Some("w1".into()) },
        on_request: false,
    });
    let req = CaptureRequest {
        client: "test-client".into(),
        want: ["focus", "selection", "document", "browser"].map(String::from).to_vec(),
        content: content.iter().map(|k| k.to_string()).collect(),
        ..CaptureRequest::default()
    };
    // The browser answers first, as it does in the daemon: attaching happens at the end.
    sources.reverse();
    e.capture(&req, &sources)
}

#[test]
fn the_browser_selection_and_url_are_served_for_the_focused_browser_window() {
    let ext = browser(tab());
    let a11y = accessibility("what accessibility saw");
    let snap = capture_with("org.mozilla.firefox", "Release notes — Mozilla Firefox", &[&ext, &a11y]);

    // An exact extension selection beats accessibility.
    let sel = snap.selection.as_ref().unwrap();
    let t = sel.text.known().unwrap();
    assert_eq!((t.value.as_str(), t.via.as_str()), (PICKED, "ext.browser"));
    assert_eq!(sel.len.value().copied(), Some(PICKED.chars().count() as u32));
    let doc = snap.document.as_ref().unwrap();
    assert_eq!(doc.url.value().map(String::as_str), Some(URL));
    assert_eq!(doc.title.value().map(String::as_str), Some(PAGE));
    let el = snap.focus.as_ref().unwrap().element.known().unwrap();
    assert_eq!((el.value.role, el.via.as_str()), (Role::WebArea, "ext.browser"));

    let b = snap.browser.as_ref().unwrap();
    assert_eq!(b.active_tab.as_deref(), Some("41"));
    let os_window = snap.focus.as_ref().unwrap().window.as_ref().map(|w| w.id.clone());
    assert_eq!(b.windows[0].os_window, os_window);
    assert_eq!(b.windows[0].tabs[0].url.value().map(String::as_str), Some(URL));

    let text = card::render(&snap);
    assert!(text.contains(&format!("document: {URL}\n")), "{text}");
    assert!(text.contains("<selection source=\"ext.browser\""), "{text}");
    assert!(text.contains(PICKED), "{text}");
}

#[test]
fn a_tab_is_not_attached_to_another_application_or_another_window() {
    // The user is in a terminal: the browser's last answer must not leak into its context.
    let ext = browser(tab());
    let snap = capture_with("org.gnome.Ptyxis", "~/src", &[&ext]);
    assert!(!serde_json::to_string(&snap).unwrap().contains(PICKED));
    assert!(snap.browser.unwrap().windows.is_empty());

    // A browser is in front, but its window shows another page (another browser, or another
    // profile of the same one): the titles disagree, so nothing is attached.
    let ext = browser(tab());
    let snap = capture_with("google-chrome", "Inbox - Google Chrome", &[&ext]);
    let json = serde_json::to_string(&snap).unwrap();
    assert!(!json.contains(PICKED) && !json.contains(URL), "{json}");
}

#[test]
fn a_private_window_reports_the_fact_and_no_content() {
    // Even if the extension misbehaves and sends content, the core drops it.
    let ext = browser(BrowserTab { private: true, ..tab() });
    let snap = capture_with("org.mozilla.firefox", "Mozilla Firefox Private Browsing", &[&ext]);
    let json = serde_json::to_string(&snap).unwrap();
    assert!(
        !json.contains(PICKED) && !json.contains(URL) && !json.contains(PAGE),
        "{json}"
    );
    let f = snap.focus.as_ref().unwrap();
    assert_eq!(f.window.as_ref().unwrap().excluded, Some(ExcludedBy::PrivateWindow));
    assert_eq!(snap.selection.unwrap().text.reason(), Some(Reason::Excluded));
    assert_eq!(snap.document.unwrap().excluded, Some(ExcludedBy::PrivateWindow));
    let b = snap.browser.unwrap();
    assert!(b.windows[0].private);
    assert_eq!(b.windows[0].tabs[0].url.reason(), Some(Reason::Excluded));
}

#[test]
fn the_provider_hint_is_obeyed_again_in_the_core() {
    // `none`: no URL, no title, no content, from any channel.
    let ext = browser(BrowserTab {
        context: Some(ContextHint::NoContext),
        ..tab()
    });
    let a11y = accessibility("seen through accessibility");
    let snap = capture_with("org.mozilla.firefox", "Release notes — Mozilla Firefox", &[&ext, &a11y]);
    let json = serde_json::to_string(&snap).unwrap();
    assert!(
        !json.contains(PICKED) && !json.contains(URL) && !json.contains("seen through"),
        "{json}"
    );
    assert_eq!(snap.focus.as_ref().unwrap().element.reason(), Some(Reason::Excluded));
    let doc = snap.document.unwrap();
    assert_eq!(doc.excluded, Some(ExcludedBy::ProviderHint));
    assert_eq!(doc.url.reason(), Some(Reason::Excluded));

    // `metadata`: URL and title, but no selection, from any channel.
    let ext = browser(BrowserTab {
        context: Some(ContextHint::MetadataOnly),
        ..tab()
    });
    let a11y = accessibility("seen through accessibility");
    let snap = capture_with("org.mozilla.firefox", "Release notes — Mozilla Firefox", &[&ext, &a11y]);
    let json = serde_json::to_string(&snap).unwrap();
    assert!(!json.contains(PICKED) && !json.contains("seen through"), "{json}");
    assert_eq!(snap.document.unwrap().url.value().map(String::as_str), Some(URL));
    assert_eq!(snap.focus.unwrap().element.reason(), Some(Reason::Excluded));
    assert_eq!(snap.selection.unwrap().text.reason(), Some(Reason::Excluded));
}

#[test]
fn nothing_is_served_from_a_secure_field_in_a_page() {
    let ext = browser(BrowserTab {
        element: Some(element(Role::SecureTextField, true)),
        selection: Some("correct horse battery staple".into()),
        ..tab()
    });
    let a11y = accessibility("correct horse battery staple");
    let snap = capture_with("org.mozilla.firefox", "Release notes — Mozilla Firefox", &[&ext, &a11y]);
    assert!(!serde_json::to_string(&snap).unwrap().contains("horse"));
    let el = snap.focus.unwrap().element;
    assert!(el.value().unwrap().secure);
    assert_eq!(snap.selection.unwrap().text.reason(), Some(Reason::Excluded));
}

#[test]
fn a_browser_that_does_not_have_the_focus_says_nothing() {
    let ext = browser(BrowserTab {
        focused: false,
        ..tab()
    });
    let a11y = accessibility("what accessibility saw");
    let snap = capture_with("org.mozilla.firefox", "Release notes — Mozilla Firefox", &[&ext, &a11y]);
    let t = snap.selection.unwrap().text;
    assert_eq!(t.value().map(String::as_str), Some("what accessibility saw"));
}

#[test]
fn ambient_browser_reports_are_dropped_at_the_on_request_level() {
    let mut e = engine(Level::OnRequest);
    let ext = browser(tab());
    e.register_source(ext.hello());
    e.apply(Observation {
        via: "ext.browser".into(),
        channel: Channel::AppExtension,
        at: "t".into(),
        patch: Patch::BrowserTab(tab()),
        on_request: false,
    });
    // A capture whose browser answers nothing finds nothing: the ambient report was not kept.
    let silent = Fake {
        answers: vec![],
        ..browser(tab())
    };
    let snap = e.capture(&CaptureRequest::default(), &[&silent]);
    assert!(!serde_json::to_string(&snap).unwrap().contains(PICKED));
}

#[test]
fn outside_the_on_request_level_a_browser_that_lost_the_focus_leaves_no_stale_tab() {
    let req = CaptureRequest {
        want: ["document", "browser"].map(String::from).to_vec(),
        ..CaptureRequest::default()
    };
    let url_of = |snap: &Snapshot| snap.document.as_ref().unwrap().url.value().cloned();

    // A capture finds the tab; the next one, after the user left the browser, gets no answer.
    let mut e = engine(Level::SessionAwareness);
    let ext = browser(tab());
    e.register_source(ext.hello());
    assert_eq!(url_of(&e.capture(&req, &[&ext])).as_deref(), Some(URL));
    let silent = Fake {
        answers: vec![],
        ..browser(tab())
    };
    let snap = e.capture(&req, &[&silent]);
    assert_eq!(url_of(&snap), None);
    assert!(snap.browser.unwrap().windows.is_empty());

    // The browser itself reports, ambiently, that its window lost the focus.
    let mut e = engine(Level::SessionAwareness);
    e.register_source(ext.hello());
    assert_eq!(url_of(&e.capture(&req, &[&ext])).as_deref(), Some(URL));
    e.apply(Observation {
        via: "ext.browser".into(),
        channel: Channel::AppExtension,
        at: "t".into(),
        patch: Patch::BrowserTab(BrowserTab {
            focused: false,
            ..tab()
        }),
        on_request: false,
    });
    let snap = e.capture(&req, &[]);
    assert_eq!(url_of(&snap), None);
    assert!(snap.browser.unwrap().windows.is_empty());
}

const BODY: &str = "Hi Sam,\nThe invoice is attached. Card: 4111 1111 1111 1111.\nBest, Alex";
const FIREFOX_TITLE: &str = "Release notes — Mozilla Firefox";

fn with_body(t: BrowserTab) -> Fake {
    browser(BrowserTab {
        text: Some(BODY.into()),
        selection: Some(String::new()),
        ..t
    })
}

#[test]
fn the_page_text_is_read_only_when_the_client_asks_for_it() {
    // Not asked: the browser is not asked for it either, and the field says why it is missing.
    let ext = with_body(tab());
    let snap = capture_with("org.mozilla.firefox", FIREFOX_TITLE, &[&ext]);
    assert!(ext
        .asked
        .lock()
        .unwrap()
        .iter()
        .all(|s| !s.contains(&"document.text".to_string())));
    let doc = snap.document.as_ref().unwrap();
    assert_eq!(doc.text.reason(), Some(Reason::NotRequested));
    assert!(!serde_json::to_string(&snap).unwrap().contains("invoice"));
    assert!(card::render(&snap).contains("document text (not requested)"));

    // Asked: served as content, sanitized and redacted by the core, fenced in the card.
    let ext = with_body(tab());
    let snap = capture_content("org.mozilla.firefox", FIREFOX_TITLE, &[&ext], &["document"]);
    assert!(ext.asked.lock().unwrap()[0].contains(&"document.text".to_string()));
    let text = snap.document.as_ref().unwrap().text.known().unwrap();
    assert!(
        text.value.starts_with("Hi Sam,\nThe invoice is attached."),
        "{}",
        text.value
    );
    assert!(!text.value.contains("4111") && text.redacted);
    assert_eq!(text.via, "ext.browser");
    assert_eq!(text.sensitivity, sense_schema::Sensitivity::Content);
    let rendered = card::render(&snap);
    assert!(rendered.contains("document text (exact, "), "{rendered}");
    assert!(
        rendered.contains("<document source=\"ext.browser\" trust=\"third-party\">\nHi Sam,"),
        "{rendered}"
    );
    assert!(rendered.contains("selection: nothing selected"), "{rendered}");
}

#[test]
fn the_page_text_follows_the_opt_outs() {
    for (t, what) in [
        (BrowserTab { private: true, ..tab() }, "private window"),
        (
            BrowserTab {
                context: Some(ContextHint::NoContext),
                ..tab()
            },
            "none hint",
        ),
        (
            BrowserTab {
                context: Some(ContextHint::MetadataOnly),
                ..tab()
            },
            "metadata hint",
        ),
        (
            BrowserTab {
                element: Some(element(Role::SecureTextField, true)),
                ..tab()
            },
            "secure field",
        ),
    ] {
        let ext = with_body(t);
        let snap = capture_content("org.mozilla.firefox", FIREFOX_TITLE, &[&ext], &["document"]);
        assert!(!serde_json::to_string(&snap).unwrap().contains("invoice"), "{what}");
        assert_eq!(snap.document.unwrap().text.reason(), Some(Reason::Excluded), "{what}");
    }
    // Another application in front: the page text is not attached to it.
    let ext = with_body(tab());
    let snap = capture_content("org.gnome.Ptyxis", "~/src", &[&ext], &["document"]);
    assert!(!serde_json::to_string(&snap).unwrap().contains("invoice"));
}

#[test]
fn the_page_text_is_never_kept_past_its_capture() {
    let mut e = engine(Level::SessionAwareness);
    let ext = with_body(tab());
    e.register_source(ext.hello());
    let asked = CaptureRequest {
        content: vec!["document".into()],
        ..CaptureRequest::default()
    };
    assert!(e.capture(&asked, &[&ext]).document.unwrap().text.value().is_some());
    // The next capture asks for the text again, from a browser that does not answer.
    let silent = Fake {
        answers: vec![],
        ..browser(tab())
    };
    assert!(e.capture(&asked, &[&silent]).document.unwrap().text.value().is_none());
    // An ambient report carrying text: the text is dropped at the gate.
    e.apply(Observation {
        via: "ext.browser".into(),
        channel: Channel::AppExtension,
        at: "t".into(),
        patch: Patch::BrowserTab(BrowserTab {
            text: Some(BODY.into()),
            ..tab()
        }),
        on_request: false,
    });
    let snap = e.capture(&asked, &[]);
    assert!(!serde_json::to_string(&snap).unwrap().contains("invoice"));
}

#[test]
fn the_browser_tab_patch_has_a_stable_wire_shape() {
    let json = serde_json::to_value(Patch::BrowserTab(BrowserTab {
        context: Some(ContextHint::MetadataOnly),
        selection: None,
        element: None,
        ..tab()
    }))
    .unwrap();
    assert_eq!(
        json,
        serde_json::json!({ "type": "browser_tab", "window": "3", "tab": "41", "focused": true,
            "private": false, "context": "metadata", "url": URL, "title": PAGE, "audible": false })
    );
    let back: Patch = serde_json::from_value(json).unwrap();
    assert!(matches!(back, Patch::BrowserTab(t) if t.context == Some(ContextHint::MetadataOnly)));
}
