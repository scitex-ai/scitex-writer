/**
 * Writer API client — reads API_BASE from the rendered template.
 * Cloud deployment serves at /writer/; local at /.
 */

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
}

async function refused(response: Response): Promise<HttpError> {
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
  if (!response.ok) throw await refused(response);
  return (await response.json()) as T;
}

export async function apiPost<T>(
  endpoint: string,
  body: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const url = resourceUrl(endpoint);
  const response = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...csrfHeaders() },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok) throw await refused(response);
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
  path: string;
  content: string;
  /** Send it back with the save: an outdated one is refused (409). */
  version?: string;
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
}

export interface ProjectInfo {
  project_dir: string;
  project_name: string;
  doc_types: string[];
  has_shared: boolean;
  /** Documents whose whole PDF was made before. */
  whole_pdfs?: string[];
  /** An operator turned compiling off on this server. */
  compile_off?: boolean;
  missing_parts?: MissingPart[];
  languages?: PaperLanguages;
}

export function getFile(path: string, signal?: AbortSignal): Promise<FileContent> {
  return apiGet<FileContent>(`api/file?path=${encodeURIComponent(path)}`, signal);
}

export function saveFile(
  path: string,
  content: string,
  version?: string,
  signal?: AbortSignal,
): Promise<{ success: boolean; path: string; version?: string }> {
  return apiPost("api/file", { path, content, version }, signal);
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
export function postAnnotation(
  body: PostAnnotationRequest,
): Promise<PostAnnotationResponse> {
  return apiPost<PostAnnotationResponse>("api/annotations", body);
}
