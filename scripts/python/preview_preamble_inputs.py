"""Capture the same project inputs as the section builder in a child process."""

import json
import sys
from pathlib import Path

from _cjk_text import CjkNotPossible, prepare_cjk
from _engine_macros import inject_engine_macros
from _preview_runtime import MAX_BYTES, MAX_INPUTS, deferred_inputs
from _project_preamble import PreambleUnavailable
from _symbol_text import prepare_symbols
from selected_preview_inputs import Inputs
from tex_snippet2full import document_text, wrap_body_content, wrap_in_project_preamble

from scitex_writer._compile._preview_snapshot import snapshot_location
from scitex_writer._compile._preview_transfer_key import lookup, materialized
from scitex_writer._compile._slot_files import LEFT_OUT, PREAMBLE_SUFFIXES, copy_in
from scitex_writer._compile.content import PROJECT_PREAMBLE_FILES


class NeedsLegacyTransfer(Exception):
    """The worker materializes a linked project file at another path."""


def capture_preamble(workspace, document, body, color, in_slot):
    location = snapshot_location(workspace, in_slot)
    capture_root = workspace.parents[1] if location.parts else workspace

    class WorkerInputs(Inputs):
        def allowed(self, path):
            if not path.is_relative_to(workspace):
                return False
            rel = path.relative_to(workspace)
            if LEFT_OUT.intersection(rel.parts):
                return False
            if path.is_dir():
                return True
            if rel.suffix.lower() not in PREAMBLE_SUFFIXES:
                return False
            resolved = path.resolve()
            if not resolved.is_relative_to(workspace):
                if resolved.is_relative_to(workspace.parents[1]) and workspace.parts[
                    -2:
                ] == (".scitex", "writer"):
                    raise NeedsLegacyTransfer
                return False
            target = resolved.relative_to(workspace)
            return (
                not LEFT_OUT.intersection(target.parts)
                and target.suffix.lower() in PREAMBLE_SUFFIXES
            )

        def read(self, path, *, errors="strict"):
            if not self.allowed(path):
                raise FileNotFoundError(path)
            return super().read(path, errors=errors)

    inputs = (WorkerInputs if in_slot else Inputs)(
        capture_root, max_bytes=MAX_BYTES, max_entries=MAX_INPUTS
    )

    def observe(path, present):
        if in_slot and not path.is_relative_to(workspace):
            return False
        visible = present and (not in_slot or inputs.allowed(path))
        inputs.consider(path, visible)
        return visible

    observe.allow_project_fallback = not in_slot
    try:
        prepared = wrap_in_project_preamble(
            body, color, str(workspace), document, inputs=inputs, observe=observe
        )
    except PreambleUnavailable:
        fallback = []
        for relative in PROJECT_PREAMBLE_FILES:
            try:
                fallback.append(inputs.read(workspace / relative, errors="replace"))
            except FileNotFoundError:
                continue
        prepared = wrap_body_content(body, color, "\n".join(fallback))
    for _ in deferred_inputs(
        prepared, lambda name: inputs.read(workspace / name, errors="replace")
    ):
        pass
    beside = document_text(workspace, document, inputs=inputs)
    try:
        prepared = prepare_cjk(
            inject_engine_macros(prepared),
            workspace,
            beside=beside,
            read_text=inputs.read,
        )
    except CjkNotPossible:
        return inputs
    prepare_symbols(prepared, workspace, read_text=inputs.read)
    return inputs


def main():
    workspace, document, color, route, *stage = sys.argv[1:]
    workspace = Path(workspace)
    target = Path(stage[0]) if stage else None
    in_slot = route == "slot"
    body = json.load(sys.stdin)
    try:
        inputs = capture_preamble(workspace, document, body, color, in_slot)
    except NeedsLegacyTransfer:
        if target is None:
            key = lookup(workspace, PREAMBLE_SUFFIXES)
        else:
            copy_in(workspace, target, PREAMBLE_SUFFIXES)
            key = materialized(target)
    else:
        key = inputs.key()
        if target is not None:
            (target / snapshot_location(workspace, in_slot)).mkdir(parents=True)
            inputs.stage(target)
    print(json.dumps(key))


if __name__ == "__main__":
    main()
