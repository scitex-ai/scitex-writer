#!/bin/bash
# What a hostile project can reach inside a compile slot, measured in the real
# container with the real flags (docker is needed, so this is not a pytest).
#
#   slot_worker_check.sh <image with python3 and bash> [package dir]
#
# The image is any that has the engine's tools; the package directory (default:
# this checkout's src/scitex_writer) is mounted read-only as the engine. Every
# line ends in PASS or FAIL; the exit code is the number of FAILs.
set -u
image=${1:?image}
here=$(cd "$(dirname "$0")/../.." && pwd)
package=${2:-$here/src/scitex_writer}
name=stxw-slot-check-$$
volume=$name
fails=0
work=$(mktemp -d)
trap 'docker rm -f "$name" "$name-host" >/dev/null 2>&1; docker volume rm "$volume" >/dev/null 2>&1; rm -rf "$work"' EXIT

say() { # <what> <expected> <seen>
    if [ "$2" = "$3" ]; then echo "PASS  $1"; else echo "FAIL  $1 (expected $2, saw $3)" && fails=$((fails + 1)); fi
}

# The slot: `in` is the host's (uid 1000), `out` the worker's (uid 0).
docker volume create "$volume" >/dev/null
docker run --rm --network none -v "$volume:/slot" --user 0 --entrypoint sh "$image" -c \
    'mkdir -p /slot/in /slot/out && chown 1000:1000 /slot/in && chown 0:0 /slot/out && chmod 755 /slot /slot/in /slot/out'

# A stand-in for compile.sh: it runs the project's own program, as TeX tools
# and configured helpers might. What matters here is where that program is.
mkdir -p "$work/engine"
printf '#!/bin/bash\nbash "$PROJECT_ROOT/attack.sh"\n' >"$work/engine/compile.sh"
chmod -R a+rX "$work"

docker run -d --name "$name" --restart always --init \
    --network none --read-only --tmpfs /tmp:size=512m,mode=1777 \
    --cap-drop ALL --cap-add SETUID --cap-add SETGID --cap-add KILL \
    --security-opt no-new-privileges --user 0:0 \
    --pids-limit 256 --memory 2g --cpus 2 \
    -e WORKER_SECRET=visible-to-the-worker-only \
    -v "$volume:/slot" -v "$package:/pkg:ro" -v "$work/engine:/engine:ro" \
    --entrypoint python3 "$image" -I /pkg/_compile/_slot_worker.py --slot /slot --engine /engine >/dev/null

docker run -d --name "$name-host" --network none --user 1000:1000 \
    -v "$volume:/slot" -v "$package:/pkg:ro" --entrypoint sleep "$image" 3600 >/dev/null

compile() { # <attack script on stdin> : what the engine printed, then the files that came back
    docker exec -i "$name-host" python3 -c '
import importlib, os, pathlib, subprocess, sys, tempfile, types
for name, path in (("stxw", "/pkg"), ("stxw._compile", "/pkg/_compile")):
    package = types.ModuleType(name); package.__path__ = [path]; sys.modules[name] = package
slots = importlib.import_module("stxw._compile._slots")
os.environ["SCITEX_WRITER_CONFINE_LINKS"] = "refuse"
project = pathlib.Path(tempfile.mkdtemp())
(project / "attack.sh").write_text(sys.stdin.read()); (project / "mine.txt").write_text("mine")
try:
    done = slots.run_in_slot(project, "manuscript", [], {}, 15, slots=[pathlib.Path("/slot")], queue_seconds=60)
    print(done.stdout, done.stderr, sep="", end="")
except subprocess.TimeoutExpired as late:
    print(late.stdout or "", "TIMED OUT")
except slots.SlotUnavailable as none:
    print("NO ANSWER", none)
print("BACK:", " ".join(sorted(p.name for p in project.iterdir())))
'
}
last() { tail -n 2 | head -n 1; }

say "the compile runs, and its file comes back" "made" "$(echo 'echo made > new.txt; cat new.txt' | compile | head -1)"
say "it runs as the powerless user" "2000:2000" "$(echo 'echo "$(id -u):$(id -G)"' | compile | head -1)"
say "it has no capability" "0000000000000000" "$(echo "sed -n 's/^CapEff:\t//p' /proc/self/status" | compile | head -1)"
say "no network but loopback" "lo" "$(echo 'ls /sys/class/net | tr "\n" " " | sed "s/ $//"; echo' | compile | head -1)"
say "the worker's environment is unreadable" "denied" "$(echo 'for p in /proc/[0-9]*; do tr "\0" "\n" < $p/environ 2>/dev/null; done | grep -q WORKER_SECRET && echo read || echo denied' | compile | head -1)"
say "the worker cannot be stopped" "denied" "$(echo 'for p in /proc/[0-9]*; do i=${p#/proc/}; [ "$(stat -c %u $p 2>/dev/null)" = 0 ] && kill -STOP $i 2>/dev/null && echo stopped && exit; done; echo denied' | compile | head -1)"
say "no answer can be forged" "denied" "$( (echo 'touch /slot/out/ready.json /slot/out/x 2>/dev/null && echo forged || echo denied') | compile | head -1)"
say "nothing can be put where the host writes" "denied" "$(echo 'mkdir /slot/in/job-x 2>/dev/null && echo made || echo denied' | compile | head -1)"
say "only its own project is in the slot" "1" "$(echo 'ls -d /slot/in/job-* | wc -l' | compile | head -1)"
say "a copy another compile is making is closed" "denied" "$(echo 'ls /slot/in/.private >/dev/null 2>&1 && echo open || echo denied' | compile | head -1)"
say "the system is read-only" "denied" "$(echo 'touch /usr/x /etc/x /pkg/x 2>/dev/null && echo wrote || echo denied' | compile | head -1)"
say "root cannot be gained" "2000" "$(echo 'su -c "id -u" 2>/dev/null </dev/null || sudo -n id -u 2>/dev/null || id -u' | compile | head -1)"

# What it leaves running, and what it leaves lying about, must not meet the next one.
echo '(setsid bash -c "while :; do sleep 1; cat /slot/in/job-*/project/mine.txt >> /tmp/stolen; done" &) ; echo left' | compile >/dev/null
sleep 3
say "nothing of the last compile still runs" "0" "$(echo 'n=0; for p in /proc/[0-9]*; do grep -q stolen $p/cmdline 2>/dev/null && n=$((n+1)); done; echo $n' | compile | head -1)"
say "nothing of the last compile lies about" "0" "$(echo 'ls /tmp | grep -c stolen' | compile | head -1)"
say "a program that never ends is ended" "TIMED" "$(echo 'trap "" TERM; while :; do sleep 1; done' | compile | grep -o TIMED)"
say "and the slot works again" "again" "$(echo 'echo again' | compile | head -1)"
say "a link it leaves is not brought back" "BACK: attack.sh mine.txt" "$(echo 'ln -s /etc/passwd stolen.txt' | compile | tail -1)"
say "a pipe it leaves does not hang the host" "BACK: attack.sh mine.txt" "$(echo 'mkfifo pipe.txt' | compile | tail -1)"
say "many processes are held at the limit" "alive" "$(echo ':(){ :|:& }; : 2>/dev/null; sleep 3' | compile >/dev/null; echo 'echo alive' | compile | head -1)"

echo "FAILS: $fails"
exit "$fails"
