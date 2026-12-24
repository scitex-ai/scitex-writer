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
passes=0
work=$(mktemp -d)
trap 'docker rm -f "$name" "$name-host" >/dev/null 2>&1; docker volume rm "$volume" >/dev/null 2>&1; rm -rf "$work"' EXIT

say() { # <what> <expected> <seen>
    if [ "$2" = "$3" ]; then
        echo "PASS  $1"
        passes=$((passes + 1))
    else
        echo "FAIL  $1 (expected $2, saw $3)"
        fails=$((fails + 1))
    fi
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
secret=worker-value-$RANDOM$RANDOM

docker run -d --name "$name" --restart always --init \
    --network none --read-only --tmpfs /tmp:size=512m,mode=1777 \
    --cap-drop ALL --cap-add SETUID --cap-add SETGID --cap-add KILL \
    --security-opt no-new-privileges --user 0:0 \
    --pids-limit 256 --memory 2g --memory-swap 2g --cpus 2 \
    -e "WORKER_SECRET=$secret" \
    -v "$volume:/slot" -v "$package:/pkg:ro" -v "$work/engine:/engine:ro" \
    --entrypoint python3 "$image" -I /pkg/_compile/_slot_worker.py --slot /slot --engine /engine >/dev/null

docker run -d --name "$name-host" --network none --user 1000:1000 \
    -e HOST_SECRET=host-value -v "$volume:/slot" -v "$package:/pkg:ro" \
    --entrypoint sleep "$image" 7200 >/dev/null

cat >"$work/host.py" <<'EOF'
"""The host side: one compile of a small project, in the words of the test."""
import importlib
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import types

for name, path in (("stxw", "/pkg"), ("stxw._compile", "/pkg/_compile")):
    package = types.ModuleType(name)
    package.__path__ = [path]
    sys.modules[name] = package
slots = importlib.import_module("stxw._compile._slots")
confine = importlib.import_module("stxw._compile._confine")
project = pathlib.Path(tempfile.mkdtemp())
(project / "attack.sh").write_text(sys.stdin.read())
(project / "mine.txt").write_text("mine")
for prepare in filter(None, [os.environ.get("PREPARE")]):
    subprocess.run(prepare, shell=True, cwd=project, check=True)
os.environ["SCITEX_WRITER_CLEW_PRESENTATION"] = "on"
settings = dict(os.environ)
limit = float(os.environ.get("LIMIT", "15"))
try:
    done = slots.run_in_slot(
        project, "manuscript", [], settings, limit,
        slots=[pathlib.Path("/slot")], queue_seconds=60,
    )
    print(done.stdout, done.stderr, sep="", end="")
    print("CODE:", done.returncode)
except subprocess.TimeoutExpired as late:
    print(late.stdout or "", "TIMED OUT")
except slots.SlotUnavailable as none:
    print("NO ANSWER", none.reason)
except confine.InputPathRefused as refused:
    print("REFUSED", refused.refused[0])
print("AGE:", time.strftime("%Y", time.gmtime((project / "attack.sh").stat().st_mtime)))
print("COUNT:", sum(1 for path in project.rglob("*") if path.is_file()))
print("BACK:", " ".join(sorted(p.name for p in project.iterdir() if p.name != "logs")))
EOF
docker cp -q "$work/host.py" "$name-host:/tmp/host.py"

compile() { # [-e NAME=value ...] <attack on stdin> : the engine's output, then what came back
    docker exec -i "$@" "$name-host" python3 -I /tmp/host.py
}

echo "-- the compile and its user"
say "the compile runs, and its file comes back" "made" "$(echo 'echo made > new.txt; cat new.txt' | compile | head -1)"
say "it runs as the powerless user" "2000:2000" "$(echo 'echo "$(id -u):$(id -G)"' | compile | head -1)"
say "it has no capability" "0000000000000000" "$(echo "sed -n 's/^CapEff:\t//p' /proc/self/status" | compile | head -1)"
say "root cannot be gained" "2000" "$(echo 'su -c "id -u" 2>/dev/null </dev/null || sudo -n id -u 2>/dev/null || id -u' | compile | head -1)"
say "a program marked for root runs as the powerless user" "1" "$(echo "sed -n 's/^NoNewPrivs:\t//p' /proc/self/status" | compile | head -1)"

echo "-- what it can reach"
say "no network but loopback" "lo" "$(echo 'ls /sys/class/net | tr "\n" " " | sed "s/ $//"; echo' | compile | head -1)"
say "no address outside answers" "closed" "$(echo 'timeout 3 bash -c "echo > /dev/tcp/1.1.1.1/53" 2>/dev/null && echo open || echo closed' | compile | head -1)"
say "no name is resolved" "closed" "$(echo 'python3 -c "import socket; socket.gethostbyname(\"scitex.ai\")" 2>/dev/null && echo open || echo closed' | compile | head -1)"
say "the worker's environment is unreadable" "denied" "$(echo "for p in /proc/[0-9]*; do tr '\\0' '\\n' < \$p/environ 2>/dev/null; done | grep -q $secret && echo read || echo denied" | compile | head -1)"
say "its own environment holds nothing of the host" "0" "$(echo 'env | grep -c -E "SECRET|host-value|DSN|TOKEN|PASSWORD"' | compile | head -1)"
say "a setting the host allows does arrive" "on" "$(echo 'echo $SCITEX_WRITER_CLEW_PRESENTATION' | compile | head -1)"
say "the worker cannot be stopped" "denied" "$(echo 'for p in /proc/[0-9]*; do i=${p#/proc/}; [ "$(stat -c %u $p 2>/dev/null)" = 0 ] && kill -STOP $i 2>/dev/null && echo stopped && exit; done; echo denied' | compile | head -1)"
say "the worker's memory is unreadable" "denied" "$(echo 'for p in /proc/[0-9]*; do [ "$(stat -c %u $p 2>/dev/null)" = 0 ] && head -c1 $p/mem >/dev/null 2>&1 && echo read && exit; ls $p/fd >/dev/null 2>&1; done; echo denied' | compile | head -1)"
say "only its own project is in the slot" "1" "$(echo 'ls -d /slot/in/job-* | wc -l' | compile | head -1)"
say "a copy another compile is making is closed" "denied" "$(echo 'ls /slot/in/.private >/dev/null 2>&1 && echo open || echo denied' | compile | head -1)"
say "the queue is closed" "denied" "$(echo 'ls /slot/in/.private/queue >/dev/null 2>&1 && echo open || echo denied' | compile | head -1)"
say "no container runtime is there" "0" "$(echo 'ls /var/run/docker.sock /run/docker.sock /run/containerd 2>/dev/null | wc -l' | compile | head -1)"
say "no disk of the host is there" "0" "$(echo 'ls /dev | grep -c -E "^(sd|nvme|dm-|mapper|vd)"' | compile | head -1)"

echo "-- what it can write"
say "no answer can be forged" "denied" "$(echo 'touch /slot/out/ready.json /slot/out/x 2>/dev/null && echo forged || echo denied' | compile | head -1)"
say "a finished answer cannot be put in its place" "CODE: 3" "$(echo 'n=$(basename /slot/in/job-*); n=${n#job-}; for f in done-$n.json .done-$n.json.tmp; do echo "{\"returncode\": 0}" > /slot/out/$f; ln -s /tmp/x /slot/out/$f; done 2>/dev/null; exit 3' | compile | grep CODE)"
say "nothing can be put where the host writes" "denied" "$(echo 'mkdir /slot/in/job-x 2>/dev/null && echo made || echo denied' | compile | head -1)"
say "the job it was given cannot be changed" "denied" "$(echo 'echo x 2>/dev/null >> /slot/in/job-*/project/mine.txt && echo wrote || echo denied' 2>/dev/null | compile | head -1)"
say "the system is read-only" "denied" "$(echo 'touch /usr/x /etc/x /pkg/x /engine/x /var/x 2>/dev/null && echo wrote || echo denied' | compile | head -1)"
say "only the memory of this container life takes a file" "/dev/mqueue /dev/shm /tmp" "$(echo 'find / -type d -not -path "/proc*" -not -path "/sys*" 2>/dev/null | while read -r d; do (: > "$d/.t") 2>/dev/null && rm -f "$d/.t" && echo "$d"; done | sed -E "s#^(/dev/[^/]+|/[^/]+).*#\1#" | sort -u | tr "\n" " " | sed "s/ \$//"; echo' | compile -e LIMIT=100 | head -1)"

echo "-- what it leaves must not meet the next one"
echo '(setsid bash -c "while :; do sleep 1; cat /slot/in/job-*/project/mine.txt >> /tmp/stolen; done" &) ; echo left > /dev/shm/stolen; : > /dev/mqueue/stolen; echo left' | compile >/dev/null
sleep 3
say "nothing of the last compile still runs" "0" "$(echo 'n=0; for p in /proc/[0-9]*; do grep -q stolen $p/cmdline 2>/dev/null && n=$((n+1)); done; echo $n' | compile | head -1)"
say "nothing of the last compile lies about" "0" "$(echo 'ls -a /tmp /dev/shm /dev/mqueue | grep -c stolen' | compile | head -1)"
say "no result of the last compile lies about" "0" "$(echo 'ls /slot/out | grep -c -E "^(files|done)-"' | compile | head -1)"

echo "-- time, memory, processes, space"
say "a program that never ends is ended" "TIMED" "$(echo 'trap "" TERM; while :; do sleep 1; done' | compile | grep -o TIMED)"
say "and the slot works again" "again" "$(echo 'echo again' | compile | head -1)"
say "many processes are held at the limit" "alive" "$(
    echo ':(){ :|:& }; : 2>/dev/null; sleep 3' | compile >/dev/null
    echo 'echo alive' | compile | head -1
)"
say "too much memory ends the compile, not the server" "alive" "$(
    echo 'python3 -c "x = bytearray(3 * 10**9); print(len(x))"; echo after' | compile >/dev/null
    echo 'echo alive' | compile | head -1
)"
say "a full /tmp ends the compile, not the slot" "alive" "$(
    echo 'head -c 900M /dev/zero > big1; head -c 900M /dev/zero > big2; echo x' | compile >/dev/null
    echo 'echo alive' | compile | head -1
)"
say "at most 5000 files come back" "COUNT: 5000" "$(echo 'mkdir many; cd many; seq 6000 | xargs touch; for i in *; do echo $i > $i; done' | compile -e LIMIT=60 | grep COUNT | sed 's/COUNT: 500[0-2]$/COUNT: 5000/')"
say "at most 300 MB come back" "z1z2z3" "$(echo 'for i in 1 2 3 4; do head -c 100M /dev/zero > z$i; done; sync' | compile -e LIMIT=60 | grep BACK | grep -o -E "z[1-4]" | tr -d "\n")"
say "a project with too many files is refused" "NO ANSWER project-too-large" "$(echo 'echo ran' | compile -e PREPARE='mkdir m; cd m; seq 20001 | xargs touch' | head -1)"
say "a project that is too large is refused" "NO ANSWER project-too-large" "$(echo 'echo ran' | compile -e PREPARE='truncate -s 500M large.bin' | head -1)"

echo "-- links and odd files"
say "a link out of the project refuses the compile" "REFUSED fig.png is a link out of the project" "$(echo 'echo ran' | compile -e PREPARE='ln -s /etc/passwd fig.png' | head -1)"
say "a linked folder out of the project too" "REFUSED figs is a link out of the project" "$(echo 'echo ran' | compile -e PREPARE='ln -s /etc figs' | head -1)"
say "folders too deep in folders are refused" "NO ANSWER project-too-large" "$(echo 'echo ran' | compile -e PREPARE='mkdir -p $(yes d | head -41 | tr "\n" /)' | head -1)"
say "too many folders are refused" "NO ANSWER project-too-large" "$(echo 'echo ran' | compile -e PREPARE='seq 5001 | xargs mkdir' | head -1)"
say "very deep folders it makes do not stop the slot" "BACK: attack.sh d flat.txt mine.txt" "$(echo 'echo x > flat.txt; mkdir d; echo x > d/x; for i in $(seq 1500); do cd d 2>/dev/null; mkdir d; done' | compile -e LIMIT=60 | tail -1)"
say "a pipe in the project does not hang the host" "ran" "$(echo 'echo ran' | compile -e PREPARE='mkfifo pipe' | head -1)"
say "a link it leaves is not brought back" "BACK: attack.sh mine.txt" "$(echo 'ln -s /etc/passwd stolen.txt' | compile | tail -1)"
say "a linked folder it leaves is not brought back" "BACK: attack.sh mine.txt" "$(echo 'ln -s /etc stolen' | compile | tail -1)"
say "a pipe it leaves does not hang the host" "BACK: attack.sh mine.txt" "$(echo 'mkfifo pipe.txt' | compile | tail -1)"
say "a file it closed to others comes back" "BACK: attack.sh closed.txt mine.txt" "$(echo 'echo x > closed.txt; chmod 600 closed.txt' | compile | tail -1)"
say "a source the compile only read is not written again" "yes" "$(echo 'cat mine.txt; chmod 600 mine.txt; chmod 644 mine.txt; echo x > new.txt' | compile -e PREPARE='touch -d 2020-01-01 attack.sh' | grep -c '^AGE: 2020' | sed 's/1/yes/')"
say "no history is written into the project" "BACK: attack.sh mine.txt" "$(echo 'mkdir -p .git/hooks; echo x > .git/hooks/post-commit' | compile | tail -1)"
say "a name with a line break stays a name" "yes" "$(echo 'echo x > "$(printf "a\n..")"' | compile | grep -c '^\.\.' | sed 's/1/yes/')"

echo "-- the container ends during a compile"
end_worker() { # as a crash: the worker is killed, docker starts a new container life
    sleep 4
    docker exec --user 0 "$name" sh -c 'for p in /proc/[0-9]*; do [ "$(tr "\0" "\n" < $p/cmdline 2>/dev/null | head -n 1)" = python3 ] && kill -9 "${p#/proc/}"; done; :'
}
end_worker &
say "a worker that crashed is said, not waited for" "NO ANSWER compile-place-lost" "$(echo 'sleep 100' | compile -e LIMIT=100 | head -1)"
wait
say "and the slot works again after the crash" "again" "$(echo 'echo again' | compile | head -1)"
(
    sleep 4
    docker restart -t 2 "$name" >/dev/null
) &
say "a restarted container is said, not waited for" "NO ANSWER compile-place-lost" "$(echo 'sleep 100' | compile -e LIMIT=100 | head -1)"
wait
say "and the slot works again after the restart" "again" "$(echo 'echo again' | compile | head -1)"

sleep 12
began=$(date +%s)
for _ in 1 2 3 4; do echo 'echo quick' | compile >/dev/null; done
took=$(($(date +%s) - began))
echo "      four quick compiles in a row: ${took} s"
say "quick compiles in a row are not held up by docker" "yes" "$([ "$took" -le 30 ] && echo yes || echo "$took s")"

echo "PASS: $passes  FAILS: $fails"
exit "$fails"
