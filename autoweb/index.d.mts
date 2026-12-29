export type BrowserName = 'chrome' | 'edge' | 'chromium';
export interface Action { timeout?: number; approval?: string }
export interface LogEntry { action: string; origin: string; dryRun: boolean }
export interface Options {
  browser?: BrowserName;
  executable?: string;
  /** Use null for a fresh profile that is deleted on close. */
  profile?: string | null;
  headless?: boolean;
  timeout?: number;
  launchTimeout?: number;
  origins?: string[];
  approvals?: Record<string, string[]>;
  uploadDir?: string;
  downloadDir?: string;
  artifactDir?: string;
  dryRun?: boolean;
  log?: (entry: LogEntry | NetworkEvent) => void;
}
export interface JobOptions { workers?: number; interval?: number; timeout?: number; signal?: AbortSignal }
export type Outcome<T> = {ok: true; value: T} | {ok: false; error: string};
export class AutoWebError extends Error { code: string }
export function detect(): Record<BrowserName, string | undefined>;
export class Browser {
  private constructor();
  static launch(options?: Options): Promise<Browser>;
  readonly signal: AbortSignal;
  readonly preview: LogEntry[];
  pages(): Promise<Page[]>;
  newPage(options?: {newWindow?: boolean}): Promise<Page>;
  run<T,R>(items: T[], task: (page: Page, item: T, index: number, signal: AbortSignal) => Promise<R>,
    options?: JobOptions): Promise<Outcome<R>[]>;
  cancel(): void;
  close(): Promise<void>;
  disconnect(): void;
  restart(): Promise<Browser>;
}
export interface Scope {
  frame(css: string): Scope;
  shadow(css: string): Scope;
  locator(css: string): Locator;
  xpath(path: string): Locator;
  role(role: string, options?: {name?: string}): Locator;
  text(value: string): Locator;
  label(value: string): Locator;
  placeholder(value: string): Locator;
  testId(value: string): Locator;
  attr(name: string, value: string): Locator;
  table(css: string): Locator;
}
export interface NetworkOptions { method?: string; status?: number; trigger?: Locator; timeout?: number }
export interface NetworkEvent { kind: string; method?: string; dryRun?: boolean; status?: number; ms?: number }
export interface Page extends Scope {
  readonly id: string;
  readonly signal: AbortSignal;
  goto(url: string): Promise<void>;
  url(): Promise<string>;
  title(): Promise<string>;
  back(): Promise<void>;
  forward(): Promise<void>;
  reload(): Promise<void>;
  waitFor(css: string, options?: Action): Promise<void>;
  waitForUrl(part: string, options?: Action): Promise<void>;
  waitForRequest(part: string, options?: NetworkOptions): Promise<NetworkEvent>;
  waitForResponse(part: string, options?: NetworkOptions): Promise<NetworkEvent>;
  scrollBy(pixels: number): Promise<void>;
  pick(timeout?: number): Promise<{css:string; javascript:string; python:string}[] | null>;
  suggest(text: string): Promise<{css:string; score:number}[]>;
  dialog(accept?: boolean, promptText?: string): void;
  download(trigger: Locator, name: string, options?: Action): Promise<string | undefined>;
  screenshot(name: string): Promise<string | undefined>;
  activate(): Promise<unknown>;
  close(): Promise<void>;
}
export interface Locator {
  wait(options?: Action): Promise<void>;
  click(options?: Action): Promise<void>;
  doubleClick(options?: Action): Promise<void>;
  rightClick(options?: Action): Promise<void>;
  hover(options?: Action): Promise<void>;
  dragTo(target: Locator, options?: Action): Promise<void>;
  scroll(options?: Action): Promise<void>;
  fill(value: string, options?: Action): Promise<void>;
  type(value: string, options?: Action): Promise<void>;
  press(key: string, options?: Action): Promise<void>;
  clear(options?: Action): Promise<void>;
  select(value: string, options?: Action): Promise<void>;
  check(options?: Action): Promise<void>;
  uncheck(options?: Action): Promise<void>;
  upload(file: string, options?: Action): Promise<void>;
  screenshot(name: string): Promise<string | undefined>;
  count(): Promise<number>;
  text(): Promise<string>;
  html(): Promise<string>;
  value(): Promise<string>;
  checked(): Promise<boolean>;
  attribute(name: string): Promise<string | null>;
  rows(): Promise<Record<string,string>[]>;
}
export function readData(path: string): Promise<unknown>;
export function writeData(path: string, data: unknown): Promise<void>;
export function collect(table: Locator, options?: {
  next?: Locator; limit?: number; checkpoint?: string; timeout?: number
}): Promise<Record<string, string>[]>;
export function windowControl(options?: {
  action?: 'probe'|'find'|'invoke'; approved?: boolean; title?: string; name?: string
}): Promise<{available?:boolean;found?:boolean}>;

export interface WorkflowStep {
  action: 'click' | 'fill' | 'select' | 'check' | 'uncheck' | 'wait' | 'text';
  css: string;
  variable?: string;
}
export interface Workflow { version: 1; url: string; steps: WorkflowStep[] }
export interface Recorder {
  pause(): Promise<void>;
  resume(): Promise<void>;
  stop(): Promise<Workflow>;
}
export interface Fields {
  [name: string]: string | {css: string; attr?: string; all?: boolean; fields?: Fields};
}
export interface Harvest {
  table?: string; root?: string; fields?: Fields; key?: string; next?: string;
  scroll?: string | true; limit?: number; settle?: number;
}
export interface BatchOptions extends JobOptions {
  checkpoint: string; key: string; revision?: string; readOnly?: boolean;
}
export interface Browser {
  record(page?: Page): Promise<Recorder>;
  batch<T,R>(items: T[], job: (page: Page, item: T, index: number, signal: AbortSignal) => Promise<R>,
    options: BatchOptions): Promise<(Outcome<R> & {resumed?: boolean; previous?: string})[]>;
}
export interface Scope {
  /** Unique, visible, exact name. Use page.suggest to review partial matches. */
  find(description: string): Locator;
}
export interface Page {
  record(): Promise<Recorder>;
  extract(fields: Fields): Promise<Record<string,unknown>>;
  extract(fields: Fields, options: {root: string}): Promise<Record<string,unknown>[]>;
  harvest(options?: Harvest): Promise<Record<string,unknown>[]>;
}
export function generate(flow: Workflow, language?: 'python'|'javascript', browser?: BrowserName): string;
