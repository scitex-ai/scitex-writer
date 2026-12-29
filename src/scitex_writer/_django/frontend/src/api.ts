/**
 * Writer API client — reads API_BASE from the rendered template.
 * Cloud deployment serves at /writer/; local at /.
 */

import type { KeptComment, KeptComments } from "./comment-keeping";
import type { Hold, Sign } from "./editing-now";

const root = document.querySelector<HTMLElement>(".writer-app");
export const API_BASE: string =
  (root?.dataset.apiBase as string | undefined) || "/";
export const PROJECT_DIR: string =
  (root?.dataset.projectDir as string | undefined) || "";

// Capture the authorized page identity once. Another tab's navigation must
// not redirect this page's in-flight resources to its newly selected project.
export const PROJECT_ID: string = root?.dataset.projectId || "";

/** Who is signed in, as an opaque word; empty when the page does not know. */
export const PERSON: string = root?.dataset.person || "";

/** The build this page was loaded from; empty when the server does not say. */
export const BUILD: string = root?.dataset.build || "";

/** Names this person had here before. */
export const EARLIER_NAMES: string[] = namesIn(root?.dataset.personEarlier);

/** False: the site could not say the names just now, so nothing is kept in the browser. */
export const NAMES_KNOWN = root?.dataset.personSure !== "";

function namesIn(list: string | undefined): string[] {
  const names = JSON.parse(list || "[]");
  return Array.isArray(names) ? names.map(String) : [];
}

let madeUp = "";

/** This page among all open pages; made up anew each time it is loaded. */
function pageWord(): string {
  madeUp ||= Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  return madeUp;
}

/**
 * Resolve an app-relative endpoint ("api/...") against this page's mount and
 * add its project selector. The one place the client builds Writer URLs.
 */
export function resourceUrl(endpoint: string): string {
  // A site-absolute path already carries a mount; stacking API_BASE on it
  // yields /apps/writer/apps/writer/... (404). Refuse rather than guess.
  if (endpoint.startsWith("/")) {
    throw new Error(`Writer endpoint must be app-relative, got ${endpoint}`);
  }
  const url = API_BASE + endpoint;
  const sep = url.includes("?") ? "&" : "?";
  if (root?.dataset.appMode === "standalone") {
    return `${url}${sep}working_dir=${encodeURIComponent(PROJECT_DIR)}`;
  }
  // These compatibility routes already declare their resource project in
  // the path. Keep their selector/conflict checks at the leaf boundary.
  const pathname = endpoint.split("?")[0];
  if (/^api\/project\/\d+\/(?:section\/|manuscript-status\/?$)/.test(pathname)) {
    return url;
  }
  if (!PROJECT_ID) throw new Error("Writer page project identity missing; reload the editor");
  const query = new URLSearchParams(url.split("?")[1] || "");
  const explicit = query.getAll("project");
  if (explicit.some(id => id !== PROJECT_ID)) {
    throw new Error("Resource selector conflicts with Writer page project");
  }
  return explicit.length ? url : `${url}${sep}project=${encodeURIComponent(PROJECT_ID)}`;
}

/** Where `path` is written by several at the same time; null when this server has no such place. */
export function liveAddress(path: string): string | null {
  if (root?.dataset.liveEditing !== "1") return null;
  const url = new URL(resourceUrl(`api/together?path=${encodeURIComponent(path)}`), window.location.href);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  // The same revision the hosted socket and agent use.
  url.searchParams.set("writer_wire", "2");
  return url.href;
}

/** Where the text is that another program removed, as plain text. */
export function keptTextAddress(path: string, name: string): string {
  return resourceUrl(`api/kept-text?path=${encodeURIComponent(path)}&name=${encodeURIComponent(name)}`);
}

/** That text; null when it cannot be had now. */
export async function keptText(path: string, name: string): Promise<string | null> {
  try {
    const answer = await fetch(keptTextAddress(path, name), { signal: AbortSignal.timeout(5000) });
    return answer.ok ? await answer.text() : null;
  } catch {
    return null;
  }
}

export function csrfHeaders(): Record<string, string> {
  // The DOM token also works with CSRF_COOKIE_HTTPONLY / CSRF_USE_SESSIONS.
  const token = document.querySelector<HTMLMetaElement>('meta[name="writer-csrf-token"]')?.content;
  if (!token || token === "NOTPROVIDED") throw new Error("Writer CSRF token missing; reload the editor");
  return { "X-CSRFToken": token };
}

/** A response the server answered with a non-2xx status (message unchanged). */
export class HttpError extends Error {
  readonly status: number;
  /** The JSON object of the answer, for example with its `code`. */
  readonly body: Record<string, unknown>;
  constructor(status: number, statusText: string, body: Record<string, unknown> = {}) {
    super(`${status} ${statusText}`);
    this.name = "HttpError";
    this.status = status;
    this.body = body;
  }
  /** The server does not know this person any more. */
  get signedOut(): boolean {
    // The Writer gives the reason of its own 403; this one came before it.
    return this.status === 401 || (this.status === 403 && !("error" in this.body));
  }
}

/**
 * After a sign-in in another tab the token of this page counts no more. Take
 * the one of a page served now, but only if that page is the same person's:
 * a text is never saved in the name of somebody else who signed in here.
 */
async function renewToken(): Promise<"renewed" | "somebody else" | "no"> {
  if (!PERSON) return "no";
  const response = await fetch(window.location.href, { credentials: "same-origin" });
  if (!response.ok) return "no";
  const now = new DOMParser().parseFromString(await response.text(), "text/html");
  const { person, personEarlier } = now.querySelector<HTMLElement>(".writer-app")?.dataset ?? {};
  if (!person) return "no";
  // Two people never have a name in common; one person can have another name by now.
  const names = [person, ...namesIn(personEarlier)];
  if (![PERSON, ...EARLIER_NAMES].some((name) => names.includes(name))) return "somebody else";
  const TOKEN = 'meta[name="writer-csrf-token"]';
  const token = now.querySelector<HTMLMetaElement>(TOKEN)?.content;
  const mine = document.querySelector<HTMLMetaElement>(TOKEN);
  if (!token || !mine) return "no";
  mine.content = token;
  return "renewed";
}

/** Refused before the Writer saw it: its own refusals are JSON. */
function tokenRefused(response: Response): boolean {
  return response.status === 403 && !(response.headers.get("Content-Type") || "").includes("json");
}

/** A host may answer a signed-out page with its sign-in page, not with 401. */
function atSignIn(response: Response): boolean {
  return response.redirected && !(response.headers.get("Content-Type") || "").includes("json");
}

async function refused(response: Response): Promise<HttpError> {
  if (atSignIn(response)) return new HttpError(401, "Signed out");
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    // An error page is no JSON.
  }
  const { status, statusText } = response;
  return new HttpError(status, statusText, body && typeof body === "object" ? { ...body } : {});
}

export async function apiGet<T>(endpoint: string, signal?: AbortSignal): Promise<T> {
  const url = resourceUrl(endpoint);
  const response = await (signal ? fetch(url, { signal }) : fetch(url));
  if (!response.ok || atSignIn(response)) throw await refused(response);
  return (await response.json()) as T;
}

export async function apiPost<T>(
  endpoint: string,
  body: unknown,
  signal?: AbortSignal,
  options: RequestInit = {},
): Promise<T> {
  const url = resourceUrl(endpoint);
  const send = () =>
    fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", ...csrfHeaders() },
      body: JSON.stringify(body),
      signal,
      ...options,
    });
  let response = await send();
  if (tokenRefused(response)) {
    const token = await renewToken();
    if (token === "somebody else") throw new HttpError(401, "Signed out", { code: "somebody_else" });
    if (token === "renewed") response = await send();
  }
  if (!response.ok || atSignIn(response)) throw await refused(response);
  return (await response.json()) as T;
}

/** Send a form with a file; the browser writes its Content-Type. */
export async function apiPostForm<T>(endpoint: string, form: FormData): Promise<T> {
  const response = await fetch(resourceUrl(endpoint), {
    method: "POST",
    credentials: "same-origin",
    headers: csrfHeaders(),
    body: form,
  });
  if (!response.ok) throw await refused(response);
  return (await response.json()) as T;
}

export async function apiDelete<T>(endpoint: string): Promise<T> {
  const url = resourceUrl(endpoint);
  const response = await fetch(url, { method: "DELETE", credentials: "same-origin", headers: csrfHeaders() });
  if (!response.ok)
    throw new HttpError(response.status, response.statusText);
  return (await response.json()) as T;
}

// Endpoint shapes for convenience
export interface FileContent {
  proposal_base?: string | null;
  path: string;
  content: string;
  /** Send it back with the save: an outdated one is refused (409). */
  version?: string;
  /** When it was written last, in seconds since 1970. */
  changed_at?: number;
  name: string;
  extension: string;
}

export interface SectionEntry {
  name: string;
  path: string;
  filename: string;
  /** A text somebody kept beside this section, and its number. */
  copy_of?: string;
  copy_number?: number;
  /** No text in the chosen language yet: `path` is the original's. */
  untranslated?: boolean;
  /** The text in the chosen language holds only comments so far. */
  only_comments?: boolean;
  /** The own version of the original, without a file yet: it reads as the original. */
  begins?: boolean;
  /** How long the text is; missing when it cannot be read. */
  length?: { words: number; characters: number };
  /** Who changed it last, for who may write; missing when nobody knows. */
  last?: { at: number; by: { name: string; me: boolean; agent: boolean }[] };
}

export interface SectionsResponse {
  doc_type: string;
  sections: SectionEntry[];
}

/** Something this server lacks and the paper needs for its PDF. */
export interface MissingPart {
  key: "pdf" | "letters";
  language: string;
  missing: string[];
  packages: string[];
  message: string;
}

/** The paper's languages by their codes, as its config.yaml names them. */
export interface PaperLanguages {
  original: string;
  others: string[];
  /** No person edits the original: the page shows it only. */
  original_is_kept?: boolean;
}

export interface ProjectInfo {
  project_dir: string;
  project_name: string;
  doc_types: string[];
  has_shared: boolean;
  /** Documents whose whole PDF was made before. */
  whole_pdfs?: string[];
  /** This server makes the PDF of the whole paper when that is chosen. */
  whole_by_itself?: boolean;
  /** An operator turned compiling off on this server. */
  compile_off?: boolean;
  missing_parts?: MissingPart[];
  /** Only told when there is another one than the original. */
  languages?: PaperLanguages;
}

export function getFile(path: string, signal?: AbortSignal, withBase = false): Promise<FileContent> {
  const query = new URLSearchParams({ path });
  if (withBase) query.set("proposal_base", "1");
  return apiGet<FileContent>(`api/file?${query}`, signal);
}

export function saveFile(
  path: string,
  content: string,
  version?: string,
  signal?: AbortSignal,
  /** Not the original's: then the server refuses a path of another text. */
  language?: string,
): Promise<{ success: boolean; path: string; version?: string }> {
  const body = { path, content, version, holder: pageWord(), language };
  return apiPost("api/file", body, signal);
}

/** Tell the server that this page edits `path`, or ask who does. */
export function signHold(
  path: string,
  hold: Sign,
  signal?: AbortSignal,
): Promise<{ hold: Hold | null; version?: string }> {
  // Not `path`: a server from before the holds would save an empty text there.
  const body = { hold, hold_on: path, holder: pageWord() };
  // The last sign is sent while the page is closed.
  return apiPost("api/file", body, signal, hold === "end" ? { keepalive: true } : {});
}

export function listSections(docType: string, language = ""): Promise<SectionsResponse> {
  const chosen = language && `&language=${encodeURIComponent(language)}`;
  return apiGet<SectionsResponse>(
    `api/sections?doc_type=${encodeURIComponent(docType)}${chosen}`,
  );
}

export function projectInfo(): Promise<ProjectInfo> {
  return apiGet<ProjectInfo>("api/project-info");
}

export interface ScholarMeta {
  paper_id: string | null;
  title: string | null;
  authors: string[] | null;
  year: number | null;
  abstract: string | null;
  doi: string | null;
  arxiv_id: string | null;
  pmid: string | null;
  journal: string | null;
  short_journal: string | null;
  impact_factor: number | null;
  citation_count: number | null;
  is_open_access: boolean | null;
  oa_url: string | null;
}

export interface BibEntry {
  citation_key: string;
  entry_type: string;
  bibfile: string;
  doi: string | null;
  title: string | null;
  authors?: string[];
  year?: string;
  /** The journal, or the book. */
  venue?: string;
  scholar?: ScholarMeta;
}

export interface ScholarStatus {
  scholar_importable: boolean;
  scholar_cli_on_path: boolean;
  /** The user's Scholar library is reachable (paths never leave the server). */
  library_available: boolean;
  /** The project's Scholar collection holds at least one saved paper. */
  project_collection: boolean;
  /** Hosted (hub) mode: user-facing copy must not carry shell commands. */
  hosted: boolean;
}
export interface ScholarLibraryEntry {
  paper_id: string;
  doi: string | null;
  arxiv_id: string | null;
  pmid: string | null;
  title: string | null;
  authors?: string[];
  year: number | null;
  venue: string | null;
  is_oa?: boolean | null;
}
export interface ScholarLibraryResponse {
  entries: ScholarLibraryEntry[];
  count: number;
  offset?: number;
  reason?: string;
}

export function scholarStatus(): Promise<ScholarStatus> {
  return apiGet<ScholarStatus>("api/scholar/status");
}
export function scholarLibrary(
  limit = 200,
  offset = 0,
): Promise<ScholarLibraryResponse> {
  return apiGet<ScholarLibraryResponse>(
    `api/scholar/library?limit=${limit}&offset=${offset}`,
  );
}
export function scholarEnrich(): Promise<{ ok: boolean; log: string }> {
  return apiPost("api/scholar/enrich", {});
}
export function scholarAddToManuscript(
  paperId: string,
): Promise<{
  ok: boolean;
  citation_key?: string;
  added?: boolean;
  error?: string;
}> {
  return apiPost("api/scholar/add-to-manuscript", { paper_id: paperId });
}
export interface BibEntriesResponse {
  entries: BibEntry[];
  count: number;
  /** Papers saved to this project in Scholar that no bib entry covers yet. */
  scholar_entries?: ScholarLibraryEntry[];
}
export function bibEntries(): Promise<BibEntriesResponse> {
  return apiGet<BibEntriesResponse>("api/bib/entries");
}

/** A finished LaTeX paper, as the server read it out of a ZIP. */
export interface PaperImport {
  /** Send it back to agree to exactly this. */
  version: string;
  title: string;
  authors: string[];
  abstract: boolean;
  sections: string[];
  references: string[];
  files: string[];
  replaced: string[];
  taken_out: string[];
  added: string[];
  notes: { code: string; names: string; place: string; text: string }[];
  done?: boolean;
  /** Folder with the files that were replaced, from the project's main folder. */
  kept_in?: string;
}
/** Papers (ZIP, Word) in the project's main folder; `imported`: one was brought in. */
export interface PapersThere {
  files: string[];
  imported: boolean;
}
export function papersThere(): Promise<PapersThere> {
  return apiGet<PapersThere>("api/import/paper");
}
/**
 * `paper`: a chosen file, or the path of one in the project. Without `version`
 * it is only read; with it the paper is brought in.
 */
export function importPaper(paper: File | string, version = ""): Promise<PaperImport> {
  const form = new FormData();
  form.append(typeof paper === "string" ? "path" : "paper", paper);
  if (version) form.append("version", version);
  return apiPostForm<PaperImport>("api/import/paper", form);
}

export interface MediaEntry {
  name: string;
  path: string;
  label: string | null;
  /** Its caption, without LaTeX. */
  caption?: string;
  insert: string;
  media_path?: string | null;
  media_ext?: string | null;
  /** App-relative endpoint ("api/thumbnail?..."); resolve with resourceUrl. */
  thumbnail_url?: string | null;
  /** The template's own, not touched yet: it is not in the PDF. */
  example?: boolean;
}
export interface FiguresResponse {
  doc_type: string;
  figures: MediaEntry[];
}
export interface TablesResponse {
  doc_type: string;
  tables: MediaEntry[];
}
export function listFigures(docType: string): Promise<FiguresResponse> {
  return apiGet<FiguresResponse>(
    `api/figures?doc_type=${encodeURIComponent(docType)}`,
  );
}
/** An image made elsewhere in the project (FigRecipe, a script, figures/). */
export interface ProjectFigure {
  path: string;
  name: string;
  ext: string;
  recipe: string | null;
  mtime: number;
  /** The document label when this image was already added, else null. */
  label: string | null;
  figure: string | null;
  thumbnail_url?: string | null;
}
export interface ProjectFiguresResponse {
  doc_type: string;
  figures: ProjectFigure[];
}
export interface AddProjectFigureResponse {
  success: boolean;
  name: string;
  label: string;
  insert: string;
  source: string;
  refreshed: boolean;
}
export function listProjectFigures(docType: string): Promise<ProjectFiguresResponse> {
  return apiGet<ProjectFiguresResponse>(
    `api/project-figures?doc_type=${encodeURIComponent(docType)}`,
  );
}
export function addProjectFigure(
  path: string,
  docType: string,
  caption = "",
): Promise<AddProjectFigureResponse> {
  return apiPost<AddProjectFigureResponse>("api/project-figures/add", {
    path,
    doc_type: docType,
    ...(caption ? { caption } : {}),
  });
}
export function listTables(docType: string): Promise<TablesResponse> {
  return apiGet<TablesResponse>(
    `api/tables?doc_type=${encodeURIComponent(docType)}`,
  );
}

// Manuscript hints feed (dynamic-paper inline hints) — the signals the compile
// pipeline already computes (undefined refs/cites, unverified claims), served
// as a feed the Details pane renders as quiet Overleaf/OpenAI-style hints.
export type HintSeverity = "info" | "advice" | "warning" | "error";
export interface Hint {
  id: string;
  kind: string;
  severity: HintSeverity;
  message: string;
  location: { file: string | null; line: number | null; page: number | null };
  claim_id: string | null;
  source: string;
}
export interface HintsFeed {
  schema: string;
  summary: {
    total: number;
    by_severity: Record<string, number>;
    by_kind: Record<string, number>;
  };
  hints: Hint[];
}
/** A section that is not in the PDF, because nobody wrote it yet. */
export interface LeftOutSection {
  title: string;
  file: string;
}
export function leftOutSections(
  docType: string,
): Promise<{ doc_type: string; sections: LeftOutSection[] }> {
  return apiGet(`api/left-out?doc_type=${encodeURIComponent(docType)}`);
}
/** A text that is not in step with the original (SSOT), and which side changed. */
export interface WaitingText {
  language: string;
  path: string;
  side: "language" | "original" | "both" | "unknown";
  changes: number;
}
export function waitingTexts(): Promise<{ waiting: WaitingText[] }> {
  return apiGet("api/waiting");
}
export function manuscriptHints(): Promise<HintsFeed> {
  return apiGet<HintsFeed>("api/hints");
}

// PDF annotations (ADR 0001 pen-tablet feedback loop) — POST-only spike 0
// (docs/04_DESIGN_PDF_ANNOTATION_FEEDBACK_LOOP.md §2.1/§6.1): the backend
// has no update/resolve endpoint yet, so this posts a mark once at creation;
// text edits stay client-side-only until a later spike adds PATCH.
export interface PostAnnotationRequest {
  page: number;
  doc_type?: string;
  kind?: "text_comment";
  payload: { text: string; [key: string]: unknown };
  region?: Record<string, number>;
  build_id?: string;
  source_ref?: Record<string, unknown>;
  author?: string;
}
export interface PostAnnotationResponse {
  ok: boolean;
  annotation_id: string;
  source_ref: unknown;
  notified: boolean;
  notify_error: string | null;
}
/** The comments beside the PDF, kept with the paper. */
export const commentsAddress = {
  all: () => apiGet<KeptComments>("api/comments"),
  add: (body: object) => apiPost<KeptComment>("api/comments", body),
  edit: (body: object) =>
    apiPost<KeptComment>("api/comments", body, undefined, { method: "PATCH" }),
  remove: (id: string) =>
    apiPost<{ id: string }>("api/comments", { id }, undefined, {
      method: "DELETE",
    }),
};

export function postAnnotation(
  body: PostAnnotationRequest,
): Promise<PostAnnotationResponse> {
  return apiPost<PostAnnotationResponse>("api/annotations", body);
}
