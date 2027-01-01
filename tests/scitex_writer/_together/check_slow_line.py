"""Two people and an AI over a slow line, then a 1 MB text: what is measured is printed.

Usage: check_slow_line.py BUILT_PAGE OUT

The slow line is a small relay in between that holds every piece back; the
order stays. It has no lost pieces and no narrow width, so it is only the delay
of a real line.
"""

import asyncio
import shutil
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

TEXT = "() => trial.editor.getValue()"
START = "\\section{方法}\n測定は 12 回行い、\n結果を図 2 に示す。\n"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def relay(port: int, to: int, one_way_s: float) -> None:
    """Pass everything on to ``to``, ``one_way_s`` later."""

    async def later(reader, writer):
        loop, waiting = asyncio.get_running_loop(), asyncio.Queue()

        async def pass_on():
            while True:
                due, piece = await waiting.get()
                await asyncio.sleep(max(0, due - loop.time()))
                if not piece:
                    return writer.close()
                writer.write(piece)

        task = asyncio.create_task(pass_on())
        while piece := await reader.read(65536):
            waiting.put_nowait((loop.time() + one_way_s, piece))
        waiting.put_nowait((loop.time() + one_way_s, b""))
        await task

    async def meet(reader, writer):
        there = await asyncio.open_connection("127.0.0.1", to)
        await asyncio.gather(
            later(reader, there[1]), later(there[0], writer), return_exceptions=True
        )

    async def serve():
        server = await asyncio.start_server(meet, "127.0.0.1", port)
        await server.serve_forever()

    threading.Thread(target=lambda: asyncio.run(serve()), daemon=True).start()


def serve(page: Path, file: Path, out: Path):
    port = free_port()
    command = [sys.executable, "-m", "scitex_writer._together._trial"]
    process = subprocess.Popen(
        [*command, str(port), str(file), str(page)],
        stdout=(out / "slow-server.log").open("ab"),
        stderr=subprocess.STDOUT,
    )
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return process, port
        except OSError:
            time.sleep(0.1)
    raise SystemExit("no server")


def person(browser, port, name, height=250):
    page = browser.new_context(
        viewport={"width": 390, "height": height}, device_scale_factor=2, locale="ja-JP"
    ).new_page()
    page.set_default_timeout(60_000)
    page.goto(f"http://127.0.0.1:{port}/?name={name}")
    page.wait_for_function(
        "() => window.trial && trial.editor.getValue().includes('section')"
    )
    return page


def cursor(page, line, column=999):
    page.evaluate(
        "([l, c]) => { trial.editor.setPosition({lineNumber: l, column: c});"
        " trial.editor.focus() }",
        [line, column],
    )


def same(*pages, wait=30) -> bool:
    end = time.time() + wait
    while time.time() < end:
        if len({page.evaluate(TEXT) for page in pages}) == 1:
            return True
        time.sleep(0.1)
    return False


def delay(a, b, letters: str) -> str:
    """Milliseconds from a letter on one screen to the same letter on the other."""
    listen = """() => { window.seen = []; window.listener?.dispose();
      window.listener = trial.editor.onDidChangeModelContent(
        () => seen.push(performance.timeOrigin + performance.now())) }"""
    for page in (a, b):
        page.evaluate(listen)
    a.keyboard.type(letters, delay=60)
    same(a, b)
    time.sleep(1)
    sent, arrived = a.evaluate("() => seen"), b.evaluate("() => seen")
    if len(sent) != len(arrived):
        return f"{len(sent)} typed, {len(arrived)} changes arrived: not comparable"
    took = sorted(y - x for x, y in zip(sent, arrived))
    p95 = took[int(len(took) * 0.95)]
    return f"middle {statistics.median(took):.0f} ms, 95 % below {p95:.0f}, worst {took[-1]:.0f}"


def main() -> None:
    page, out = Path(sys.argv[1]), Path(sys.argv[2])
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    file = out / "demo.tex"
    file.write_text(START, encoding="utf-8")
    server, port = serve(page, file, out)
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(args=["--no-sandbox"])
        for one_way in (0.025, 0.1):
            slow = free_port()
            relay(slow, port, one_way)
            time.sleep(0.5)
            a, b = person(browser, slow, "A さん"), person(browser, slow, "B さん")
            cursor(a, 1)
            print(
                f"line of {one_way * 1000:.0f} ms each way:",
                delay(a, b, "abcdefghij" * 5),
            )
            cursor(a, 2)
            cursor(b, 3)
            a.evaluate(
                "() => { let n = 0; const t = setInterval(() => { trial.editor.trigger('k', 'type', {text: 'A'}); if (++n == 40) clearInterval(t) }, 40) }"
            )
            b.evaluate(
                "() => { let n = 0; const t = setInterval(() => { trial.editor.trigger('k', 'type', {text: 'B'}); if (++n == 40) clearInterval(t) }, 40) }"
            )
            time.sleep(4)
            text = a.evaluate(TEXT) if same(a, b) else ""
            good = "A" * 40 in text and "B" * 40 in text
            print("OK  " if good else "FAIL", "both write at once over this line")
            a.context.close()
            b.context.close()
        server.terminate()
        server.wait()

        # The picture: two people and an AI in a clean text.
        file = out / "picture.tex"
        file.write_text(START, encoding="utf-8")
        server, port = serve(page, file, out)
        a, b = (
            person(browser, port, "A さん", 330),
            person(browser, port, "B さん", 330),
        )
        cursor(a, 2)
        a.keyboard.type("平均を求めた。")
        cursor(b, 3)
        b.keyboard.type("誤差は小さい。\n")
        same(a, b)
        address = f"ws://127.0.0.1:{port}/write?name=AI"
        ai = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "scitex_writer._together._ai",
                address,
                "誤差は小さい。\n",
                "回数は表 1 にまとめた。",
            ]
        )
        cursor(b, 3)
        a.wait_for_function("() => trial.editor.getValue().includes('まとめた。')")
        time.sleep(1)
        a.screenshot(path=out / "three.png")
        ai.kill()
        server.terminate()
        server.wait()

        # One megabyte.
        file = out / "big.tex"
        line = "We measured sleep in mice and wrote it down again and again.\n"
        file.write_text(
            "\\section{Big}\n" + line * (1_000_000 // len(line)), encoding="utf-8"
        )
        server, port = serve(page, file, out)
        began = time.time()
        a = person(browser, port, "A さん")
        print(f"1 MB: open after {time.time() - began:.1f} s")
        b = person(browser, port, "B さん")
        cursor(a, 8000)
        print("1 MB:", delay(a, b, "abcdefghij" * 5))
        time.sleep(1)
        saved = file.read_text(encoding="utf-8") == a.evaluate(TEXT) == b.evaluate(TEXT)
        print("OK  " if saved else "FAIL", "1 MB: both and the file are the same")
        size = (out / "big.tex.room").stat().st_size
        print(f"1 MB: the kept state of the room is {size / 1e6:.2f} MB")
        browser.close()
    server.terminate()


if __name__ == "__main__":
    main()
