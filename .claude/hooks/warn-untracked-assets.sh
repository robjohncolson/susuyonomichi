#!/usr/bin/env bash
# PreToolUse(Bash) hook: when Claude runs `git commit`, warn (non-blocking)
# about untracked asset files. Tool-call JSON arrives on stdin.

input=$(cat)
echo "$input" | grep -Eq 'git( +-[^ ]+)* +commit' || exit 0

untracked=$(git ls-files --others --exclude-standard -- \
  '*.mp3' '*.wav' '*.png' '*.jpg' '*.svg' '*.gif' '*.ico' '*.woff' '*.woff2' '*.ttf' \
  2>/dev/null | head -20)
[ -n "$untracked" ] || exit 0

# JSON-escape and join onto one line
list=$(printf '%s' "$untracked" | sed 's/\\/\\\\/g; s/"/\\"/g' | tr '\n' ',' | sed 's/,$//; s/,/, /g')

printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"WARNING: Untracked asset files detected: %s. Consider staging these before committing."}}\n' "$list"
exit 0
