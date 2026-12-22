import { test, expect } from '@playwright/test';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

// The real Python core and page, with a stand-in for the two local models.
test('the user sees, corrects and erases what Bloom remembers', async ({ page }) => {
  const folder = await mkdtemp(join(tmpdir(), 'bloom-memory-'));
  const prompts: string[] = [];
  const model = createServer((request, response) => {
    let raw = '';
    request.on('data', (chunk) => (raw += chunk));
    request.on('end', () => {
      const body = JSON.parse(raw);
      const answer = (value: unknown) => response.end(JSON.stringify(value));
      response.setHeader('Content-Type', 'application/json');
      if (request.url === '/api/show')
        return answer({ details: { format: 'gguf' }, capabilities: ['decision'] });
      if (request.url === '/v1/systemone') {
        const [name, question] = Object.entries(body.questions)[0] as [
          string,
          { criteria: Record<string, null> },
        ];
        const options = Object.keys(question.criteria);
        const choice = name === 'kind' ? options[0] : options[options.length - 1];
        const probabilities = Object.fromEntries(options.map((o) => [o, o === choice ? 0.9 : 0.1]));
        return answer({ answers: { [name]: { type: 'choice', choice, probabilities } } });
      }
      prompts.push(body.prompt);
      answer({ response: 'Yes, Thursday works for me.', done: true });
    });
  });
  await new Promise<void>((resolve) => model.listen(0, '127.0.0.1', resolve));
  const address = model.address();
  if (!address || typeof address === 'string') throw Error('Missing test model port');
  const server = spawn(
    fileURLToPath(new URL('../../.venv/bin/python', import.meta.url)),
    ['-u', '-m', 'bloom', '--ui', '--live', '--no-open', '--port', '9879'],
    {
      cwd: fileURLToPath(new URL('../../', import.meta.url)),
      env: {
        ...process.env,
        BLOOM_OLLAMA_URL: `http://127.0.0.1:${address.port}`,
        BLOOM_AUDIT_PATH: join(folder, 'audit.jsonl'),
        BLOOM_OUTPUT_DIR: join(folder, 'outputs'),
      },
      stdio: ['ignore', 'pipe', 'inherit'],
    },
  );
  const reply = async () => {
    await page.getByRole('button', { name: 'Activity', exact: true }).click();
    const details = page.locator('details.context-input');
    if (!(await details.evaluate((node: HTMLDetailsElement) => node.open)))
      await details.locator('summary').click();
    await page.getByLabel('Context text', { exact: true }).fill('Could we meet on Thursday?');
    await page.getByRole('button', { name: 'Draft a reply', exact: true }).click();
    await page.getByRole('button', { name: 'Accept', exact: true }).click();
    await expect.poll(() => prompts.length).toBeGreaterThan(0);
    await page.getByRole('button', { name: /^Approve/ }).click();
    await expect(page.getByRole('button', { name: 'Capture context' })).toBeEnabled();
    await page.getByRole('button', { name: 'Memory', exact: true }).click();
  };
  try {
    const url = await new Promise<string>((resolve, reject) => {
      const timer = setTimeout(() => reject(Error('Backend timeout')), 10000);
      server.stdout.on('data', (chunk) => {
        const found = chunk.toString().match(/Open: (http:\/\/\S+)/);
        if (found) {
          clearTimeout(timer);
          resolve(found[1]);
        }
      });
    });
    await page.goto(url);
    await page.getByRole('button', { name: 'Memory', exact: true }).click();
    await expect(page.getByText('Nothing yet.')).toBeVisible();

    await page.getByLabel('My preferences').fill('Sign as Sam.');
    await page.getByRole('button', { name: 'Save' }).first().click();
    await expect(page.getByRole('button', { name: 'Save' }).first()).toBeDisabled();
    await page.getByLabel('Private places').fill('https://www.MyBank.example/login\nsignal');
    await page.getByRole('button', { name: 'Save' }).nth(1).click();
    await expect(page.getByLabel('Private places')).toHaveValue('mybank.example\nsignal');

    await reply();
    expect(prompts[0].split('SOURCE DATA:')[0]).toContain('Sign as Sam.');
    const entry = page.locator('.memory-entries li');
    await expect(entry).toHaveCount(1);
    await expect(entry).toContainText('Draft a reply');
    await expect(entry).toContainText('mail or chat message');
    await expect(entry.locator('blockquote')).toHaveText('Yes, Thursday works for me.');
    for (const width of [1440, 420]) {
      await page.setViewportSize({ width, height: 900 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
        true,
      );
    }
    await page.setViewportSize({ width: 1440, height: 1000 });
    if (process.env.BLOOM_SCREENSHOT)
      await page.screenshot({ path: process.env.BLOOM_SCREENSHOT, fullPage: true });

    await page.getByRole('button', { name: /^Forget: Draft a reply/ }).click();
    await expect(page.getByText('Nothing yet.')).toBeVisible();

    await page.getByLabel('Remember my choices').click();
    await expect(page.getByLabel('Remember my choices')).not.toBeChecked();
    await reply();
    await expect(page.getByText('Nothing yet.')).toBeVisible();

    await page.getByLabel('Remember my choices').click();
    await expect(page.getByLabel('Remember my choices')).toBeChecked();
    await reply();
    await expect(entry).toHaveCount(1);
    await page.getByRole('button', { name: 'Forget everything' }).click();
    await expect(entry).toHaveCount(1); // one click only asks
    await page.getByRole('button', { name: 'Confirm: forget everything' }).click();
    await expect(page.getByText('Nothing yet.')).toBeVisible();
    await expect(page.getByLabel('My preferences')).toHaveValue('Sign as Sam.');
  } finally {
    model.closeAllConnections();
    model.close();
    server.kill('SIGTERM');
    if (server.exitCode === null && server.signalCode === null)
      await new Promise<void>((resolve) => server.once('exit', () => resolve()));
    await rm(folder, { recursive: true, force: true });
  }
});
