#!/bin/bash
# Usage: in_time.sh SECONDS TIMES COMMAND...
# Run the command; stop it after SECONDS and start it again, at most TIMES times.
# Then say what happened, so that a job does not end at its own time limit with
# no reason given. apt-get goes on with the files it already has.
seconds="$1" times="$2"
shift 2
for ((run = 1; run <= times; run++)); do
    timeout -k 10 "$seconds" "$@" && exit 0
    code=$?
    case "$code" in
    124 | 137) reason="was not ready after ${seconds} s" ;;
    *) reason="ended with code $code" ;;
    esac
    echo "$1 $reason (run $run of $times)"
done
echo "::error::$1 $reason, the last of $times runs. No test ran. When the package server is slow or away, start this job again later."
exit 1
