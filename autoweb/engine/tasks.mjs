import { setTimeout as delay } from 'node:timers/promises';
import { check, AutoWebError } from './transport.mjs';

// Each worker owns a page. A failure is a result, never an instruction to resubmit.
export async function runJobs(browser, items, job, { workers = 2, interval = 0, timeout = 60000, signal, onResult } = {}) {
  check(Number.isInteger(workers) && workers >= 1 && workers <= 32 && timeout > 0 && interval >= 0,
    'Options', 'Use 1–32 workers, a positive timeout and a nonnegative interval');
  const results = new Array(items.length);
  const cancel = signal ? AbortSignal.any([browser.signal, signal]) : browser.signal;
  let cursor = 0, next = 0;
  async function worker() {
    while (cursor < items.length) {
      const index = cursor++;
      const start = Math.max(Date.now(), next);
      next = start + interval;
      if (start > Date.now()) await delay(start - Date.now(), null, { signal: cancel });
      cancel.throwIfAborted();
      browser.check();
      let page, stop;
      try {
        page = await browser.newPage();
        const deadline = AbortSignal.timeout(timeout);
        stop = AbortSignal.any([deadline, cancel]);
        stop.throwIfAborted();
        const cancelled = new Promise((_, reject) => {
          stop.onabort = () => reject(new AutoWebError(deadline.aborted ? 'Timeout' : 'Cancelled', 'Job stopped'));
          if (stop.aborted) stop.onabort();
        });
        const value = await Promise.race([cancelled, job(page, items[index], index, stop)]);
        results[index] = { ok: true, value };
      } catch (error) {
        results[index] = { ok: false, error: error.code ?? error.name };
      } finally {
        if (stop) stop.onabort = null;
        await page?.close().catch(() => {});
      }
      onResult?.(index, results[index]);
    }
  }
  const workersDone = await Promise.allSettled(Array.from({ length: Math.min(items.length, workers) }, worker));
  const failed = workersDone.find(worker => worker.status === 'rejected');
  if (failed) throw failed.reason;
  return results;
}
