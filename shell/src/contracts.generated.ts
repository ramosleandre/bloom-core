/* Generated from Python/Pydantic. Run npm run contracts; do not edit. */

export type BloomMessage =
  | StateEvent
  | ErrorEvent
  | Authenticate
  | StartCommand
  | ChoiceCommand
  | ApprovalCommand
  | AnswerCommand
  | CancelCommand
  | MemoryCommand;
export type Type = 'state';
export type Phase = 'idle' | 'starting' | 'choice' | 'approval' | 'question' | 'preparing';
export type Mode = 'demo' | 'live';
export type ExecutionId = string | null;
export type ActionId = string | null;
export type ExecutionId1 = string;
export type RunId = string | null;
export type ActionId1 = string | null;
export type TriggerId = string;
export type AppBundleId = string;
export type WindowTitle = string | null;
export type SelectedText = string | null;
export type Url = string | null;
export type CapturedAt = string;
export type ContextSource = string | null;
export type ContextWarning = string | null;
export type Error = string | null;
export type Type1 = 'start';
export type Text = string | null;
export type FilePath = string | null;
export type ActionId2 = string | null;
export type Executions = ExecutionRecord[];
export type ContextSource1 = string | null;
export type ContextWarning1 = string | null;
export type RequestId = string;
export type Prompt = string;
export type Options = string[];
export type RequestId1 = string;
export type ActionId3 = string;
export type Label = string;
export type Prob = number;
export type Candidates = Candidate[];
export type DecidedBy = string;
export type LatencyMs = number;
export type RunId1 = string;
export type ActionId4 = string;
/**
 * Ordered by "damage if we get it wrong". The floor is declared by the action;
 * a model can raise it, never lower it (policy.effective_criticality).
 */
export type Criticality = 0 | 1 | 2 | 3;
export type Preview = string;
export type Reasons = string[];
export type ExpiresAt = string;
export type RunId2 = string;
export type Id = string;
export type Kind = 'hotkey';
export type At = string;
export type RunStatus =
  'observing' | 'awaiting_choice' | 'awaiting_approval' | 'executing' | 'done' | 'cancelled' | 'failed';
export type ActionId5 = string;
export type Preview1 = string;
export type GeneratedBy = string | null;
export type GateReasons = string[];
export type RunId3 = string;
export type Verdict = 'approve' | 'reject' | 'edit';
export type EditedArgs = {
  [k: string]: unknown;
} | null;
export type Ok = boolean;
export type Detail = string;
export type UndoToken = string | null;
export type Error1 = string | null;
export type History = RunState[];
export type HistoryWarning = string | null;
export type Enabled = boolean;
export type Preferences = string;
export type Excluded = string[];
export type Id1 = number;
export type At1 = string;
export type App = string;
export type Site = string;
export type Title = string;
export type Kind1 = string;
export type ActionId6 = string;
export type Excerpt = string;
export type Entries = MemoryEntry[];
export type Warning = string | null;
export type Type2 = 'error';
export type Message = string;
export type Type3 = 'authenticate';
export type Token = string;
export type Type4 = 'choice';
export type RequestId2 = string;
export type ActionId7 = string | null;
export type ShownAt = string;
export type Type5 = 'approval';
export type Type6 = 'answer';
export type RequestId3 = string;
export type Answer = string;
export type Type7 = 'cancel';
export type ExecutionId2 = string | null;
export type Type8 = 'memory';
export type Enabled1 = boolean | null;
export type Preferences1 = string | null;
export type Excluded1 = string[] | null;
export type Forget = number | 'all' | null;

export interface StateEvent {
  type: Type;
  state: BridgeState;
}
export interface BridgeState {
  phase: Phase;
  mode: Mode;
  execution_id: ExecutionId;
  action_id: ActionId;
  executions: Executions;
  observation: Observation | null;
  context_source: ContextSource1;
  context_warning: ContextWarning1;
  question: QuestionRequest | null;
  plan: ActionPlan | null;
  approval: ApprovalRequest | null;
  history: History;
  history_warning: HistoryWarning;
  memory: MemoryView | null;
}
export interface ExecutionRecord {
  execution_id: ExecutionId1;
  run_id: RunId;
  action_id: ActionId1;
  observation: Observation | null;
  context_source: ContextSource;
  context_warning: ContextWarning;
  error: Error;
  request: StartCommand | null;
}
/**
 * What the device perceives when the hotkey is pressed. Raw, not filtered yet.
 */
export interface Observation {
  trigger_id: TriggerId;
  app_bundle_id: AppBundleId;
  window_title: WindowTitle;
  selected_text: SelectedText;
  url: Url;
  captured_at: CapturedAt;
}
export interface StartCommand {
  type: Type1;
  text: Text;
  file_path: FilePath;
  action_id: ActionId2;
}
export interface QuestionRequest {
  request_id: RequestId;
  prompt: Prompt;
  options: Options;
}
/**
 * What comes out of ranking and goes to the pie menu.
 */
export interface ActionPlan {
  request_id: RequestId1;
  candidates: Candidates;
  decided_by: DecidedBy;
  latency_ms: LatencyMs;
}
export interface Candidate {
  action_id: ActionId3;
  label: Label;
  prob: Prob;
}
export interface ApprovalRequest {
  run_id: RunId1;
  action_id: ActionId4;
  effective: Criticality;
  preview: Preview;
  reasons: Reasons;
  expires_at: ExpiresAt;
}
/**
 * Serializable from day one: this is what will let a run be suspended and resumed.
 */
export interface RunState {
  run_id: RunId2;
  trigger: Trigger;
  status: RunStatus;
  plan: ActionPlan | null;
  chosen: ResolvedAction | null;
  effective: Criticality | null;
  gate_reasons: GateReasons;
  approval: ApprovalResponse | null;
  result: ActionResult | null;
  error: Error1;
  timings_ms: TimingsMs;
}
export interface Trigger {
  id: Id;
  kind: Kind;
  at: At;
}
export interface ResolvedAction {
  action_id: ActionId5;
  args: Args;
  preview: Preview1;
  generated_by: GeneratedBy;
}
export interface Args {
  [k: string]: unknown;
}
export interface ApprovalResponse {
  run_id: RunId3;
  verdict: Verdict;
  edited_args: EditedArgs;
}
export interface ActionResult {
  ok: Ok;
  detail: Detail;
  undo_token: UndoToken;
}
export interface TimingsMs {
  [k: string]: number;
}
export interface MemoryView {
  enabled: Enabled;
  preferences: Preferences;
  excluded: Excluded;
  entries: Entries;
  warning: Warning;
}
export interface MemoryEntry {
  id: Id1;
  at: At1;
  app: App;
  site: Site;
  title: Title;
  kind: Kind1;
  action_id: ActionId6;
  excerpt: Excerpt;
}
export interface ErrorEvent {
  type: Type2;
  message: Message;
}
export interface Authenticate {
  type: Type3;
  token: Token;
}
export interface ChoiceCommand {
  type: Type4;
  request_id: RequestId2;
  choice: MenuChoice;
}
export interface MenuChoice {
  action_id: ActionId7;
  shown_at: ShownAt;
}
export interface ApprovalCommand {
  type: Type5;
  response: ApprovalResponse;
}
export interface AnswerCommand {
  type: Type6;
  request_id: RequestId3;
  answer: Answer;
}
export interface CancelCommand {
  type: Type7;
  execution_id: ExecutionId2;
}
/**
 * The user changes or erases what Bloom remembers. Absent fields stay as they are.
 */
export interface MemoryCommand {
  type: Type8;
  enabled: Enabled1;
  preferences: Preferences1;
  excluded: Excluded1;
  forget: Forget;
}
