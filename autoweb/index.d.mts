export type BrowserName = 'chrome' | 'edge' | 'chromium';
export type Condition = string | {
  text?: string; url?: string; ready?: true; stable?: number; idle?: number;
  visible?: string; hidden?: string; enabled?: string;
  value?: {css:string; is:string}; checked?: {css:string; is:boolean}; table?: {css:string; rows:number};
};
export interface Action {
  timeout?: number; approval?: string; signal?: AbortSignal; expect?: Condition; verify?: boolean
}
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
  strict?: boolean;
  approvals?: Record<string, string[]>;
  uploadDir?: string;
  downloadDir?: string;
  artifactDir?: string;
  dryRun?: boolean;
  log?: (entry: LogEntry | NetworkEvent) => void;
}
export interface JobOptions { workers?: number; interval?: number; timeout?: number; signal?: AbortSignal }
export type Outcome<T> = {ok: true; value: T} | {ok: false; error: string};
export class AutoWebError extends Error { code: string; outcome?: 'unknown'|'prevented' }
export function detect(): Record<BrowserName, string | undefined>;
export class Browser {
  private constructor();
  static launch(options?: Options): Promise<Browser>;
  readonly signal: AbortSignal;
  readonly preview: LogEntry[];
  pages(options?: {urlFilter?: (url:string)=>boolean}): Promise<Page[]>;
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
export interface NetworkOptions extends Pick<Action,"approval"|"signal"> { method?: string; status?: number; trigger?: Locator; timeout?: number }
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
  waitUntil(condition: Condition, options?: Pick<Action,"timeout"|"signal">): Promise<void>;
  waitFor(css: string, options?: Action): Promise<void>;
  waitForUrl(part: string, options?: Action): Promise<void>;
  waitForRequest(part: string, options?: NetworkOptions): Promise<NetworkEvent>;
  waitForResponse(part: string, options?: NetworkOptions): Promise<NetworkEvent>;
  scrollBy(pixels: number): Promise<void>;
  pick(timeout?: number): Promise<{css:string; javascript:string; python:string}[] | null>;
  suggest(text: string): Promise<{css:string; score:number}[]>;
  dialog(accept?: boolean, promptText?: string, options?: {approval?:string}): Promise<void>;
  download(trigger: Locator, name: string, options?: Action & {expectedUrl?: string}): Promise<string | undefined>;
  screenshot(name: string, options?: {approval?:string}): Promise<string | undefined>;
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
  screenshot(name: string, options?: {approval?:string}): Promise<string | undefined>;
  count(): Promise<number>;
  text(): Promise<string>;
  html(): Promise<string>;
  value(): Promise<string>;
  checked(): Promise<boolean>;
  attribute(name: string): Promise<string | null>;
  rows(): Promise<Record<string,string>[]>;
}
export type Row = Record<string,unknown>;
export interface RowOptions {
  columns?: Record<string,string>; required?: string[]; key?: string; expectedRows?: number; safeCsv?: boolean;
}
export function readData(path: string, options?: {sheet?:string}): Promise<unknown>;
export function writeData(path: string, data: unknown, options?: RowOptions): Promise<void | number>;
export function writeWorkbook(path: string, sheets: Record<string, Row[]>): Promise<void>;
export function readRows(path: string): AsyncGenerator<Row>;
export function writeRows(path: string, data: Iterable<Row> | AsyncIterable<Row>, options?: RowOptions): Promise<number>;
export interface Review {
  revision: string;
  counts: {pending:number; confirmed:number; review:number; retryable:number};
  records: {token:string; status:keyof Review['counts']}[];
}
export function recovery(checkpoint:string, decision?: {id:string|number} | {
  id:string|number; outcome:'confirmed'|'prevented'; receipt:string; value?:unknown;
}): Review;
export function collect(table: Locator, options?: {
  next?: Locator; approval?: string; limit?: number; checkpoint?: string; timeout?: number
}): Promise<Record<string, string>[]>;
export function windowControl(options?: {
  action?: 'probe'|'find'|'invoke'; approved?: boolean; title?: string; name?: string
}): Promise<{available?:boolean;found?:boolean}>;

export interface WorkflowStep {
  action: 'click' | 'fill' | 'select' | 'check' | 'uncheck' | 'wait' | 'text';
  css: string;
  variable?: string;
  approval?: string;
  expect?: string;
}
export interface PlanStep {
  action: WorkflowStep['action'] | 'assert' | 'press' | 'download' | 'set' | 'emit' | 'call' | 'if' | 'else'
    | 'each' | 'end' | 'try' | 'catch' | 'navigate' | 'tab' | 'switch';
  id?: string; css?: string; variable?: string; as?: string; value?: string|number|boolean;
  approval?: string; expect?: string; condition?: Condition; fallbacks?: string[]; timeout?: number;
  key?: string; file?: string; url?: string; tab?: string; block?: string; equals?: string|number|boolean;
  fields?: Record<string,string>;
}
export interface WorkflowV1 { version: 1; url: string; strict?: boolean; skipped?: number; steps: WorkflowStep[] }
export interface WorkflowV2 { version: 2; url: string; strict?: boolean; skipped?: number; steps: PlanStep[]; blocks?: Record<string,PlanStep[]> }
export type Workflow = WorkflowV1 | WorkflowV2;
export interface RunOptions {
  inputs?: Record<string,string|number|boolean>; rows?: Row[]; network?: boolean; maxSteps?: number;
  maxTabs?: number; timeout?: number; signal?: AbortSignal;
}
export interface RequestMetric {endpoint:string; method:string; status:number; ms:number; failed:boolean}
export interface RunStats {
  total:number; failed:number; ms:number; network:RequestMetric[];
  timeline: {step:number; action:string; ms:number; status:'ok'|'failed'|'caught'}[];
}
export interface WorkflowResult extends RunStats {rows:Row[]}
export function migrate(flow:Workflow): WorkflowV2;
export function renderReport(stats:RunStats & {status?:string}): Promise<string>;
export function prepareRows(rows:Row[],options?: Omit<RowOptions,'safeCsv'> & {
  where?: {column:string; equals:unknown}; transform?: Record<string,'trim'|'lower'|'upper'|'number'>;
  join?: {rows:Row[]; on:string; right?:string; fields:Record<string,string>; required?:boolean}
}): Row[];
export interface Recorder {
  switchTo(page:Page): Promise<void>;
  pause(): Promise<void>;
  resume(): Promise<void>;
  stop(): Promise<Workflow>;
}
export interface Fields {
  [name: string]: string | {css: string; attr?: string; all?: boolean; fields?: Fields};
}
export interface Harvest {
  table?: string; root?: string; fields?: Fields; key?: string; next?: string;
  scroll?: string | true; limit?: number; settle?: number; approval?: string;
  required?: string[]; expectedRows?: number; columns?: Record<string,string>;
  report?: boolean; validate?: boolean;
}
export interface HarvestReport {
  rows: Row[];
  summary: {pages:number; sourceRows:number; collected:number; duplicates:number; conflicts:number; missing:number;
            complete:boolean; stop:'end'|'limit'|'preview'|'timeout'};
}
export interface BatchOptions extends JobOptions {
  checkpoint: string; key: string; revision?: string; readOnly?: boolean;
}
export interface Browser {
  runWorkflow(flow:Workflow, options?:RunOptions): Promise<WorkflowResult>;
  record(page?: Page, options?: {extended?:boolean}): Promise<Recorder>;
  batch<T,R>(items: T[], job: (page: Page, item: T, index: number, signal: AbortSignal) => Promise<R>,
    options: BatchOptions): Promise<(Outcome<R> & {resumed?: boolean; previous?: string})[]>;
}
export interface Scope {
  /** Unique, visible, exact name. Use page.suggest to review partial matches. */
  find(description: string): Locator;
}
export interface Page {
  inspectNetwork(limit?:number): void;
  networkHistory(): RequestMetric[];
  record(options?:{extended?:boolean}): Promise<Recorder>;
  extract(fields: Fields): Promise<Record<string,unknown>>;
  extract(fields: Fields, options: {root: string}): Promise<Record<string,unknown>[]>;
  harvest(options: Harvest & {report:true}): Promise<HarvestReport>;
  harvest(options?: Harvest & {report?:false}): Promise<Row[]>;
  harvest(options: Harvest): Promise<HarvestReport | Row[]>;
}
export function generate(flow: Workflow, language?: 'python'|'javascript', browser?: BrowserName): string;
export function queueJob(id:string):Promise<{id:string;status:string;next:string}>;
export function testJob(id:string):ReturnType<typeof queueJob>;
export function activateJob(id:string):Promise<string>;
export function missedJobs():Promise<Array<{job:string;day:string;due:number;anchor:number;run:string|null;state:string}>>;
