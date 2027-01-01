"""Two people and an AI in one text: what is measured is printed. Usage: check_two_browsers.py BUILT_PAGE OUT"""
import atexit, json, shutil, statistics, subprocess, sys, time, socket
from pathlib import Path
from playwright.sync_api import sync_playwright
PAGE, OUT = Path(sys.argv[1]), Path(sys.argv[2]); shutil.rmtree(OUT, ignore_errors=True); OUT.mkdir(parents=True)
FILE = OUT / "text.tex"; STATE = OUT / "text.tex.room"
START = "\\section{方法}\n測定は 12 回行い、平均を求めた。\n結果を図 2 に示す。\nWe measured sleep in mice.\n"
FILE.write_text(START, encoding="utf-8")
with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
def serve(): 
    p = subprocess.Popen([sys.executable, "-m", "scitex_writer._together._trial", str(PORT), str(FILE), str(PAGE)], stdout=open(OUT/"server.log","ab"), stderr=subprocess.STDOUT)
    atexit.register(p.kill)  # also when a check fails
    for _ in range(100):
        try: socket.create_connection(("127.0.0.1", PORT), 1).close(); return p
        except OSError: time.sleep(.1)
    raise SystemExit("no server")
TEXT = "() => trial.editor.getValue()"
def same(*pages, has="", wait=8):
    end = time.time() + wait
    while time.time() < end:
        t = [p.evaluate(TEXT) for p in pages]
        if len(set(t)) == 1 and has in t[0]: return True
        time.sleep(.05)
    return False
def at(p, line, col): p.evaluate("([l,c]) => {trial.editor.setPosition({lineNumber:l,column:c}); trial.editor.focus()}", [line, col])
def end(p, line): at(p, line, 999)
def say(what, good, more=""): print("OK  " if good else "FAIL", what, more, flush=True)
def disk(has, wait=5):
    t = time.time() + wait
    while time.time() < t:
        if has in FILE.read_text(encoding="utf-8"): return True
        time.sleep(.05)
    return False
server = serve()
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
    def person(name, width=390, height=560):
        p = b.new_context(viewport={"width": width, "height": height}, device_scale_factor=2, locale="ja-JP").new_page()
        # a line on which nothing arrives while `held` is a list
        p.add_init_script("""window.held = null; window.WebSocket = class extends WebSocket {
          set onmessage(f) { super.onmessage = (e) => (window.held ? held.push(() => f(e)) : f(e)) } }""")
        p.on("pageerror", lambda e: print("PAGE ERROR", name, str(e)[:300]))
        p.goto(f"http://127.0.0.1:{PORT}/?name={name}"); p.wait_for_function("() => window.trial && trial.editor.getValue().includes('section')"); return p
    A, B = person("A さん"), person("B さん")
    say("both see the file", same(A, B) and A.evaluate(TEXT) == START)
    # 1 delay, letter by letter
    for p in (A, B): p.evaluate("() => {window.seen=[]; trial.editor.onDidChangeModelContent(e => seen.push([performance.timeOrigin+performance.now(), e.changes[0].text]))}")
    end(A, 2); A.keyboard.type("abcdefghijklmnopqrstuvwxyz" * 4, delay=60)
    same(A, B, has="xyz" ); time.sleep(.3)
    a, c = A.evaluate("() => seen"), B.evaluate("() => seen")
    d = sorted(y[0] - x[0] for x, y in zip(a, c))
    say("each letter arrives by itself", len(a) == len(c) == 104, f"{len(a)} typed, {len(c)} arrived")
    print(f"     delay, letter by letter, ms: middle {statistics.median(d):.1f}, 95 % below {d[int(len(d)*.95)]:.1f}, worst {d[-1]:.1f}")
    # 2 both type at once, in the same line
    import threading
    at(A, 4, 1); end(B, 4)
    A.evaluate("""() => new Promise(r => {let n=0; const t=setInterval(() => {trial.editor.trigger('k','type',{text:'A'}); if(++n==40){clearInterval(t)}},25); r()})""")
    B.evaluate("""() => new Promise(r => {let n=0; const t=setInterval(() => {trial.editor.trigger('k','type',{text:'B'}); if(++n==40){clearInterval(t)}},25); r()})""")
    time.sleep(2); ok = same(A, B); t = A.evaluate(TEXT).splitlines()[3]
    say("both type in one line at the same time, all is there", ok and t == "A"*40 + "We measured sleep in mice." + "B"*40, t if not ok else "")
    # 3 cursors
    end(A, 2); end(B, 3); time.sleep(.5)
    def labels(p): return p.evaluate("() => [...document.querySelectorAll('.yRemoteSelectionHead')].map(e => getComputedStyle(e,'::after').content)")
    say("each sees the cursor of the other with the name", labels(A) == ['"B さん"'] and labels(B) == ['"A さん"'], f"{labels(A)} {labels(B)}")
    A.screenshot(path=OUT/"a.png"); B.screenshot(path=OUT/"b.png")
    # 4 Japanese input: A composes, B types before that place in the same line
    ime = A.context.new_cdp_session(A)
    def compose(other_types):
        end(A, 3); at(B, 3, 1)
        for w in ("k", "か", "かn", "かん", "かんj", "かんじ"):
            ime.send("Input.imeSetComposition", {"text": w, "selectionStart": len(w), "selectionEnd": len(w)}); time.sleep(.08)
            if other_types: B.keyboard.type("x"); time.sleep(.12)
        ime.send("Input.insertText", {"text": "漢字"}); time.sleep(.8)
        same(A, B); return A.evaluate(TEXT).splitlines()[2]
    t = compose(False); say("Japanese input alone", t == "結果を図 2 に示す。漢字", t)
    t = compose(True); say("Japanese input while the other types in the same line", t == "xxxxxx結果を図 2 に示す。漢字漢字", t)
    # 5 the file: saved, and changed from outside while both have it open
    say("the file on disk has it all", disk("漢字") and FILE.read_text(encoding="utf-8") == A.evaluate(TEXT))
    old = FILE.read_text(encoding="utf-8"); FILE.write_text(old.replace("平均を求めた", "中央値を求めた") + "An agent added this.\n", encoding="utf-8")
    say("an edit from outside arrives in both", same(A, B, has="中央値") and "An agent added this." in A.evaluate(TEXT))
    at(A, 1, 1); 
    A.evaluate("() => {let n=0; window.t=setInterval(() => {trial.editor.trigger('k','type',{text:'%'}); if(++n==60) clearInterval(t)},20)}")
    time.sleep(.3); old = FILE.read_text(encoding="utf-8"); FILE.write_text(old.replace("12 回", "24 回"), encoding="utf-8"); time.sleep(3)
    t = A.evaluate(TEXT); say("an edit from outside while A types: both kept", same(A, B) and "24 回" in t and t.startswith("%"*60) and disk("24 回"), repr(t[:90]))
    # 6 the server goes away and comes back; A goes on writing meanwhile
    server.kill(); server.wait(); end(A, 1); A.keyboard.type(" offline"); end(B, 3); B.keyboard.type(" auch"); time.sleep(.3); server = serve()
    ok = same(A, B, has=" offline", wait=15); time.sleep(1); t = A.evaluate(TEXT)
    say("server restart: what both wrote meanwhile is kept, once", ok and t.count(" offline") == t.count(" auch") == t.count("An agent added") == 1, f"{len(t)} characters, section x{t.count('section')}")
    # 7 the state of the room is lost while both pages are open: nothing twice, nothing lost
    server.kill(); server.wait(); STATE.unlink(); end(A, 1); A.keyboard.type(" only here"); time.sleep(.3); server = serve()
    A.locator("#aside").wait_for(timeout=20000); time.sleep(1)
    kept, t = A.locator("#aside pre").text_content(), B.evaluate(TEXT)
    say("a new room: nothing stands twice", t.count("section{") == 1 and "only here" not in t, f"section x{t.count('section{')}")
    say("a new room: the own text is shown beside, B is not asked", "only here" in kept and B.locator("#aside").is_hidden())
    A.screenshot(path=OUT/"choice.png"); A.locator("[data-choice=mine]").click()
    say("the own text chosen: both have it, once", same(A, B, has="only here") and A.evaluate(TEXT).count("section{") == 1)
    # 8 an AI writes in the same text, with a cursor, while A types above
    say("the file has it before the AI comes", disk("only here"))
    ai = subprocess.Popen([sys.executable, "-m", "scitex_writer._together._ai", f"ws://127.0.0.1:{PORT}/write?name=AI", "in mice.", " It rose by 12 %. AI が書きました。"], stdout=open(OUT/"ai.log", "wb"), stderr=subprocess.STDOUT)
    B.wait_for_function("() => trial.editor.getValue().includes(' It rose')", timeout=20000); at(A, 1, 1); A.keyboard.type("zz", delay=100)
    say("the AI has a cursor with its name", sorted(labels(A)) == sorted(['"AI"', '"B さん"']) and sorted(labels(B)) == sorted(['"AI"', '"A さん"']), f"{labels(A)} {labels(B)}"); B.screenshot(path=OUT/"ai.png")
    say("the text of the AI is there whole", same(A, B, has="in mice. It rose by 12 %. AI が書きました。", wait=15) and A.evaluate(TEXT).startswith("zz"))
    # 8b the cursors of agents can be hidden, by each person for the own screen
    HEADS = "() => [...document.querySelectorAll('.yRemoteSelectionHead')].filter(e => getComputedStyle(e).display !== 'none').length"
    say("both cursors are there before", A.evaluate(HEADS) == 2, str(A.evaluate(HEADS)))
    A.locator("#agents").click(); time.sleep(.3)
    say("hidden: the agent's cursor only", A.evaluate(HEADS) == 1 and B.evaluate(HEADS) == 2, f"{A.evaluate(HEADS)} {B.evaluate(HEADS)}")
    say("hidden: the agent is still named above", "AI" in A.locator("#who").inner_text(), A.locator("#who").inner_text().replace("\n", " ")); A.screenshot(path=OUT/"hidden.png")
    say("the button says what it does now", A.locator("#agents").inner_text() == "AI のカーソルを出す", A.locator("#agents").inner_text())
    A.reload(); A.wait_for_function("() => document.querySelectorAll('.yRemoteSelectionHead').length === 2", timeout=15000); time.sleep(.3)
    say("who opens it sees the cursors of those who were here before", True)
    say("hidden stays hidden after opening again", A.evaluate(HEADS) == 1, str(A.evaluate(HEADS)))
    A.locator("#agents").click(); time.sleep(.3); say("shown again", A.evaluate(HEADS) == 2, str(A.evaluate(HEADS)))
    ai.kill(); ai.wait(); time.sleep(1); say("no agent here: no button", A.locator("#agents").is_hidden()); say("the AI gone: its cursor too", '"AI"' not in labels(A) + labels(B))
    # 9 rights that change while somebody writes
    rights = FILE.with_name(FILE.name + ".rights")
    ONLY_READS = "() => trial.editor.getOption(trial.monaco.editor.EditorOption.readOnly)"
    lost = 0
    for turn in range(4):
        rights.write_text(json.dumps({"A さん": "write", "B さん": "write"}))
        B.wait_for_function(f"() => !({ONLY_READS})()", timeout=12000); end(B, 1)
        B.evaluate("""() => { window.typed = 0; const t = setInterval(() => {
          if (trial.editor.getOption(trial.monaco.editor.EditorOption.readOnly)) return clearInterval(t);
          for (let n = 0; n < 15; n++) { trial.editor.trigger('keyboard', 'type', { text: 'q' }); typed++ } }, 400) }""")
        before = A.evaluate(TEXT).count("q"); time.sleep(.5)
        rights.write_text(json.dumps({"A さん": "write", "B さん": "read"}))
        B.wait_for_function(ONLY_READS, timeout=12000); time.sleep(1)
        arrived, typed = A.evaluate(TEXT).count("q"), B.evaluate("() => typed")
        shown = B.locator("#aside").is_visible()
        kept = B.locator("#aside pre").text_content().count("q") if shown else B.evaluate(TEXT).count("q")
        lost += not (same(A, B) and kept >= arrived and (shown or kept == arrived))
        if shown: B.locator("[data-choice=theirs]").click()
    say("the right to write is taken while B types: no letter lost without a word", lost == 0, f"{turn + 1} times tried")
    # what B types before the news of the lost right arrives is refused
    rights.write_text(json.dumps({"A さん": "write", "B さん": "write"})); B.wait_for_function(f"() => !({ONLY_READS})()", timeout=12000)
    B.evaluate("() => { held = [] }"); rights.write_text(json.dumps({"A さん": "write", "B さん": "read"})); time.sleep(11)
    end(B, 1); B.keyboard.type("ZZZZZ"); time.sleep(1); B.evaluate("() => { const all = held; held = null; all.forEach((f) => f()) }")
    B.locator("#aside").wait_for(timeout=8000); time.sleep(.5); B.screenshot(path=OUT/"only-read.png"); kept = B.locator("#aside pre").text_content()
    say("a refused letter: the own text is shown beside, to copy", "ZZZZZ" in kept and "ZZZZZ" not in A.evaluate(TEXT) + B.evaluate(TEXT))
    B.locator("[data-choice=theirs]").click()
    at(B, 1, 1); B.keyboard.type("no"); time.sleep(.5)
    WHO = "() => [...document.querySelectorAll('#who b')].map(b => b.textContent).sort()"
    say("B only reads, and still sees who is here", B.evaluate(WHO) == ["A さん", "B さん"] and A.evaluate(WHO) == ["A さん", "B さん"], f"{B.evaluate(WHO)} {A.evaluate(WHO)}")
    say("B only reads now, and goes on seeing what A writes", (at(A, 1, 1), A.keyboard.type("yes"), same(A, B, has="yes"))[2] and not B.evaluate(TEXT).startswith("no"))
    rights.write_text(json.dumps({"A さん": "write"})); B.locator("#ended").wait_for(timeout=12000)
    say("B may not see the paper any more: ended, the text on the screen stays", len(B.evaluate(TEXT)) > 50, B.locator("#ended").text_content()); B.screenshot(path=OUT/"ended.png")
    say("an ended page names nobody as present", B.evaluate(WHO) == [], str(B.evaluate(WHO)))
    had = B.evaluate(TEXT); at(A, 1, 1); A.keyboard.type("later "); time.sleep(1)
    say("nothing new reaches B", B.evaluate(TEXT) == had and labels(A) == [])
    # 10 somebody's browser dies
    B.context.close(); time.sleep(1); say("who has gone has no cursor any more", labels(A) == [], str(labels(A)))
    b.close()
server.terminate()
