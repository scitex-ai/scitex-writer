# Public PDF compile: the out-of-process pool

`POST /api/v1/writer/compiles` (`writer.compiles.create`) compiles an uploaded
LaTeX source bundle to PDF for any caller the host's public tier admits,
including anonymous callers. Running untrusted TeX is the riskiest thing the
writer API does, so the web process never runs it.

## Flow

1. **Validate** (web process, `_rest/_bundle.py`). The body is
   `{files: [{path, content_base64}], main}`. Refused:
   - absolute paths, `..`, `.`, empty segments, backslashes and NUL;
   - segments outside `[A-Za-z0-9._-]` or starting with `.`;
   - extensions other than `.tex .bib .bst .cls .sty .bbx .cbx .png .jpg .jpeg .pdf .eps .txt .csv .dat`;
   - more than 200 files or 20 000 000 decoded bytes for the public class
     (`call.limits`, profile `pdf-compile-public`), or 1000 files / 100 MB
     for members;
   - text sources using `\write18`, `\directlua` and the other Lua hooks,
     `\ShellEscape`, `\input|` and pipe opens, or `^^5c` escapes.
   The primitive scan is defence in depth. Shell escape is also off in the
   worker, and the worker runs in the sandbox below.
2. **Spool** (web process, `_rest/_pool.py:submit`). The bundle is written to
   `<spool>/<pool>/tmp/<id>/` and renamed into `queued/<id>/`. The pool is
   `public` for the public class and `member` for members and paid callers.
   The request answers 202 `{"job": Job}`. The job id is
   `secrets.token_urlsafe(24)`, and the job stores a SHA-256 of the caller
   identity; any other caller gets the same 404 as for an absent job.
3. **Refusals instead of stalls.**
   - No worker heartbeat younger than 30 s in the pool: 503
     `writer.compile_unavailable` with `Retry-After: 60`.
   - 20 or more queued jobs: 503 `writer.queue_full` with `Retry-After: 30`.
   - No spool configured: 503 `writer.compile_unavailable`.
4. **Compile** (worker). The worker claims the next job by atomic rename
   `queued/ -> running/`, picking paid before member before public and then
   the oldest. It copies the sources into a fresh temp dir and runs:

   ```
   latexmk -norc -pdf -no-shell-escape -interaction=nonstopmode \
           -halt-on-error -file-line-error -cd <main>
   ```

   The environment is minimal: `openin_any=p openout_any=p shell_escape=f`,
   with `HOME`, `TEXMFOUTPUT`, `TEXMFVAR` and `TMPDIR` set to the temp dir.
   Nothing else is inherited from the worker's environment. The child gets
   these limits:
   - `RLIMIT_AS` 2 GiB, `RLIMIT_CPU` 240 s, `RLIMIT_FSIZE` 64 MB, no core
     dumps;
   - a wall clock of 120 s (public) or 300 s (member), enforced by killing
     the process group.

   A job stopped by either time limit fails with `writer.time_limit_reached`
   and says the time; `limit` is `cpu_seconds` or `wall_seconds`. The CPU
   limit stops TeX, not latexmk, which then ends with code 12 as for any
   mistake. The worker therefore reads the program's return code (152, from
   SIGXCPU) in latexmk's last summary, and checks that the programs used that
   much CPU time.

   The page count is read from pdfTeX's `Output written on ... (N pages, B
   bytes)` log line. A PDF over 50 pages or 20 MB (public) fails the job
   with `writer.limits_exceeded`, and the problem's `limit` names which
   limit. The worker writes `job.json`, `output.pdf` and the last 4 KiB of
   the log into `done/<id>/`, then deletes the temp dir and the sources.
5. **Read back** (web process). `GET /api/v1/writer/jobs/{id}` returns the
   API-J001 Job: `priority_class`, `queued_seconds`, `queue_position` while
   queued, and `result = {compile_id, pages, pdf_bytes, expires_at}` on
   success. `GET /api/v1/writer/compiles/{compile_id}` returns the PDF as
   `pdf_base64` and the `log_tail`. The compile id is the job id.
6. **Expire.** A janitor pass in each worker deletes finished jobs 24 h after
   they finished. It also fails jobs that a dead worker left in `running/`.

The heartbeat file is `<spool>/<pool>/worker-<host>-<pid>.heartbeat`. Each
worker touches it every 5 s, including during a compile.

## The sandbox container (hub compose)

The worker file `_rest/_pool.py` imports only the standard library. The image
needs TeX Live (`latexmk`, `pdflatex`, `bibtex`/`biber`) and Python ≥ 3.10.
The worker can be started either way:

```
scitex-writer api serve-compiles --spool /spool --pool public
python3 /path/to/scitex_writer/_rest/_pool.py --spool /spool --pool public
```

Run two worker processes for the public pool (2 slots), each in a container
like this:

```
docker run --network none --read-only --tmpfs /tmp \
  --security-opt no-new-privileges --cap-drop ALL --user 1000:1000 \
  --pids-limit 256 --memory 2g --cpus 2 \
  -v /srv/writer-spool:/spool \
  <texlive image> scitex-writer api serve-compiles --spool /spool --pool public
```

- The default seccomp profile stays on (no `--security-opt seccomp=unconfined`).
- Only `/spool` and the tmpfs `/tmp` are writable.
- The web container mounts the same spool and sets
  `SCITEX_WRITER_COMPILE_SPOOL=/spool` (Django setting or environment).
- The host must accept request bodies of at least 28 MiB on this route
  (`DATA_UPLOAD_MAX_MEMORY_SIZE`), the size of a base64-encoded 20 MB bundle.

With `SCITEX_WRITER_COMPILE_OFF` set, the web process answers new compiles with
503 `writer.compile_unavailable`, and a worker ends queued jobs with the same
code without starting TeX. Set it for both.

The member pool runs the same image with `--pool member`. Paid jobs share
that pool and are claimed first.

**Image.** Build `scripts/containers/Dockerfile.compile-worker`: Ubuntu 24.04,
the Debian TeX Live packages, `latexmk`, `biber` and a bare `python3`.
Nothing is installed with pip. The worker file and the two modules it loads
from beside it are copied in the package layout, to
`/opt/scitex-writer/_rest/_pool.py`, `/opt/scitex-writer/_compile/_confine.py`
and `/opt/scitex-writer/_compile/_turned_off.py`,
and the image runs `python3 -I /opt/scitex-writer/_rest/_pool.py`. Build it
from the repository root:

```
docker build -f scripts/containers/Dockerfile.compile-worker -t scitex-writer-compile-worker .
```

A host can also bind-mount a checkout read-only and run the file directly:

```
python3 /scitex-writer/src/scitex_writer/_rest/_pool.py --spool /spool --pool public
```

That invocation was verified with every flag above, as uid 1000. It
compiled a hello-world bundle, and `\immediate\write18` was logged as
`runsystem(...)...disabled.`. The general `scripts/containers/Dockerfile` is
not suitable: it copies a `requirements/python.txt` that the repository
does not contain, and `latexmk` is not in its package list.

**Who owns the spool.** The worker runs as uid 1000 and claims a job by
renaming `queued/<id>` into `running/`, then writes its result there. It can
only do so with jobs it owns. Line the submitter up with the workers in one of
two ways:

- run the web process as uid 1000 (nothing to configure), or
- run it as root and set `SCITEX_WRITER_COMPILE_SPOOL_OWNER=1000:1000`: every
  staged job (and the pool directories) is chowned to that owner before the
  atomic rename into `queued/`.

Before staging, the submitter reads the uid of the live workers (owners of
their fresh heartbeat files). If a job would belong to another uid it refuses
with a 503 `writer.compile_misconfigured` (not retryable, logged as an error)
and queues nothing, instead of leaving a job no worker can claim.

The spool root itself must be writable by uid 1000 before a worker starts, or
the worker cannot create its pool tree. The image creates `/spool` owned by
1000:1000, so a fresh named volume mounted there FIRST by a worker inherits
it; a host should not rely on mount order and should chown the volume once
(a one-shot init container running as root) before starting the workers.

Verified with two real uids: a root submitter and a uid-1000 worker container
started as above, on a spool directory chowned to 1000. With the owner unset
the job was refused (`the public compile workers run as uid 1000 but jobs would
be owned by uid 0`) and nothing was queued; with `1000:1000` the job was handed
over, claimed and compiled (`done/<id>/output.pdf`, state `succeeded`).

The Apptainer recipe `_cli/container_recipes/texlive.def`
(`scitex-writer containers install texlive`) is the same toolchain as a SIF.
The writer test suite runs the worker inside that SIF when the host has no
TeX.

## Shell escape

Shell escape is off at three levels:

- latexmk's `-no-shell-escape`;
- the `shell_escape=f` texmf variable;
- the sandbox's lack of network and privileges.

A worker-level test compiles a document that runs
`\immediate\write18{touch <file>}`, with validation bypassed, and asserts
that the file was not created.
