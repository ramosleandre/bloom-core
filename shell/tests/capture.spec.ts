import { test, expect, chromium } from '@playwright/test';
import { createServer } from 'node:http';
import { createConnection } from 'node:net';
import { mkdtemp, readdir, rm, access, mkdir, copyFile } from 'node:fs/promises';
import { tmpdir, homedir, userInfo } from 'node:os';
import { join, resolve } from 'node:path';

test('Chromium capture reads the active document and selection across older tabs', async () => {
  try {
    await access(
      join(homedir(), '.config/google-chrome/NativeMessagingHosts/com.bloom.capture.json'),
    );
  } catch {
    test.skip(true, 'Run make browser-setup before the native connector test');
  }
  const temporary = await mkdtemp(join(tmpdir(), 'bloom-connector-'));
  const server = createServer((request, response) => {
    response.setHeader('Content-Type', 'text/html');
    response.end(
      request.url === '/lesson'
        ? '<title>Korean lesson fixture</title><main><article><p>Korean vocabulary fixture.</p></article></main>'
        : '<title>Course fixture</title><nav>Unrelated navigation</nav><main><article><p>Photosynthesis uses sunlight to produce glucose.</p><p>Plants release oxygen.</p></article></main>',
    );
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  if (!address || typeof address === 'string') throw new Error('No fixture port');
  const hosts = join(temporary, 'profile', 'NativeMessagingHosts');
  await mkdir(hosts, { recursive: true });
  await copyFile(
    join(homedir(), '.config/google-chrome/NativeMessagingHosts/com.bloom.capture.json'),
    join(hosts, 'com.bloom.capture.json'),
  );
  const extension = resolve('browser-extension');
  const context = await chromium.launchPersistentContext(join(temporary, 'profile'), {
    channel: 'chromium',
    headless: true,
    executablePath: process.env.BLOOM_CHROMIUM_EXECUTABLE || undefined,
    env: { ...process.env, XDG_RUNTIME_DIR: temporary } as Record<string, string>,
    args: [`--disable-extensions-except=${extension}`, `--load-extension=${extension}`],
  });
  try {
    if (!context.serviceWorkers().length) await context.waitForEvent('serviceworker');
    const page = await context.newPage();
    await page.goto(`http://127.0.0.1:${address.port}`);
    await page.bringToFront();
    const folder = join(temporary, `bloom-capture-${userInfo().uid}`);
    await expect
      .poll(async () => {
        try {
          return (await readdir(folder)).length;
        } catch {
          return 0;
        }
      })
      .toBeGreaterThan(0);
    const capture = async () => {
      const [name] = await readdir(folder);
      return await new Promise<{
        text: string;
        source: string;
        focused: boolean;
        title: string;
        url: string;
      }>((resolve, reject) => {
        const socket = createConnection(join(folder, name), () => socket.write('capture'));
        let data = '';
        socket.setTimeout(4000, () => socket.destroy(new Error('Capture timed out')));
        socket.on('data', (chunk) => (data += chunk.toString()));
        socket.on('error', reject);
        socket.on('end', () => {
          try {
            resolve(JSON.parse(data));
          } catch (error) {
            reject(error);
          }
        });
      });
    };
    const document = await capture();
    expect(document.focused).toBe(true);
    expect(document.text).toContain('Photosynthesis');
    expect(document.text).not.toContain('Unrelated navigation');
    await page.evaluate(() => {
      const range = window.document.createRange();
      range.selectNodeContents(window.document.querySelector('article p')!);
      const selection = getSelection()!;
      selection.removeAllRanges();
      selection.addRange(range);
    });
    const selected = await capture();
    expect(selected.source).toBe('Browser selection');
    expect(selected.text).toBe('Photosynthesis uses sunlight to produce glucose.');
    expect(selected.title).toBe('Course fixture');
    const lesson = await context.newPage();
    await lesson.goto(`http://127.0.0.1:${address.port}/lesson`);
    await lesson.bringToFront();
    await lesson.evaluate(() => {
      const range = window.document.createRange();
      range.selectNodeContents(window.document.querySelector('article p')!);
      getSelection()!.removeAllRanges();
      getSelection()!.addRange(range);
    });
    const lessonSelection = await capture();
    expect(lessonSelection.text).toBe('Korean vocabulary fixture.');
    expect(lessonSelection.title).toBe('Korean lesson fixture');
    await page.bringToFront();
    expect((await capture()).text).toBe('Photosynthesis uses sunlight to produce glucose.');
    await page.evaluate(() => getSelection()!.removeAllRanges());
    const restored = await capture();
    expect(restored.text).toContain('Plants release oxygen.');
    expect(restored.text).not.toContain('Korean');
    expect(restored.title).toBe('Course fixture');
    expect(restored.url).toBe(`http://127.0.0.1:${address.port}/`);
  } finally {
    await context.close();
    server.close();
    await rm(temporary, { recursive: true, force: true });
  }
});
