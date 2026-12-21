import { test, expect, type BrowserContext, type Page } from '@playwright/test';
import { preview, type PreviewServer } from 'vite';
import { fileURLToPath } from 'node:url';
import type { BridgeState, RunState } from '../src/contracts.generated';

declare global {
  interface Window {
    designReview: {
      commands: Array<Record<string, unknown>>;
      copied: string[];
      emit: (state: BridgeState) => void;
    };
  }
}
let server: PreviewServer;
let origin: string;
test.beforeAll(async () => {
  server = await preview({
    root: fileURLToPath(new URL('../', import.meta.url)),
    preview: { host: '127.0.0.1', port: 0, strictPort: false },
    logLevel: 'error',
  });
  const address = server.httpServer.address();
  if (!address || typeof address === 'string') throw Error('Missing preview port');
  origin = `http://127.0.0.1:${address.port}`;
});
test.afterAll(async () => {
  await new Promise<void>((resolve, reject) =>
    server.httpServer.close((error) => (error ? reject(error) : resolve())),
  );
});

function state(): BridgeState {
  const now = new Date().toISOString();
  const observation = {
    trigger_id: 'design-trigger',
    app_bundle_id: 'firefox',
    window_title: 'Comprendre la photosynthèse — Mozilla Firefox',
    selected_text:
      'La lumière permet de produire du glucose.\n\nLe texte conserve ses deux paragraphes.',
    url: 'https://example.invalid/course',
    captured_at: now,
  };
  const run: RunState = {
    run_id: 'design-result',
    trigger: { id: 'design-trigger', kind: 'hotkey', at: now },
    status: 'done',
    plan: {
      request_id: 'design-plan',
      candidates: [{ action_id: 'text.summarize', label: 'Summarize', prob: 1 }],
      decided_by: 'context-rules-v1',
      latency_ms: 0,
    },
    chosen: {
      action_id: 'text.summarize',
      args: { text: observation.selected_text },
      preview: observation.selected_text,
      generated_by: 'local-test',
    },
    effective: 0,
    gate_reasons: [],
    approval: null,
    result: {
      ok: true,
      detail: JSON.stringify({
        format: 'bloom-result-v1',
        text: observation.selected_text,
        kind: 'text',
        model: 'local-test',
        grounding: 'source-excerpts',
      }),
      undo_token: null,
    },
    error: null,
    timings_ms: { resolve: 25 },
  };
  return {
    phase: 'idle',
    mode: 'live',
    execution_id: 'design-execution',
    action_id: 'text.summarize',
    executions: [
      {
        execution_id: 'design-execution',
        run_id: run.run_id,
        action_id: 'text.summarize',
        observation,
        context_source: 'Firefox · selected text',
        context_warning: null,
        error: null,
        request: null,
      },
    ],
    observation,
    context_source: 'Firefox · selected text',
    context_warning: null,
    question: null,
    plan: null,
    approval: null,
    history: [run],
    history_warning: null,
    memory: null,
  };
}
async function connect(context: BrowserContext, initial: BridgeState) {
  await context.addInitScript((seed) => {
    const commands: Array<Record<string, unknown>> = [];
    const copied: string[] = [];
    let socket: ReviewSocket;
    class ReviewSocket {
      static OPEN = 1;
      readyState = 1;
      onopen?: () => void;
      onmessage?: (event: { data: string }) => void;
      constructor() {
        socket = this;
        queueMicrotask(() => this.onopen?.());
      }
      send(raw: string) {
        const message = JSON.parse(raw);
        if (message.type === 'authenticate')
          this.onmessage?.({ data: JSON.stringify({ type: 'state', state: seed }) });
        else commands.push(message);
      }
      close() {}
    }
    window.WebSocket = ReviewSocket as unknown as typeof WebSocket;
    window.designReview = {
      commands,
      copied,
      emit: (state) => socket.onmessage?.({ data: JSON.stringify({ type: 'state', state }) }),
    };
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: {
        writeText: async (text: string) => {
          copied.push(text);
        },
      },
    });
    localStorage.setItem('bloom.preferences', JSON.stringify({ reducedMotion: true }));
  }, initial);
}
async function open(page: Page, run = false) {
  await page.goto(
    origin + (run ? '/?view=run&execution=design-execution' : '/') + '#token=synthetic-design-test',
  );
  await expect(page.locator(run ? '.execution-heading h1' : '.workspace-mode')).toContainText(
    run ? /Summarize|Translate|Save a note|Quiz me/ : 'Local assistant',
  );
}
async function noHorizontalOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
}

test('activity is visible immediately and source search, diagnostics and direct reopening work', async ({
  page,
  context,
}) => {
  const initial = state();
  initial.history = Array.from({ length: 100 }, (_, index) => ({
    ...initial.history[0],
    run_id: index === 0 ? initial.history[0].run_id : `older-run-${index}`,
  }));
  await connect(context, initial);
  await page.setViewportSize({ width: 760, height: 620 });
  await open(page);
  const row = page.getByRole('button', { name: /Summarize.*Completed/ }).first();
  await expect(row).toBeVisible();
  const box = await row.boundingBox();
  expect(box!.y + box!.height).toBeLessThan(620);
  const manual = await page
    .getByText('Use specific text or a local document', { exact: true })
    .boundingBox();
  expect(manual!.y + manual!.height).toBeLessThan(620);
  await page.getByLabel('Search activity').fill('photosynthèse');
  await expect(row).toBeVisible();
  await page.getByRole('button', { name: 'Failed', exact: true }).click();
  await expect(page.getByText('No matching activity', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'All', exact: true }).click();
  await page.getByRole('button', { name: 'Execution details: Summarize', exact: true }).click();
  await page.getByText('Technical details', { exact: true }).click();
  await expect(page.locator('.technical-details pre')).toContainText('context-rules-v1');
  const [result] = await Promise.all([page.waitForEvent('popup'), row.click()]);
  await expect(result.locator('.formatted-text')).toContainText('deux paragraphes');
  await result.locator('.context-preview summary').click();
  await expect(result.locator('.context-preview pre')).toHaveText(
    initial.observation!.selected_text!,
  );
  await result.close();
  await page.getByText('Use specific text or a local document', { exact: true }).click();
  await expect(page.locator('[aria-label="Available actions"] button')).toHaveCount(8);
  await page.getByLabel('Context text', { exact: true }).fill('A manual context.');
  await page.getByRole('button', { name: 'Translate', exact: true }).click();
  expect(await page.evaluate(() => window.designReview.commands.at(-1))).toMatchObject({
    type: 'start',
    action_id: 'text.translate',
    text: 'A manual context.',
  });
  await noHorizontalOverflow(page);
});

test('a result remains editable, copyable and saveable at the minimum execution size', async ({
  page,
  context,
}) => {
  await connect(context, state());
  await page.setViewportSize({ width: 400, height: 420 });
  await open(page, true);
  await expect(page.getByRole('heading', { name: 'Your result', exact: true })).toHaveCount(0);
  await page.getByText('Edit result', { exact: true }).click();
  const edited = '## Edited result\n\n- **Useful** text\n- <img src=x onerror=alert(1)>';
  await page.getByLabel('Edit result', { exact: true }).fill(edited);
  await expect(page.locator('.formatted-text strong')).toHaveText('Useful');
  await expect(page.locator('.formatted-text img')).toHaveCount(0);
  await page.getByRole('button', { name: 'Copy result', exact: true }).click();
  await expect(page.getByText('Copied', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => window.designReview.copied)).toEqual([edited]);
  await page.getByRole('button', { name: 'Save result as a note', exact: true }).click();
  expect(await page.evaluate(() => window.designReview.commands.at(-1))).toMatchObject({
    type: 'start',
    action_id: 'notes.save',
    text: edited,
  });
  await noHorizontalOverflow(page);
});

test('short and long clarification answers retain identity and prevent duplicate submission', async ({
  page,
  context,
}) => {
  const initial = {
    ...state(),
    phase: 'question' as const,
    action_id: 'text.translate',
    question: {
      request_id: 'language-question',
      prompt: 'Translate into which language?',
      options: ['French', 'English'],
    },
  };
  await connect(context, initial);
  await open(page, true);
  await expect(page.locator('.context-preview')).toBeVisible();
  await expect(page.locator('input[aria-label="Your answer"]')).toBeVisible();
  await page.getByLabel('Your answer', { exact: true }).fill('German');
  await page.getByLabel('Your answer', { exact: true }).press('Enter');
  await expect(page.getByRole('button', { name: 'Continue', exact: true })).toBeDisabled();
  expect(await page.evaluate(() => window.designReview.commands)).toEqual([
    { type: 'answer', request_id: 'language-question', answer: 'German' },
  ]);
  const next = {
    ...initial,
    question: { request_id: 'context-question', prompt: 'Provide a passage', options: [] },
  };
  await page.evaluate((next) => window.designReview.emit(next), next);
  const input = page.locator('textarea[aria-label="Your answer"]');
  await expect(input).toBeEmpty();
  await input.fill('First paragraph.\n\nSecond paragraph.');
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  expect(await page.evaluate(() => window.designReview.commands.at(-1))).toEqual({
    type: 'answer',
    request_id: 'context-question',
    answer: 'First paragraph.\n\nSecond paragraph.',
  });
});

test('approval uses one editor, preserves edited text and automatically rejects an expired request', async ({
  page,
  context,
}) => {
  const initial = {
    ...state(),
    phase: 'approval' as const,
    action_id: 'notes.save',
    approval: {
      run_id: 'approval-design',
      action_id: 'notes.save',
      effective: 1 as const,
      preview: 'Original note.',
      reasons: ['Untrusted source content.'],
      expires_at: new Date(Date.now() + 60000).toISOString(),
    },
  };
  await connect(context, initial);
  await open(page, true);
  await expect(page.locator('.preview-box pre')).toHaveCount(0);
  await expect(page.getByText('Untrusted source content.', { exact: true })).toBeVisible();
  await page.getByLabel('Edit prepared text').fill('Approved edit.');
  await page.getByRole('button', { name: 'Approve action', exact: true }).click();
  expect(await page.evaluate(() => window.designReview.commands.at(-1))).toMatchObject({
    type: 'approval',
    response: {
      run_id: 'approval-design',
      verdict: 'edit',
      edited_args: { text: 'Approved edit.' },
    },
  });
  const calendar = {
    ...initial,
    approval: {
      ...initial.approval,
      run_id: 'calendar-review',
      action_id: 'calendar.add_event',
      preview: 'BEGIN:VCALENDAR\r\nEND:VCALENDAR',
    },
  };
  await page.evaluate((next) => window.designReview.emit(next), calendar);
  await expect(page.locator('.preview-box pre')).toContainText('BEGIN:VCALENDAR');
  await expect(page.getByLabel('Edit prepared text')).toHaveCount(0);
  await page.getByRole('button', { name: 'Reject action', exact: true }).click();
  expect(await page.evaluate(() => window.designReview.commands.at(-1))).toMatchObject({
    type: 'approval',
    response: { run_id: 'calendar-review', verdict: 'reject', edited_args: null },
  });
  await page.close();
  const expired = await context.newPage();
  await expired.clock.install();
  await open(expired, true);
  await expired.clock.fastForward(65000);
  expect(await expired.evaluate(() => window.designReview.commands)).toEqual([
    {
      type: 'approval',
      response: { run_id: 'approval-design', verdict: 'reject', edited_args: null },
    },
  ]);
});

test('quiz choices retain complete answers, correction and disabled answered state', async ({
  page,
  context,
}) => {
  const initial = state();
  initial.action_id = 'study.quiz';
  initial.executions[0].action_id = 'study.quiz';
  initial.history[0].chosen!.action_id = 'study.quiz';
  initial.history[0].result!.detail = JSON.stringify({
    format: 'bloom-result-v1',
    kind: 'quiz',
    text: JSON.stringify({
      questions: [
        {
          question: 'La plante produit du […] selon le texte.',
          options: ['glucose', 'sel', 'fer', 'sable'],
          answer: 0,
          explanation: 'Le passage donne la réponse.',
          evidence: 'La plante produit du glucose.',
        },
      ],
    }),
  });
  await connect(context, initial);
  await page.setViewportSize({ width: 400, height: 420 });
  await open(page, true);
  await expect(page.getByRole('radio')).toHaveCount(4);
  await page.getByRole('radio').nth(1).check();
  await expect(
    page.getByRole('status').filter({ hasText: 'Correct answer: glucose' }),
  ).toBeVisible();
  await expect(page.getByRole('radio').nth(0)).toBeDisabled();
  await expect(page.getByText('La plante produit du glucose.', { exact: true })).toBeVisible();
  await noHorizontalOverflow(page);
});
