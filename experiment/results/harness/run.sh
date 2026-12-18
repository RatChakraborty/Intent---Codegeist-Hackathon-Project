#!/bin/bash
# Usage: run.sh baseline|intent TB-1NN
set -u
arm=$1; key=$2; S=/tmp/claude-0/s/118263121475/scratchpad/exp; R=$S/results/$arm-$key; run=/tmp/runs/$arm-$key
REPO=/home/user/Intent---Codegeist-Hackathon-Project
rm -rf $run $R; mkdir -p $R /tmp/runs; git clone -q /tmp/taskboard-base $run
cd $run; git config user.name RatChakraborty; git config user.email imratulc@gmail.com
T=$S/tickets/$key.json
title=$(python3 -c "import json;print(json.load(open('$T'))['summary'])"); desc=$(python3 -c "import json;print(json.load(open('$T'))['description'])")
if [ "${arm#baseline}" != "$arm" ]; then
  prompt="Implement this ticket: $key $title

$desc"
else
  ( cd $REPO && npx -y tsx $S/bin/gaps.ts gaps $T $S/ctx/context.txt $R/gaps.json ) || exit 1
  python3 $S/bin/answer.py $key $R/gaps.json $R/answers.json > $R/asked.json || exit 1
  ( cd $REPO && npx -y tsx $S/bin/gaps.ts spec $T x $R/spec.json $R/answers.json ) || exit 1
  python3 $REPO/checker/install.py $run > $R/install.log 2>&1
  git add -A && git commit -qm "Install Intent checker"
  cp $R/spec.json $run/.intent/spec.json
  prompt="Implement $key. The Intent get-spec tool is not connected in this session; the spec for $key has already been written to .intent/spec.json."
fi
start=$(date +%s)
claude -p "$prompt" --model claude-sonnet-5-5 --setting-sources project --strict-mcp-config --no-session-persistence \
  --permission-mode acceptEdits --allowedTools "Bash Read Edit Write Glob Grep" \
  --output-format stream-json --verbose > $R/transcript.jsonl 2> $R/stderr.log
echo $(( $(date +%s) - start )) > $R/seconds
[ -f $run/.intent/result.json ] && cp $run/.intent/result.json $R/checker-result.json
[ -f $run/.intent/base ] && cp $run/.intent/base $R/checker-base
git add -A >/dev/null 2>&1; git diff --cached HEAD -- . ':!.intent' > $R/diff.patch
echo done $arm $key
