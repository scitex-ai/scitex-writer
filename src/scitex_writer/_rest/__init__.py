#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_rest/__init__.py

"""The writer REST API and MCP tools, declared once (scitex-sdk ``ApiPlugin``).

Published under the ``scitex.apis`` entry point as ``writer``; any SciTeX host
serves it at ``/api/v1/writer/`` through ``scitex_sdk.app.api_serve``.

=====================  =========================================  ============
operation              REST                                       answer
=====================  =========================================  ============
writer.compiles.create POST /api/v1/writer/compiles               202 {job}
writer.jobs.get        GET  /api/v1/writer/jobs/{job_id}          200 Job
writer.compiles.get    GET  /api/v1/writer/compiles/{compile_id}  200 PDF+log
writer.articles.create POST /api/v1/writer/articles               202 {job}
=====================  =========================================  ============

``writer.articles.create`` takes an article bundle (``scitex-writer.
article-bundle/v1``) and a layout profile (``profile``: a built-in name, or
``profile_spec``: an inline profile), builds the XeLaTeX source in-process
and queues it like a compile (:mod:`._articles`).

A compile is a Job executed OUT OF PROCESS by a sandboxed worker pool
(:mod:`._pool`, ``scitex-writer api serve-compiles``); the web process only
validates and spools. Outputs are ephemeral (deleted 24 h after the compile
finished), and a compile id is the id of the job that produced it.
"""

from __future__ import annotations

from scitex_sdk.app.api_ops import ApiOperation, build_plugin
from scitex_sdk.app.api_plugin import ApiError, ApiField, ApiSchema

JOB_FIELDS = (
    ApiField("id"),
    ApiField("state", enum=("queued", "running", "succeeded", "failed", "canceled")),
    ApiField("percent", "number", False),
    ApiField("message", "string", False),
    ApiField(
        "result",
        "object",
        False,
        "On success: compile_id, pages, pdf_bytes, expires_at",
    ),
    ApiField("error", "object", False, "On failure: a problem (RFC 9457)"),
    ApiField("created_at"),
    ApiField("updated_at"),
    ApiField("priority_class", enum=("paid", "member", "public")),
    ApiField("queued_seconds", "integer"),
    ApiField("queue_position", "integer", False, "While queued"),
    ApiField("links", "object"),
)
JOB = ApiSchema("Job", JOB_FIELDS)
COMPILE = ApiSchema(
    "Compile",
    (
        ApiField("id"),
        ApiField("state"),
        ApiField("pages", "integer", False),
        ApiField("pdf_bytes", "integer", False),
        ApiField("pdf_base64", "string", False, "The PDF, on success"),
        ApiField("log_tail", "string", False, "Last 4 KiB of the TeX log"),
        ApiField("expires_at", "string", False),
        ApiField("error", "object", False),
    ),
)

INVALID = ApiError(
    "writer.invalid_bundle", 400, "A path, extension or field is invalid"
)
TOO_LARGE = ApiError("writer.bundle_too_large", 413, "Too many files or bytes")
FORBIDDEN = ApiError(
    "writer.forbidden_primitive", 422, "A source runs programs or opens pipes"
)
UNAVAILABLE = ApiError(
    "writer.compile_unavailable",
    503,
    "No compile worker, or compiling is turned off; retry after Retry-After",
)
QUEUE_FULL = ApiError("writer.queue_full", 503, "The compile queue is full")
LIMITS = ApiError("writer.limits_exceeded", 422, "Job error: a page or size limit")
TIME = ApiError(
    "writer.time_limit_reached",
    422,
    "Job error: the compile was stopped at its time limit (`limit`: wall or CPU)",
)
FAILED = ApiError("writer.compile_failed", 422, "Job error: TeX did not produce a PDF")
INTERNAL = ApiError("writer.internal_error", 500, "Job error: the worker failed")
PENDING = ApiError("writer.compile_pending", 409, "The compile has not finished")

#: The same Job, named apart: the SDK keys response schemas by name per route.
ARTICLE_JOB = ApiSchema("ArticleJob", JOB_FIELDS)

OPERATIONS = (
    ApiOperation(
        "writer",
        "compiles",
        "create",
        "scitex_writer._rest._handlers:create_compile",
        summary=(
            "Compile an uploaded LaTeX source bundle to PDF (background job; "
            "sandboxed, no shell escape)"
        ),
        params=(
            ApiField(
                "files",
                "array",
                True,
                "Source files: [{path, content_base64}]; relative POSIX paths",
            ),
            ApiField("main", "string", True, "Path of the main .tex file in files"),
        ),
        response=JOB,
        errors=(
            INVALID,
            TOO_LARGE,
            FORBIDDEN,
            UNAVAILABLE,
            QUEUE_FULL,
            LIMITS,
            TIME,
            FAILED,
        ),
        compute_cost="heavy",
        exposure="public_eligible",
    ),
    ApiOperation(
        "writer",
        "jobs",
        "get",
        "scitex_writer._rest._handlers:get_job",
        summary="Progress and result of a compile job",
        errors=(LIMITS, TIME, FAILED, INTERNAL, UNAVAILABLE),
        exposure="public_eligible",
    ),
    ApiOperation(
        "writer",
        "compiles",
        "get",
        "scitex_writer._rest._handlers:get_compile",
        summary="A finished compile: the PDF (on success) and the TeX log tail",
        response=COMPILE,
        errors=(PENDING,),
        exposure="public_eligible",
    ),
    ApiOperation(
        "writer",
        "articles",
        "create",
        "scitex_writer._rest._articles:create_article",
        summary=(
            "Typeset an article bundle in a layout profile to PDF (background "
            "job; same sandboxed pool and results as compiles)"
        ),
        params=(
            ApiField(
                "bundle",
                "object",
                True,
                "Article bundle, scitex-writer.article-bundle/v1",
            ),
            ApiField(
                "files",
                "array",
                False,
                "Figure files the bundle names: [{path, content_base64}]",
            ),
            ApiField(
                "profile",
                "string",
                False,
                "Built-in layout profile (paper, magazine); default: the "
                "bundle's profile, else paper",
            ),
            ApiField(
                "profile_spec",
                "object",
                False,
                "Inline layout profile (scitex-writer.layout-profile/v1); may "
                "extend a built-in. Overrides profile",
            ),
        ),
        response=ARTICLE_JOB,
        errors=(
            INVALID,
            TOO_LARGE,
            FORBIDDEN,
            UNAVAILABLE,
            QUEUE_FULL,
            LIMITS,
            TIME,
            FAILED,
        ),
        compute_cost="heavy",
        exposure="public_eligible",
    ),
)

PLUGIN = build_plugin("writer", "SciTeX Writer API", "1", OPERATIONS)


def register_mcp(mcp) -> list:
    """Register every operation as an MCP tool (``writer_<resource>_<verb>``)."""
    from scitex_sdk.app.api_mcp import register_fastmcp

    return register_fastmcp(mcp, PLUGIN)


__all__ = ["OPERATIONS", "PLUGIN", "register_mcp"]

# EOF
