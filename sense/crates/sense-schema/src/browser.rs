//! The browser subtree, and what the browser extension (`ext.browser`) reports.
//! Normative description: `sense/spec/10-schema-reference.md` ("Optional subtrees") and
//! `sense/spec/extensions.md` (`ext.browser`).

use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

use crate::{Element, ExcludedBy, Field, WindowId};

pub type TabId = String;

/// The `desktop-context` provider hint a page carries
/// (`<meta name="desktop-context" content="none|metadata">`, `08-open-protocol.md`).
#[derive(Serialize, Deserialize, JsonSchema, Clone, Copy, Debug, PartialEq, Eq)]
pub enum ContextHint {
    /// `none`: the page asks not to be read at all: no URL, no title, no content.
    #[serde(rename = "none")]
    NoContext,
    /// `metadata`: URL and title only, no content.
    #[serde(rename = "metadata")]
    MetadataOnly,
}

/// What the browser extension reports about the active tab of the browser window that has the
/// input focus. One patch carries every fact about the tab, so the engine can attach them, or
/// none of them, to the focused OS window.
///
/// The extension applies the opt-outs itself (private window, provider hint, secure field) and
/// the engine applies them again: a misbehaving extension cannot route around them.
#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug, PartialEq)]
pub struct BrowserTab {
    /// The browser's own window id, as a string. Unrelated to OS window ids.
    pub window: String,
    pub tab: TabId,
    /// The browser says this window has the input focus.
    pub focused: bool,
    /// Private-browsing (incognito) window.
    #[serde(default)]
    pub private: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub context: Option<ContextHint>,
    /// Absent for private windows, pages with the `none` hint, and pages that are not
    /// `http`, `https` or `file`.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub url: Option<String>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub title: Option<String>,
    #[serde(default)]
    pub audible: bool,
    /// The exact selection in the page. `Some("")` means "nothing selected"; absent means not read.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub selection: Option<String>,
    /// The page's main text: a visible mail body, else the article or main region, else the
    /// visible paragraphs, headings, list items and code blocks outside navigation. Read only
    /// when the read asks for `document.text`; absent otherwise.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub text: Option<String>,
    /// The focused element in the page. Secure fields are described, never read.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub element: Option<Element>,
}

/// `state.browser`: present when a browser source is connected and the caller asked for it.
/// In this slice it holds at most the focused window and its active tab.
#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug, PartialEq)]
pub struct Browser {
    pub windows: Vec<BrowserWindow>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub active_tab: Option<TabId>,
}

#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug, PartialEq)]
pub struct BrowserWindow {
    pub id: String,
    /// The OS window the engine attached this browser window to, when it could.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub os_window: Option<WindowId>,
    pub focused: bool,
    pub private: bool,
    pub tabs: Vec<Tab>,
}

#[derive(Serialize, Deserialize, JsonSchema, Clone, Debug, PartialEq)]
pub struct Tab {
    pub id: TabId,
    pub url: Field<String>,
    pub title: Field<String>,
    pub active: bool,
    pub audible: bool,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub excluded: Option<ExcludedBy>,
}
