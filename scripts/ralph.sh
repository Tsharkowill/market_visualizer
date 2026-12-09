#!/usr/bin/env bash
#
# scripts/ralph.sh — Autonomous "Ralph" loop for Market Visualizer
# ----------------------------------------------------------------
# Runs ONE eligible ticket from tickets/backlog.md per fresh agent session,
# retrying up to MAX_RERUNS times per ticket, and stopping at milestone
# checkpoints (default: after MV-010) or on any blocker.
#
# Designed for local models with a 128k context window:
#   - Injects ONLY the target ticket block (not the whole backlog)
#   - Points the agent only to the 1-3 docs relevant to that ticket
#   - Feeds only a short tail of the previous log + git diff --stat on retries
#   - Enforces dependency order, no-commit safety, and per-session timeout
#
# Usage:
#   ./scripts/ralph.sh                          # pi agent, run eligible tickets up to MV-010
#   TICKET=MV-002 ./scripts/ralph.sh            # run one specific ticket (with retries)
#   STOP_AFTER=MV-004 ./scripts/ralph.sh        # stop after Milestone 1
#   DRY_RUN=1 ./scripts/ralph.sh                # print selected ticket & prompt, do not run agent
#   AGENT=claude ./scripts/ralph.sh             # pi | claude | codex
#   MAX_RERUNS=3 MAX_ROUNDS=10 ./scripts/ralph.sh
#   SESSION_TIMEOUT=1800 ./scripts/ralph.sh     # seconds per session (0 = no timeout)
#   STOP_ON_FAILURE=0 ./scripts/ralph.sh        # skip failed ticket & try other unblocked ones
#
# Logs:          .ralph-logs/NN-MV-XXX-tryK.log
# Pi sessions:   named "ralph-MV-XXX-tryK"  → inspect later with: pi -r
#
set -uo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_DIR"

BACKLOG="tickets/backlog.md"
AGENT="${AGENT:-pi}"
AGENT_EXTRA_ARGS="${AGENT_EXTRA_ARGS:-}"
TICKET="${TICKET:-}"                    # optional: run only this ticket (e.g., MV-002)
STOP_AFTER="${STOP_AFTER:-MV-010}"      # stop after this ticket is DONE ("" = no cap)
MAX_ROUNDS="${MAX_ROUNDS:-20}"          # hard cap on total agent sessions
MAX_RERUNS="${MAX_RERUNS:-3}"           # max attempts per ticket
SESSION_TIMEOUT="${SESSION_TIMEOUT:-1800}" # 30 min per session (0 disables)
STOP_ON_FAILURE="${STOP_ON_FAILURE:-1}" # 1 = halt loop on failed/blocked ticket; 0 = skip
DRY_RUN="${DRY_RUN:-0}"                 # 1 = print next ticket + prompt and exit
RETRY_LOG_LINES="${RETRY_LOG_LINES:-60}" # tail lines from prior failed attempt

LOG_DIR="$REPO_DIR/.ralph-logs"
mkdir -p "$LOG_DIR"

die() { echo "ralph: $*" >&2; exit 1; }

[ -f "$BACKLOG" ] || die "missing $BACKLOG in $REPO_DIR"
[ -f "AGENTS.md" ] || die "missing AGENTS.md in $REPO_DIR"

if [ "$DRY_RUN" != "1" ]; then
  command -v "$AGENT" >/dev/null 2>&1 \
    || die "agent '$AGENT' not found on PATH (supported: pi, claude, codex)"
fi

# ---- backlog parsing -------------------------------------------------------
# Ticket headings in tickets/backlog.md:
#   ### MV-002 — Establish frontend and backend project tooling
#   **Status:** TODO
#   **Dependencies:** MV-001

list_all_tickets() {
  # prints "LINENO:MV-NNN" for every ticket heading in order
  grep -nE '^### MV-[0-9]+ ' "$BACKLOG" \
    | sed -E 's/^([0-9]+):### (MV-[0-9]+) .*/\1:\2/'
}

ticket_line() {
  # $1 = MV-NNN -> prints heading line number (or fails)
  local tid="$1"
  grep -nE "^### ${tid} " "$BACKLOG" | head -n 1 | cut -d: -f1
}

ticket_block() {
  # $1 = heading line number -> prints ticket up to (not incl.) next ##/###/---
  awk -v s="$1" '
    NR == s { print; next }
    NR > s && (/^### MV-[0-9]+ / || /^## / || /^---[[:space:]]*$/) { exit }
    NR > s { print }
  ' "$BACKLOG"
}

ticket_status() {
  # $1 = MV-NNN -> prints normalized status word: TODO | IN PROGRESS | BLOCKED | DONE | UNKNOWN
  local line block status_line
  line="$(ticket_line "$1")"
  [ -n "$line" ] || { echo "UNKNOWN"; return 1; }
  block="$(ticket_block "$line")"
  status_line="$(printf '%s\n' "$block" | grep -m1 '^\*\*Status:\*\*' || true)"
  case "$status_line" in
    *"DONE"*)        echo "DONE" ;;
    *"BLOCKED"*)     echo "BLOCKED" ;;
    *"IN PROGRESS"*) echo "IN PROGRESS" ;;
    *"TODO"*)        echo "TODO" ;;
    *)               echo "UNKNOWN" ;;
  esac
}

ticket_deps() {
  # $1 = MV-NNN -> prints each dependency MV-NNN on its own line (empty if None)
  local line block dep_line
  line="$(ticket_line "$1")"
  [ -n "$line" ] || return 0
  block="$(ticket_block "$line")"
  dep_line="$(printf '%s\n' "$block" | grep -m1 '^\*\*Dependencies:\*\*' || true)"
  printf '%s\n' "$dep_line" | grep -oE 'MV-[0-9]+' || true
}

deps_satisfied() {
  # $1 = MV-NNN -> returns 0 if every dependency has Status == DONE
  local dep st
  while IFS= read -r dep; do
    [ -z "$dep" ] && continue
    st="$(ticket_status "$dep")"
    if [ "$st" != "DONE" ]; then
      return 1
    fi
  done < <(ticket_deps "$1")
  return 0
}

is_done()    { [ "$(ticket_status "$1")" = "DONE" ]; }
is_blocked() { [ "$(ticket_status "$1")" = "BLOCKED" ]; }

next_eligible_ticket() {
  # Prints "LINENO:MV-NNN" for the first TODO / IN PROGRESS ticket whose
  # dependencies are all DONE and which is not in skip_map.
  local entry lineno tid st
  while IFS=: read -r lineno tid; do
    [ -z "$tid" ] && continue
    [ -n "${skip_map[$tid]:-}" ] && continue
    st="$(ticket_status "$tid")"
    if [ "$st" = "TODO" ] || [ "$st" = "IN PROGRESS" ]; then
      if deps_satisfied "$tid"; then
        printf '%s:%s\n' "$lineno" "$tid"
        return 0
      fi
    fi
  done < <(list_all_tickets)
  return 1
}

# ---- 128k context-focused doc selection ------------------------------------

relevant_docs_for_ticket() {
  # Keep each session lean by pointing only to the docs needed for this ticket.
  case "$1" in
    MV-002|MV-003)
      echo "- AGENTS.md"
      echo "- docs/MODULES.md"
      echo "- docs/ARCHITECTURE.md (sections 2, 3, 11)"
      ;;
    MV-004)
      echo "- AGENTS.md"
      echo "- docs/API_CONTRACTS.md"
      ;;
    MV-005|MV-006|MV-007)
      echo "- AGENTS.md"
      echo "- docs/discovery/MV-001-lake-discovery.md"
      echo "- docs/DATA_MODEL.md"
      echo "- docs/MODULES.md"
      ;;
    MV-008)
      echo "- AGENTS.md"
      echo "- docs/API_CONTRACTS.md"
      echo "- docs/discovery/MV-001-lake-discovery.md"
      echo "- docs/MODULES.md"
      ;;
    MV-009|MV-010)
      echo "- AGENTS.md"
      echo "- docs/API_CONTRACTS.md"
      echo "- docs/MODULES.md"
      ;;
    MV-011|MV-012|MV-013)
      echo "- AGENTS.md"
      echo "- docs/DESIGN_M4_M6.md"
      echo "- docs/DATA_MODEL.md"
      echo "- docs/MODULES.md"
      ;;
    MV-014|MV-015|MV-016|MV-017|MV-018|MV-019)
      echo "- AGENTS.md"
      echo "- docs/DESIGN_M4_M6.md"
      echo "- docs/API_CONTRACTS.md"
      echo "- docs/MODULES.md"
      ;;
    *)
      echo "- AGENTS.md"
      echo "- docs/MODULES.md"
      echo "- docs/ARCHITECTURE.md"
      ;;
  esac
}

# ---- prompt builder --------------------------------------------------------

build_prompt() {
  local tid="$1" block="$2" attempt="$3" prev_log="$4"
  local docs_list retry_section=""
  docs_list="$(relevant_docs_for_ticket "$tid")"

  if [ "$attempt" -gt 1 ] && [ -n "$prev_log" ] && [ -f "$prev_log" ]; then
    local git_stat prev_tail
    git_stat="$(git status --short 2>/dev/null | head -n 40 || true)"
    prev_tail="$(tail -n "$RETRY_LOG_LINES" "$prev_log" 2>/dev/null || true)"
    retry_section=$(cat <<RETRY_EOF

--- RETRY CONTEXT (attempt $attempt of $MAX_RERUNS) ---
A previous fresh session worked on $tid but did NOT mark it DONE.
Inspect existing files on disk before rewriting anything; finish or fix what failed.

Current git status --short:
${git_stat:-"(clean working tree)"}

Last ${RETRY_LOG_LINES} lines of previous attempt log (${prev_log##*/}):
$prev_tail
--- END RETRY CONTEXT ---
RETRY_EOF
)
  fi

  cat <<EOF
You are one fresh, stateless iteration of the Ralph loop in $REPO_DIR.
Your sole assignment: complete EXACTLY ONE ticket — $tid.

--- TICKET $tid (verbatim from $BACKLOG) ---
$block
--- END TICKET ---
${retry_section}
Read ONLY these docs first (do not waste context reading unrelated docs or the rest of $BACKLOG):
$docs_list

128k Context & Execution Rules:
1. Follow AGENTS.md strictly. Implement ONLY $tid — never start another ticket or refactor unrelated files.
2. NEVER run git commit, git push, git merge, git rebase, git reset --hard, or git checkout --.
3. NEVER write to or modify ~/market_data (or any configured market-data lake).
4. Conserve context window:
   - Never open or dump node_modules/, .venv/, dist/, .ralph-logs/, package-lock.json, uv.lock, or full generated.ts files.
   - Keep command output concise (e.g., pytest -q, vitest run, pipe noisy installs through tail -n 30).
   - Never leave background servers running when you exit.
5. Write deterministic tests using small temporary fixtures (routine tests must never require ~/market_data).
6. Actually run every required lint, format, typecheck, and test command. Never claim a check passed without running it.
7. Update AGENTS.md §7 (Project Commands) if this ticket introduces or changes project commands.
8. Ticket status update in $BACKLOG (edit ONLY $tid's **Status:** line):
   - If EVERY acceptance criterion is met and EVERY check passes: change **Status:** to \`DONE\`.
   - If genuinely blocked by a missing prerequisite/tool/unresolvable error: change **Status:** to \`BLOCKED\` and explain why in your report.
   - If incomplete / tests still failing: leave **Status:** as \`IN PROGRESS\` (do NOT mark \`DONE\`).
9. Do not ask interactive questions; make minimal, reasonable engineering decisions consistent with AGENTS.md.
10. End with the exact Handoff Report format from AGENTS.md §8 and stop.
EOF
}

# ---- agent runner ----------------------------------------------------------

run_agent() {
  local session_name="$1" prompt="$2" log_file="$3"
  local -a cmd=()

  case "$AGENT" in
    pi)
      cmd=(pi --name "$session_name" -p "$prompt")
      ;;
    claude)
      cmd=(claude -p "$prompt" --permission-mode acceptEdits)
      ;;
    codex)
      cmd=(codex exec "$prompt")
      ;;
    *)
      die "unsupported AGENT='$AGENT' (supported: pi, claude, codex)"
      ;;
  esac

  if [ -n "$AGENT_EXTRA_ARGS" ]; then
    # shellcheck disable=SC2206
    local -a extra=($AGENT_EXTRA_ARGS)
    cmd+=("${extra[@]}")
  fi

  local rc=0
  if [ "$SESSION_TIMEOUT" -gt 0 ] && command -v timeout >/dev/null 2>&1; then
    timeout --foreground -k 30 "${SESSION_TIMEOUT}" "${cmd[@]}" 2>&1 | tee "$log_file"
    rc="${PIPESTATUS[0]}"
  else
    "${cmd[@]}" 2>&1 | tee "$log_file"
    rc="${PIPESTATUS[0]}"
  fi
  return "$rc"
}

write_review_snapshot() {
  local summary_file="$1" tid="$2" attempt="$3" rc="$4" status_after="$5"
  {
    echo "Ticket:       $tid"
    echo "Attempt:      $attempt / $MAX_RERUNS"
    echo "Agent:        $AGENT"
    echo "Exit code:    $rc"
    echo "Status after: $status_after"
    echo "Timestamp:    $(date -Iseconds)"
    echo ""
    echo "=== git status --short ==="
    git status --short 2>/dev/null || true
    echo ""
    echo "=== git diff --stat ==="
    git diff --stat 2>/dev/null || true
  } > "$summary_file"
}

# ---- main loop -------------------------------------------------------------

declare -A attempts_map=()
declare -A skip_map=()
declare -A last_log_map=()

round=0

echo "ralph: repo=$REPO_DIR agent=$AGENT max_rounds=$MAX_ROUNDS max_reruns=$MAX_RERUNS stop_after=${STOP_AFTER:-none}"

while [ "$round" -lt "$MAX_ROUNDS" ]; do
  # Check milestone stop condition first (in case STOP_AFTER is already DONE)
  if [ -z "$TICKET" ] && [ -n "$STOP_AFTER" ] && is_done "$STOP_AFTER"; then
    echo ""
    echo "ralph: reached milestone stop point ($STOP_AFTER is DONE). Stopping for user review."
    exit 0
  fi

  # Pick next ticket
  hit=""
  if [ -n "$TICKET" ]; then
    tline="$(ticket_line "$TICKET" || true)"
    [ -n "$tline" ] || die "ticket '$TICKET' not found in $BACKLOG"
    if is_done "$TICKET"; then
      echo "ralph: $TICKET is already DONE."
      exit 0
    fi
    if ! deps_satisfied "$TICKET"; then
      die "$TICKET has unsatisfied dependencies: $(ticket_deps "$TICKET" | tr '\n' ' ')"
    fi
    hit="${tline}:${TICKET}"
  else
    if ! hit="$(next_eligible_ticket)"; then
      echo ""
      echo "ralph: no more eligible tickets in $BACKLOG."
      exit 0
    fi
  fi

  lineno="${hit%%:*}"
  tid="${hit##*:}"
  attempt=$(( ${attempts_map[$tid]:-0} + 1 ))
  attempts_map[$tid]="$attempt"
  round=$(( round + 1 ))

  block="$(ticket_block "$lineno")"
  prev_log="${last_log_map[$tid]:-}"
  prompt="$(build_prompt "$tid" "$block" "$attempt" "$prev_log")"

  if [ "$DRY_RUN" = "1" ]; then
    echo "=== DRY RUN: would execute $tid (attempt $attempt/$MAX_RERUNS) ==="
    printf '%s\n' "$prompt"
    exit 0
  fi

  round_pad="$(printf '%02d' "$round")"
  session_name="ralph-${tid}-try${attempt}"
  log_file="$LOG_DIR/${round_pad}-${tid}-try${attempt}.log"
  summary_file="$LOG_DIR/${round_pad}-${tid}-try${attempt}.summary.txt"
  last_log_map[$tid]="$log_file"

  head_before="$(git rev-parse HEAD 2>/dev/null || echo "NO_GIT")"

  echo ""
  echo "========================================================================"
  echo "ralph: round $round/$MAX_ROUNDS | $tid (attempt $attempt/$MAX_RERUNS) | session=$session_name"
  echo "ralph: log=$log_file"
  echo "========================================================================"

  run_agent "$session_name" "$prompt" "$log_file"
  rc=$?

  head_after="$(git rev-parse HEAD 2>/dev/null || echo "NO_GIT")"
  if [ "$head_before" != "$head_after" ]; then
    die "SAFETY VIOLATION: git HEAD changed during $tid ($head_before -> $head_after). Agent must not commit! Stopping."
  fi

  status_after="$(ticket_status "$tid")"
  write_review_snapshot "$summary_file" "$tid" "$attempt" "$rc" "$status_after"

  if [ "$rc" -eq 124 ]; then
    echo "ralph: $tid timed out after ${SESSION_TIMEOUT}s."
  fi

  if [ "$status_after" = "DONE" ]; then
    echo "ralph: $tid marked DONE (exit=$rc). Summary: $summary_file"
    if [ -n "$TICKET" ]; then
      echo "ralph: single-ticket run ($TICKET) complete. Stop and review git diff before committing."
      exit 0
    fi
    if [ -n "$STOP_AFTER" ] && [ "$tid" = "$STOP_AFTER" ]; then
      echo "ralph: reached milestone stop point ($STOP_AFTER is DONE). Stopping for user review."
      exit 0
    fi
    continue
  fi

  if [ "$status_after" = "BLOCKED" ]; then
    echo "ralph: $tid marked BLOCKED. See $log_file"
    if [ "$STOP_ON_FAILURE" = "1" ] || [ -n "$TICKET" ]; then
      exit 2
    fi
    skip_map[$tid]=1
    continue
  fi

  echo "ralph: $tid not DONE after attempt $attempt/$MAX_RERUNS (status=$status_after, exit=$rc)."
  if [ "$attempt" -ge "$MAX_RERUNS" ]; then
    echo "ralph: $tid exhausted $MAX_RERUNS attempts. See $log_file and $summary_file"
    if [ "$STOP_ON_FAILURE" = "1" ] || [ -n "$TICKET" ]; then
      exit 2
    fi
    skip_map[$tid]=1
  fi
done

echo "ralph: reached MAX_ROUNDS=$MAX_ROUNDS safety cap. Stopping."
exit 0
