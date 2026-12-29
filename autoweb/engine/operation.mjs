import { AsyncLocalStorage } from 'node:async_hooks';
import { setTimeout as sleep } from 'node:timers/promises';
import { AutoWebError, check } from './transport.mjs';

// Nested calls inherit the earlier deadline and share dispatch state across the RPC.
const active = new AsyncLocalStorage();
// Cleanup can restore the page or release input even after a deadline.
export const cleanup = fn => active.exit(fn);
export const dispatchState = () => active.getStore().state;

export function guard() {
  const ctx = active.getStore();
  if (ctx?.signal.aborted) throw ctx.signal.reason instanceof AutoWebError
    ? ctx.signal.reason : new AutoWebError('Cancelled', 'Operation cancelled');
  if (ctx && performance.now() >= ctx.until) throw new AutoWebError('Timeout','Operation timed out');
}

export function dispatched() {
  guard();
  const ctx = active.getStore();
  if (ctx) ctx.state.sent = true;
}

export async function pause(ms, signal) {
  guard();
  const ctx = active.getStore();
  const stop = ctx ? AbortSignal.any([ctx.signal, signal]) : signal;
  try { await sleep(ms, undefined, {signal:stop}); }
  catch { guard(); throw new AutoWebError('Cancelled','Page closed'); }
  guard();
}

export async function operation({signal,timeout,independent=false}, fn) {
  const parent = active.getStore();
  const deadline = new AbortController();
  let until = parent?.until ?? Infinity;
  let timer;
  if (timeout != null) {
    check(Number.isInteger(timeout) && timeout>0 && timeout<=3600000,'Options','Timeout must be 1–3600000 ms');
    until = Math.min(until,performance.now()+timeout);
    timer = setTimeout(()=>deadline.abort(new AutoWebError('Timeout','Operation timed out')), timeout);
  }
  const combined = AbortSignal.any([parent?.signal,signal,deadline.signal].filter(Boolean));
  const state = independent ? {sent:false} : parent?.state ?? {sent:false};
  try {
    return await active.run({signal:combined,until,state},async()=>{
      guard();
      const result = await fn(combined);
      guard();
      return result;
    });
  } catch (error) {
    if (error instanceof AutoWebError && !error.outcome) error.outcome = state.sent ? 'unknown' : 'prevented';
    throw error;
  } finally {
    if (parent && state.sent) parent.state.sent=true;
    clearTimeout(timer);
  }
}
