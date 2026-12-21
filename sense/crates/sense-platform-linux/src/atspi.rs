//! `linux.atspi`: the focused element and its selection, through AT-SPI2 over D-Bus.
//!
//! It keeps one thing between reads: a reference to the accessible that last received focus,
//! learned from the bus's focus events. A reference is an address, not content. Reads, which the
//! engine makes for a capture the user started, ask that one element for its role, state and
//! selected text. Walking an application's tree to find the focus costs about a millisecond per
//! node, so the walk is only a bounded fallback for the time before the first focus event.
//!
//! Rules kept here (`sense/spec/04-privacy-security.md`):
//! - a password field is reported as `secure` and its text is never requested;
//! - every D-Bus call has a short timeout, so a hung application cannot stall a capture;
//! - the only subscription is to focus changes; the desktop-wide accessibility switch is never touched,
//!   so applications that build their tree only for assistive tools are simply not seen.

use std::collections::HashMap;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use sense_core::Source;
use sense_schema::protocol::{Patch, SourceHello};
use sense_schema::{Channel, Quality, Role};
use zbus::blocking::connection::Builder;
use zbus::blocking::Connection;
use zbus::zvariant::{OwnedObjectPath, OwnedValue, Structure, Value};

const REGISTRY: &str = "org.a11y.atspi.Registry";
const ROOT: &str = "/org/a11y/atspi/accessible/root";
const ACCESSIBLE: &str = "org.a11y.atspi.Accessible";
const TEXT: &str = "org.a11y.atspi.Text";
const PROPERTIES: &str = "org.freedesktop.DBus.Properties";
const HYPERTEXT: &str = "org.a11y.atspi.Hypertext";
const HYPERLINK: &str = "org.a11y.atspi.Hyperlink";
/// The character a hypertext element puts where a child element sits (Firefox, WebKit).
const EMBEDDED_OBJECT: char = '\u{FFFC}';
/// How many levels of embedded children a selection is followed into.
const EMBED_DEPTH: u32 = 8;
/// Characters read from an editable field to tell whether its text is masked.
const MASK_PROBE_CHARS: i32 = 64;
const CALL_TIMEOUT: Duration = Duration::from_millis(100);
/// Upper bound on accessibles visited to find the focused one.
const NODE_BUDGET: usize = 600;

// Bit positions in the AT-SPI state set.
const STATE_ACTIVE: u32 = 1;
const STATE_EDITABLE: u32 = 7;
const STATE_FOCUSED: u32 = 12;
const STATE_MULTI_LINE: u32 = 17;

type Ref = (String, OwnedObjectPath);

pub struct Atspi {
    bus: Connection,
    /// Where focus is, learned from focus and window-activation events.
    focus: Arc<Mutex<FocusMemory>>,
}

/// References only, never content: the last element of each application that gained focus, and
/// the one that is the best guess now.
#[derive(Default)]
struct FocusMemory {
    current: Option<Ref>,
    by_app: HashMap<String, Ref>,
}

impl FocusMemory {
    /// An element (not a window, frame or application) gained focus.
    fn focused(&mut self, el: Ref) {
        self.by_app.insert(el.0.clone(), el.clone());
        self.current = Some(el);
    }

    /// A window of `app` became active. Returning to a window sends no new focus event, so that
    /// application's last focused element becomes the guess again; with none, there is no guess.
    /// Returns whether an element was restored.
    fn activated(&mut self, app: &str) -> bool {
        self.current = self.by_app.get(app).cloned();
        self.current.is_some()
    }
}

impl Atspi {
    /// Connect to the accessibility bus. `None` when the session has none: the source is then
    /// simply not available, which the capabilities report.
    pub fn connect() -> Option<Self> {
        let session = Connection::session().ok()?;
        let reply = session
            .call_method(
                Some("org.a11y.Bus"),
                "/org/a11y/bus",
                Some("org.a11y.Bus"),
                "GetAddress",
                &(),
            )
            .ok()?;
        let address: String = reply.body().deserialize().ok()?;
        let bus = Builder::address(address.as_str())
            .ok()?
            .method_timeout(CALL_TIMEOUT)
            .build()
            .ok()?;
        let focus = Arc::new(Mutex::new(FocusMemory::default()));
        watch_focus(bus.clone(), focus.clone());
        Some(Atspi { bus, focus })
    }

    fn call<B, R>(&self, target: &Ref, interface: &str, method: &str, body: &B) -> Option<R>
    where
        B: serde::Serialize + zbus::zvariant::DynamicType,
        R: for<'d> zbus::zvariant::DynamicDeserialize<'d>,
    {
        let reply = self
            .bus
            .call_method(
                Some(target.0.as_str()),
                target.1.as_str(),
                Some(interface),
                method,
                body,
            )
            .ok()?;
        reply.body().deserialize::<R>().ok()
    }

    fn children(&self, of: &Ref) -> Vec<Ref> {
        self.call::<_, Vec<Ref>>(of, ACCESSIBLE, "GetChildren", &())
            .unwrap_or_default()
    }

    fn has_state(&self, of: &Ref, bit: u32) -> bool {
        let set: Vec<u32> = self.call(of, ACCESSIBLE, "GetState", &()).unwrap_or_default();
        set.get((bit / 32) as usize)
            .is_some_and(|word| word & (1 << (bit % 32)) != 0)
    }

    fn states(&self, of: &Ref) -> Vec<u32> {
        self.call(of, ACCESSIBLE, "GetState", &()).unwrap_or_default()
    }

    fn role_name(&self, of: &Ref) -> String {
        self.call(of, ACCESSIBLE, "GetRoleName", &()).unwrap_or_default()
    }

    fn parent(&self, of: &Ref) -> Option<Ref> {
        let value: OwnedValue = self.call(of, PROPERTIES, "Get", &(ACCESSIBLE, "Parent"))?;
        Ref::try_from(value).ok()
    }

    /// A password field. GTK 4 gives the focused part of one the role "text box" and puts
    /// "password text" on its parent, so both are checked, and an editable field whose text is
    /// all mask characters counts too. The text read for that check never leaves this function.
    fn is_secure(&self, el: &Ref, raw_role: &str, editable: bool) -> bool {
        if raw_role == "password text" {
            return true;
        }
        if self.parent(el).is_some_and(|p| self.role_name(&p) == "password text") {
            return true;
        }
        editable
            && self
                .call::<_, String>(el, TEXT, "GetText", &(0i32, MASK_PROBE_CHARS))
                .is_some_and(|text| is_masked(&text))
    }

    /// The focused accessible: the element named by the last focus event, used as is when it
    /// still has focus. Searching a tree costs about a millisecond per node, so the search is only
    /// the fallback: down to the deepest focused descendant of each window, active windows first.
    /// Breadth-first, bounded.
    fn focused(&self, deadline: Instant) -> Option<Ref> {
        let mut budget = NODE_BUDGET;
        let search = |start: &Ref, budget: &mut usize| {
            let (before, started) = (*budget, Instant::now());
            let found = deepest_focus(
                start,
                |n| self.children(n),
                |n| self.has_state(n, STATE_FOCUSED),
                budget,
                deadline,
            );
            if debug_enabled() {
                eprintln!(
                    "sense atspi: search from {:?} visited {} nodes in {} ms, found {:?}",
                    self.role_name(start),
                    before - *budget,
                    started.elapsed().as_millis(),
                    found.as_ref().map(|f| self.role_name(f)),
                );
            }
            found
        };
        // The usual case: the element named by the last focus event, or restored when its window
        // became active again, if it still has focus.
        let remembered = self.focus.lock().unwrap().current.clone();
        if debug_enabled() {
            match &remembered {
                Some(el) => eprintln!(
                    "sense atspi: last focus event pointed to {:?} (still focused: {})",
                    self.role_name(el),
                    self.has_state(el, STATE_FOCUSED),
                ),
                None => eprintln!("sense atspi: no focus event seen yet"),
            }
        }
        if let Some(el) = remembered {
            if self.has_state(&el, STATE_FOCUSED) {
                return Some(el);
            }
        }
        let root: Ref = (REGISTRY.to_string(), OwnedObjectPath::try_from(ROOT).ok()?);
        let mut windows: Vec<Ref> = Vec::new();
        for app in self.children(&root) {
            if Instant::now() >= deadline {
                return None;
            }
            windows.extend(self.children(&app));
        }
        // Active windows first.
        let (active, rest): (Vec<Ref>, Vec<Ref>) = windows.into_iter().partition(|w| self.has_state(w, STATE_ACTIVE));
        for window in active.into_iter().chain(rest) {
            if budget == 0 || Instant::now() >= deadline {
                return None;
            }
            if let Some(found) = search(&window, &mut budget) {
                return Some(found);
            }
        }
        None
    }

    /// The child element that an embedded-object character at `offset` in `el`'s text stands for.
    fn embedded_at(&self, el: &Ref, offset: i32) -> Option<Ref> {
        let index: i32 = self.call(el, HYPERTEXT, "GetLinkIndex", &(offset,))?;
        if index < 0 {
            return None;
        }
        let link: Ref = self.call(el, HYPERTEXT, "GetLink", &(index,))?;
        self.call(&link, HYPERLINK, "GetObject", &(0i32,))
    }

    /// The selected text of `el`: `Some("")` when nothing is selected, `None` when it cannot be
    /// known. In hypertext (a web page) the selection of a document or paragraph shows each child
    /// element as U+FFFC; each one is replaced by the selected part of that child, its whole text
    /// when the selection covers it. If any child cannot be resolved the answer is `None`, never
    /// U+FFFC.
    fn selection_text(&self, el: &Ref, depth: u32, deadline: Instant) -> Option<String> {
        let n: i32 = self.call(el, TEXT, "GetNSelections", &())?;
        if n <= 0 {
            return Some(String::new());
        }
        let (start, end): (i32, i32) = self.call(el, TEXT, "GetSelection", &(0i32,))?;
        self.text_range(el, start, end, depth, deadline)
    }

    fn text_range(&self, el: &Ref, start: i32, end: i32, depth: u32, deadline: Instant) -> Option<String> {
        let text: String = self.call(el, TEXT, "GetText", &(start, end))?;
        if !text.contains(EMBEDDED_OBJECT) {
            return Some(text);
        }
        if depth == 0 || Instant::now() >= deadline {
            return None;
        }
        let expanded = expand_embedded(&text, start, |offset| {
            let child = self.embedded_at(el, offset)?;
            match self.selection_text(&child, depth - 1, deadline)? {
                part if !part.is_empty() => Some(part),
                _ => self.text_range(&child, 0, -1, depth - 1, deadline),
            }
        })?;
        (!expanded.contains(EMBEDDED_OBJECT)).then_some(expanded)
    }

    fn describe(&self, el: &Ref, want_selection: bool, deadline: Instant) -> Vec<Patch> {
        let raw_role = self.role_name(el);
        let states = self.states(el);
        let bit = |b: u32| states.get((b / 32) as usize).is_some_and(|w| w & (1 << (b % 32)) != 0);
        let editable = bit(STATE_EDITABLE);
        let multiline = bit(STATE_MULTI_LINE);
        let secure = self.is_secure(el, &raw_role, editable);
        let role = map_role(&raw_role, editable, multiline, secure);
        let mut patches = vec![Patch::Element {
            role,
            raw_role,
            label: None,
            editable,
            multiline,
            secure,
            value_len: None,
            caret: None,
        }];
        // A secure field is described, never read. A selection that cannot be resolved is left
        // out, which the engine reports as unavailable.
        if want_selection && !secure {
            match self.selection_text(el, EMBED_DEPTH, deadline) {
                Some(text) => patches.push(Patch::Selection {
                    text: Some(text),
                    len: None,
                    quality: Quality::Exact,
                }),
                None if debug_enabled() => eprintln!("sense atspi: selection not resolved, reported unavailable"),
                None => {}
            }
        }
        patches
    }
}

/// Debug lines on stderr when `SENSE_DEBUG` is set. They name element types and counts, never
/// any text content.
fn debug_enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| std::env::var_os("SENSE_DEBUG").is_some())
}

/// Roles whose focus events say which window is active, not which element has focus.
fn is_container_role(raw_role: &str) -> bool {
    matches!(raw_role, "window" | "frame" | "application")
}

/// The Sense role for an AT-SPI role name. GTK 4 names its text widgets "text box".
fn map_role(raw_role: &str, editable: bool, multiline: bool, secure: bool) -> Role {
    match raw_role {
        _ if secure => Role::SecureTextField,
        "entry" | "text" | "text box" if !multiline => Role::TextField,
        "text" | "text box" | "paragraph" if editable => Role::TextArea,
        "terminal" => Role::Terminal,
        "document web" | "document frame" | "document text" => Role::Document,
        "push button" | "button" => Role::Button,
        "link" => Role::Link,
        "heading" => Role::Heading,
        "paragraph" => Role::Paragraph,
        "list item" => Role::ListItem,
        "table cell" => Role::Cell,
        _ => Role::Unknown,
    }
}

/// Text shown as mask characters only, as a password field displays it.
fn is_masked(text: &str) -> bool {
    !text.is_empty() && text.chars().all(|c| matches!(c, '\u{25CF}' | '\u{2022}'))
}

/// `text`, which starts at character `start` of its element, with each embedded-object character
/// replaced by what `resolve` returns for its offset. `None` if any of them cannot be resolved.
fn expand_embedded(text: &str, start: i32, mut resolve: impl FnMut(i32) -> Option<String>) -> Option<String> {
    let mut out = String::with_capacity(text.len());
    for (i, c) in text.chars().enumerate() {
        if c == EMBEDDED_OBJECT {
            out.push_str(&resolve(start + i32::try_from(i).ok()?)?);
        } else {
            out.push(c);
        }
    }
    Some(out)
}

/// The deepest focused descendant of `start`, breadth-first: each time a focused node is found,
/// the search restarts inside it. `None` when no descendant is focused, or when `budget` (nodes
/// visited, shared between calls) or the deadline runs out first.
fn deepest_focus<N>(
    start: &N,
    mut children: impl FnMut(&N) -> Vec<N>,
    mut focused: impl FnMut(&N) -> bool,
    budget: &mut usize,
    deadline: Instant,
) -> Option<N> {
    let mut found = None;
    let mut queue: std::collections::VecDeque<N> = children(start).into();
    while let Some(node) = queue.pop_front() {
        if *budget == 0 || Instant::now() >= deadline {
            return None;
        }
        *budget -= 1;
        if focused(&node) {
            queue = children(&node).into();
            found = Some(node);
        } else {
            queue.extend(children(&node));
        }
    }
    found
}

/// Listen for focus changes and window activations on the accessibility bus and remember who has
/// focus.
fn watch_focus(bus: Connection, memory: Arc<Mutex<FocusMemory>>) {
    // Tell the registry someone listens, or applications do not emit the event. The argument list
    // grew over AT-SPI versions; try the current form, then the older one. In the current form the
    // last argument names the one application to hear from; empty means every application.
    let registry = "/org/a11y/atspi/registry";
    for event in ["object:state-changed:focused", "object:state-changed:active"] {
        let current = bus.call_method(
            Some(REGISTRY),
            registry,
            Some(REGISTRY),
            "RegisterEvent",
            &(event, Vec::<String>::new(), ""),
        );
        if let Err(e) = current {
            if debug_enabled() {
                eprintln!("sense atspi: RegisterEvent {event} (current form) failed: {e}");
            }
            if let Err(e) = bus.call_method(Some(REGISTRY), registry, Some(REGISTRY), "RegisterEvent", &(event,)) {
                if debug_enabled() {
                    eprintln!("sense atspi: RegisterEvent {event} (older form) failed: {e}");
                }
            }
        }
    }
    let Ok(rule) = zbus::MatchRule::builder()
        .msg_type(zbus::message::Type::Signal)
        .interface("org.a11y.atspi.Event.Object")
        .and_then(|b| b.member("StateChanged"))
        .map(|b| b.build())
    else {
        return;
    };
    let Ok(events) = zbus::blocking::MessageIterator::for_match_rule(rule, &bus, Some(64)) else {
        return;
    };
    std::thread::spawn(move || {
        for msg in events.flatten() {
            // Body: (detail, detail1, detail2, any, properties). Only the first two matter here,
            // and the tail changed across versions, so read the fields dynamically.
            let body = msg.body();
            let fields = match body.deserialize::<Structure>() {
                Ok(fields) => fields,
                Err(e) => {
                    if debug_enabled() {
                        eprintln!("sense atspi: event body {:?} not decoded: {e}", body.signature());
                    }
                    continue;
                }
            };
            let fields = fields.fields();
            let gained = |state: &str| {
                matches!(
                    (fields.first(), fields.get(1)),
                    (Some(Value::Str(detail)), Some(Value::I32(1))) if detail.as_str() == state
                )
            };
            let header = msg.header();
            if gained("active") {
                if let Some(sender) = header.sender() {
                    let restored = memory.lock().unwrap().activated(sender.as_str());
                    if debug_enabled() {
                        eprintln!("sense atspi: a window became active, remembered element restored: {restored}");
                    }
                }
                continue;
            }
            if !gained("focused") {
                if debug_enabled() {
                    eprintln!(
                        "sense atspi: event dropped, detail {:?}, detail1 {:?}",
                        fields.first(),
                        fields.get(1)
                    );
                }
                continue;
            }
            let (Some(sender), Some(path)) = (header.sender(), header.path()) else {
                continue;
            };
            // Windows, frames and applications also report focus, often after the element
            // inside them. Keep the most recent element that is not one of them.
            let role: String = bus
                .call_method(
                    Some(sender.as_str()),
                    path.as_str(),
                    Some(ACCESSIBLE),
                    "GetRoleName",
                    &(),
                )
                .ok()
                .and_then(|reply| reply.body().deserialize().ok())
                .unwrap_or_default();
            let keep = !is_container_role(&role);
            if debug_enabled() {
                eprintln!(
                    "sense atspi: focus event on {role:?}, {}",
                    if keep { "kept" } else { "ignored" }
                );
            }
            if keep {
                memory
                    .lock()
                    .unwrap()
                    .focused((sender.to_string(), path.to_owned().into()));
            }
        }
    });
}

impl Source for Atspi {
    fn hello(&self) -> SourceHello {
        SourceHello {
            id: "linux.atspi".into(),
            version: env!("CARGO_PKG_VERSION").into(),
            channel: Channel::Accessibility,
            provides: vec!["focus.element".into(), "selection".into()],
        }
    }

    fn read_current(&self, signals: &[String], deadline: Duration) -> Vec<Patch> {
        let until = Instant::now() + deadline;
        match self.focused(until) {
            Some(el) => self.describe(&el, signals.iter().any(|s| s == "selection"), until),
            None => Vec::new(),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A fake tree: node `i` has the children listed at `kids[i]`.
    fn walk(kids: &[&[usize]], focused: &[usize], budget: usize) -> Option<usize> {
        let mut budget = budget;
        let deadline = Instant::now() + Duration::from_secs(5);
        deepest_focus(
            &0,
            |n| kids[*n].to_vec(),
            |n| focused.contains(n),
            &mut budget,
            deadline,
        )
    }

    #[test]
    fn finds_the_focused_child_inside_a_window() {
        // 0 window > 1 header, 2 scrolled > 3 text view (focused)
        let kids: &[&[usize]] = &[&[1, 2], &[], &[3], &[]];
        assert_eq!(walk(kids, &[3], 100), Some(3));
    }

    #[test]
    fn keeps_a_focused_container_without_a_focused_child() {
        // 0 window > 1 document (focused) > 2 paragraph
        let kids: &[&[usize]] = &[&[1], &[2], &[]];
        assert_eq!(walk(kids, &[1], 100), Some(1));
    }

    #[test]
    fn goes_down_to_the_deepest_focused_node() {
        // 0 window > 1 document (focused) > 2 section > 3 entry (focused)
        let kids: &[&[usize]] = &[&[1], &[2], &[3], &[]];
        assert_eq!(walk(kids, &[1, 3], 100), Some(3));
    }

    #[test]
    fn gtk4_text_boxes_are_mapped() {
        assert_eq!(map_role("text box", true, false, false), Role::TextField);
        assert_eq!(map_role("text box", true, true, false), Role::TextArea);
        assert_eq!(map_role("text box", true, false, true), Role::SecureTextField);
        assert_eq!(map_role("filler", false, false, false), Role::Unknown);
    }

    #[test]
    fn windows_frames_and_applications_are_not_focus_targets() {
        for role in ["window", "frame", "application"] {
            assert!(is_container_role(role), "{role}");
        }
        for role in ["text box", "entry", "document web", "terminal", "password text"] {
            assert!(!is_container_role(role), "{role}");
        }
    }

    #[test]
    fn embedded_objects_are_replaced_by_their_text() {
        let text = "a \u{FFFC} b \u{FFFC}";
        let got = expand_embedded(text, 10, |offset| Some(format!("<{offset}>")));
        assert_eq!(got.as_deref(), Some("a <12> b <16>"));
        assert_eq!(expand_embedded("plain", 0, |_| None).as_deref(), Some("plain"));
    }

    #[test]
    fn an_unresolved_embedded_object_makes_the_selection_unknown() {
        assert_eq!(expand_embedded("\u{FFFC}", 0, |_| None), None);
    }

    fn el(app: &str, path: &str) -> Ref {
        (app.to_string(), OwnedObjectPath::try_from(path).unwrap())
    }

    #[test]
    fn returning_to_a_window_restores_its_last_focused_element() {
        let mut memory = FocusMemory::default();
        memory.focused(el(":1.1", "/editor/text"));
        memory.focused(el(":1.2", "/panel/button"));
        assert!(memory.activated(":1.1"));
        assert_eq!(memory.current, Some(el(":1.1", "/editor/text")));
    }

    #[test]
    fn a_window_with_nothing_remembered_clears_the_guess() {
        let mut memory = FocusMemory::default();
        memory.focused(el(":1.1", "/editor/text"));
        assert!(!memory.activated(":1.3"));
        assert_eq!(memory.current, None);
    }

    #[test]
    fn masked_text_is_recognised() {
        assert!(is_masked("\u{25CF}\u{25CF}\u{25CF}"));
        assert!(is_masked("\u{2022}\u{2022}"));
        assert!(!is_masked(""));
        assert!(!is_masked("\u{25CF}\u{25CF}a"));
        assert!(!is_masked("hunter2"));
    }

    #[test]
    fn nothing_focused_or_budget_spent_gives_none() {
        let kids: &[&[usize]] = &[&[1, 2], &[], &[3], &[]];
        assert_eq!(walk(kids, &[], 100), None);
        assert_eq!(walk(kids, &[3], 2), None);
    }
}
