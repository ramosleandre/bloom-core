import { test as base, expect, type Page, type BrowserContext } from '@playwright/test';
import { createServer, type ServerResponse } from 'node:http';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm, writeFile, readdir } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

type Call = { command: string; args: Record<string, unknown> };
type Session = {
  url: string;
  folder: string;
  release: (fail?: boolean) => void;
  requested: () => number;
  stop: () => void;
};
const test = base.extend<{ session: Session }>({
  session: async ({}, use) => {
    const folder = await mkdtemp(join(tmpdir(), 'bloom-flow-'));
    let waiting: ServerResponse[] = [];
    let requests = 0;
    const model = createServer((request, response) => {
      response.setHeader('Content-Type', 'application/json');
      if (request.url === '/api/show') {
        response.end(JSON.stringify({ details: { format: 'gguf' } }));
        return;
      }
      request.resume();
      request.on('end', () => {
        requests++;
        waiting.push(response);
      });
    });
    await new Promise<void>((resolve) => model.listen(0, '127.0.0.1', resolve));
    const address = model.address();
    if (!address || typeof address === 'string') throw Error('Missing test model port');
    const server = spawn(
      // Own the backend process directly, including abrupt-disconnection tests.
      fileURLToPath(
        new URL(
          `../../.venv/${process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python'}`,
          import.meta.url,
        ),
      ),
      ['-u', '-m', 'bloom', '--ui', '--live', '--no-open', '--port', '9878'],
      {
        cwd: fileURLToPath(new URL('../../', import.meta.url)),
        env: {
          ...process.env,
          BLOOM_OLLAMA_URL: `http://127.0.0.1:${address.port}`,
          BLOOM_AUDIT_PATH: join(folder, 'audit.jsonl'),
          BLOOM_OUTPUT_DIR: join(folder, 'outputs'),
        },
        stdio: ['ignore', 'pipe', 'pipe'],
      },
    );
    let stderr = '';
    server.stderr.on('data', (chunk) => (stderr += chunk.toString()));
    try {
      const url = await new Promise<string>((resolve, reject) => {
        const timer = setTimeout(() => reject(Error(stderr || 'Backend timeout')), 10000);
        server.stdout.on('data', (chunk) => {
          const found = chunk.toString().match(/Open: (http:\/\/\S+)/);
          if (found) {
            clearTimeout(timer);
            resolve(found[1]);
          }
        });
        server.once('error', (error) => {
          clearTimeout(timer);
          reject(error);
        });
      });
      await use({
        url,
        folder,
        requested: () => requests,
        stop: () => {
          server.kill('SIGKILL');
        },
        release: (fail = false) => {
          for (const response of waiting) {
            if (!response.destroyed) {
              response.statusCode = fail ? 500 : 200;
              response.end(JSON.stringify({ response: 'A short translated passage.', done: true }));
            }
          }
          waiting = [];
        },
      });
    } finally {
      model.closeAllConnections();
      await new Promise<void>((resolve) => model.close(() => resolve()));
      server.kill('SIGTERM');
      if (server.exitCode === null && server.signalCode === null)
        await new Promise<void>((resolve) => server.once('exit', () => resolve()));
      await rm(folder, { recursive: true, force: true });
    }
  },
});
async function native(page: Page) {
  await page.addInitScript(() => {
    const callbacks = new Map<number, (event: unknown) => void>();
    const events = new Map<string, number>();
    let id = 0;
    const calls: Array<{ command: string; args: Record<string, unknown> }> = [];
    Object.assign(window, {
      isTauri: true,
      __TAURI_INTERNALS__: {
        transformCallback: (callback: (event: unknown) => void) => {
          callbacks.set(++id, callback);
          return id;
        },
        invoke: async (command: string, args: Record<string, unknown> = {}) => {
          calls.push({ command, args });
          if (command === 'plugin:event|listen') {
            events.set(args.event as string, args.handler as number);
            return args.handler;
          }
          if (command === 'configure_shortcut')
            return { registered: true, message: 'Native test shortcut' };
          if (command === 'show_pie') return true;
        },
      },
      __TAURI_EVENT_PLUGIN_INTERNALS__: { unregisterListener: () => {} },
      flowTest: {
        calls,
        trigger: () => {
          const handler = events.get('bloom-trigger');
          if (handler) callbacks.get(handler)?.({ event: 'bloom-trigger', payload: null });
        },
      },
    });
  });
}
const calls = (page: Page) =>
  page.evaluate(() => (window as unknown as { flowTest: { calls: Call[] } }).flowTest.calls);
async function execution(page: Page, session: Session, context: BrowserContext) {
  const items = (await calls(page)).filter((call) => call.command === 'open_execution');
  const id = items.at(-1)!.args.executionId as string;
  const view = await context.newPage();
  await native(view);
  const url = new URL(session.url);
  url.searchParams.set('view', 'run');
  url.searchParams.set('execution', id);
  await view.goto(url.toString());
  return view as Page;
}

test('processing uses cursor status until result, with shortcut controls and cancelled late response', async ({
  page,
  context,
  session,
}) => {
  await native(page);
  await page.goto(session.url);
  await page.getByText('Use specific text or a local document').click();
  await page.getByLabel('Context text', { exact: true }).fill('Un court passage à traduire.');
  await page.getByRole('button', { name: 'Translate', exact: true }).click();
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(1);
  const view = await execution(page, session, context);
  await view.getByRole('button', { name: 'English', exact: true }).click();
  await expect.poll(session.requested).toBe(1);
  await expect
    .poll(async () => (await calls(page)).some((call) => call.command === 'show_progress'))
    .toBe(true);
  expect((await calls(page)).filter((call) => call.command === 'open_execution')).toHaveLength(1);
  const pie = await context.newPage();
  await native(pie);
  const pieUrl = new URL(session.url);
  pieUrl.searchParams.set('view', 'pie');
  await pie.goto(pieUrl.toString());
  await expect(pie.getByRole('status')).toContainText('Translating');
  await expect
    .poll(async () => (await calls(pie)).filter((call) => call.command === 'move_progress').length)
    .toBeGreaterThan(1);
  await expect(view.getByRole('button', { name: 'Cancel current action' })).toBeVisible();
  await expect(view.locator('.context-preview')).toHaveCount(0);
  session.release();
  await expect(view.locator('.formatted-text')).toHaveText('A short translated passage.');
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(2);
  await expect(pie.locator('.cursor-progress')).toHaveCount(0);
  const moves = (await calls(pie)).filter((call) => call.command === 'move_progress').length;
  await page.waitForTimeout(200);
  expect((await calls(pie)).filter((call) => call.command === 'move_progress')).toHaveLength(moves);
  await expect(page.getByRole('button', { name: /Translate.*Completed/ })).toBeVisible();
  await view.close();
  await page.getByRole('button', { name: 'Translate', exact: true }).click();
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(3);
  const cancelView = await execution(page, session, context);
  await cancelView.getByRole('button', { name: 'English', exact: true }).click();
  await expect.poll(session.requested).toBe(2);
  await expect(cancelView.getByRole('button', { name: 'Cancel current action' })).toBeVisible();
  await page.evaluate(() =>
    (window as unknown as { flowTest: { trigger: () => void } }).flowTest.trigger(),
  );
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(4);
  await cancelView.getByRole('button', { name: 'Cancel current action' }).click();
  await expect(cancelView.getByText('Action cancelled. No result was saved.')).toBeVisible();
  session.release();
  await page.waitForTimeout(200);
  expect((await calls(page)).filter((call) => call.command === 'open_execution')).toHaveLength(4);
  const records = (await readFile(join(session.folder, 'audit.jsonl'), 'utf8'))
    .trim()
    .split('\n')
    .map((line) => JSON.parse(line));
  expect(records.map((run) => run.status)).toEqual(['done', 'cancelled']);
});

test('errors open once and retry retains an original file request', async ({
  page,
  context,
  session,
}) => {
  await native(page);
  await page.goto(session.url);
  await page.getByText('Use specific text or a local document').click();
  const file = join(session.folder, 'recovered.txt');
  await page.getByLabel('Document path').fill(file);
  await page.getByRole('button', { name: 'Save a note', exact: true }).click();
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(1);
  const failed = await execution(page, session, context);
  await expect(failed.getByRole('alert')).toContainText('FileNotFoundError');
  await writeFile(file, 'Recovered file content.');
  await failed.getByRole('button', { name: 'Retry this action' }).click();
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(2);
  const retry = await execution(page, session, context);
  await expect(retry.getByLabel('Edit prepared text')).toHaveValue('Recovered file content.');
  expect(await readdir(session.folder)).not.toContain('outputs');
  await retry.getByRole('button', { name: 'Approve action', exact: true }).click();
  await expect(retry.getByText(/Saved to/)).toBeVisible();
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(3);
  const records = (await readFile(join(session.folder, 'audit.jsonl'), 'utf8'))
    .trim()
    .split('\n')
    .map((line) => JSON.parse(line));
  expect(records.map((run) => run.status)).toEqual(['failed', 'done']);
  const result = JSON.parse(records[1].result.detail);
  expect(await readFile(result.path, 'utf8')).toBe('Recovered file content.');
});

test('connection loss stops the cursor indicator and surfaces the interrupted execution', async ({
  page,
  context,
  session,
}) => {
  await native(page);
  await page.goto(session.url);
  await page.getByText('Use specific text or a local document').click();
  await page.getByLabel('Context text', { exact: true }).fill('Un texte à traduire.');
  await page.getByRole('button', { name: 'Translate', exact: true }).click();
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(1);
  const view = await execution(page, session, context);
  await view.getByRole('button', { name: 'English', exact: true }).click();
  await expect.poll(session.requested).toBe(1);
  await expect
    .poll(async () => (await calls(page)).some((call) => call.command === 'show_progress'))
    .toBe(true);
  session.stop();
  await expect
    .poll(
      async () => (await calls(page)).filter((call) => call.command === 'open_execution').length,
    )
    .toBe(2);
  await expect(view.getByRole('alert')).toContainText('disconnected');
  expect(
    (await calls(page)).at(-2)?.command === 'hide_pie' ||
      (await calls(page)).some((call) => call.command === 'hide_pie'),
  ).toBe(true);
});

test('a model error stops progress and retry uses the frozen context', async ({
  page,
  context,
  session,
}) => {
  await native(page);
  await page.goto(session.url);
  await page.getByText('Use specific text or a local document').click();
  const source = 'Le même passage reste disponible après une erreur du modèle.';
  await page.getByLabel('Context text', { exact: true }).fill(source);
  await page.getByRole('button', { name: 'Translate', exact: true }).click();
  const opened = async () =>
    (await calls(page)).filter((call) => call.command === 'open_execution').length;
  await expect.poll(opened).toBe(1);
  const failed = await execution(page, session, context);
  await failed.getByRole('button', { name: 'English', exact: true }).click();
  await expect.poll(session.requested).toBe(1);
  await expect
    .poll(async () => (await calls(page)).some((call) => call.command === 'show_progress'))
    .toBe(true);
  const hides = (await calls(page)).filter((call) => call.command === 'hide_pie').length;
  session.release(true);
  await expect(failed.getByRole('alert')).toContainText('local model is unavailable');
  await expect.poll(opened).toBe(2);
  expect((await calls(page)).filter((call) => call.command === 'hide_pie').length).toBeGreaterThan(
    hides,
  );
  await failed.getByRole('button', { name: 'Retry this action' }).click();
  await expect.poll(opened).toBe(3);
  const retry = await execution(page, session, context);
  await retry.locator('.context-preview summary').click();
  await expect(retry.locator('.context-preview pre')).toHaveText(source);
  await retry.getByRole('button', { name: 'English', exact: true }).click();
  await expect.poll(session.requested).toBe(2);
  session.release();
  await expect(retry.locator('.formatted-text')).toHaveText('A short translated passage.');
  await expect.poll(opened).toBe(4);
  const records = (await readFile(join(session.folder, 'audit.jsonl'), 'utf8'))
    .trim()
    .split('\n')
    .map((line) => JSON.parse(line));
  expect(records.map((run) => run.status)).toEqual(['failed', 'done']);
});
