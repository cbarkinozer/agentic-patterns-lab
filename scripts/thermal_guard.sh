#!/bin/zsh
# Thermal guard: pause pattern runners if the SoC gets too hot, resume once cooled.
# Uses macmon (sudoless). Pauses with SIGSTOP / resumes with SIGCONT, so no work is lost.
# Every pause is logged: wall_clock of a task that spans a pause includes the pause time,
# and a pause during a sandbox run could cause a spurious timeout -> rerun those rows.
#
# Usage: nohup zsh scripts/thermal_guard.sh > /dev/null 2>&1 & disown
# Env: HOT (default 95), COOL (default 80), POLL seconds (default 30), GUARD_LOG.
HOT=${HOT:-95}
COOL=${COOL:-80}
POLL=${POLL:-30}
LOG=${GUARD_LOG:-/private/tmp/claude-501/-Users-cbarkinozer/57dc9acd-7cd8-467a-86be-ef9ea8d0cf28/scratchpad/thermal_guard.log}
PATTERN=${GUARD_PATTERN:-'agentic_patterns_lab.patterns.*\.run'}
paused=0

maxtemp() {
  macmon pipe -s 1 -i 1000 2>/dev/null | head -1 | python3 -c '
import json,sys
t=json.load(sys.stdin)["temp"]; print(int(max(t["cpu_temp_avg"], t["gpu_temp_avg"])))'
}

echo "$(date) guard start HOT=$HOT COOL=$COOL POLL=$POLL" >> $LOG
while true; do
  t=$(maxtemp)
  if [[ -n "$t" ]]; then
    if (( paused == 0 && t >= HOT )); then
      pids=$(pgrep -f "$PATTERN")
      if [[ -n "$pids" ]]; then
        for p in ${(f)pids}; do kill -STOP $p; pkill -STOP -P $p; done
        paused=1; echo "$(date) PAUSE at ${t}C pids=$(echo $pids | tr '\n' ' ')" >> $LOG
      fi
    elif (( paused == 1 && t <= COOL )); then
      for p in ${(f)"$(pgrep -f "$PATTERN")"}; do pkill -CONT -P $p; kill -CONT $p; done
      paused=0; echo "$(date) RESUME at ${t}C" >> $LOG
    fi
  fi
  sleep $POLL
done
