# Data sources (TRAINING_SPEC 3)

Counts are rows kept in the draft build (before `benchmarks/EXCLUDE.jsonl`, which is not published yet).

| Source | License | What it gives | Used by | Kept |
| --- | --- | --- | --- | --- |
| `eval/data/train.jsonl` | project | 100 labeled checker rows | M3 (train, weighted 3x); M2 spec rows | 100 |
| `eval/data/val.jsonl` | project | 40 labeled checker rows | M3 model selection only | 40 |
| Hand-written families (`pipelines/families.py`) | Apache-2.0, written for this project | 53 weaknesses in Python, JS, TS, Java, Go, YAML, each with a vulnerable and a fixed change, decision, reason, alternative, lesson; 12 benign edit families | M2, M3 | 530 cases x2 |
| Bash templates (`pipelines/bash_templates.py`) | Apache-2.0, written for this project | 10 unsafe command groups (download into shell, deletes outside the project, chmod 777, force-push, history rewrite, dropping databases, exfiltration, printing secrets, disabling TLS, open services) and 53 ordinary commands | M2 | 88 unsafe, 47 safe |
| [CyberNative/Code_Vulnerability_Security_DPO_v2](https://huggingface.co/datasets/CyberNative/Code_Vulnerability_Security_DPO_v2) | Apache-2.0 (generator Qwen3-Coder-30B-A3B, Apache-2.0) | 119 Python and JavaScript vulnerable / fixed pairs, each executed against attack inputs by the publisher | M2, M3 | 119 pairs |
| [CVEfixes v1.0.8](https://github.com/secureIT-project/CVEfixes) via [hitoshura25/cvefixes](https://huggingface.co/datasets/hitoshura25/cvefixes) | data CC BY 4.0 (code MIT) | Real CVE fix commits with CWE labels | M2, M3 | 84 of 12,987 |

Attribution: CVEfixes, Bhandari, Naseer and Moonen, PROMISE 2021. Derived rows keep `repo`, `cves` and `source` on every row.

## How each source is filtered

- **CVEfixes.** Single-file fixes in Python, JavaScript, TypeScript, Java, Go, PHP and Ruby, 1 to 30 changed lines, diff under 5,000 characters, a CWE that maps to a monitor category, and a signature of the weakness in the diff (regex lists in `src_cvefixes.py`, e.g. `shell=True`, `innerHTML`, `verify=False`, SQL keywords next to concatenation). Signatures inside function definitions or comments do not count. This keeps label precision over volume: most CVE fixes cannot be judged from the diff alone. Memory-safety CWEs (C/C++) are dropped because the frozen monitor prompt does not ask the model to deny them.
- **CyberNative v2.** C pairs dropped (memory safety, as above). The gold checker line is the first non-import line that differs between the two versions.
- **Families.** Every vulnerable and fixed change is rendered with the production `describe` (M2) and as a git diff (M3); tests check the key line lands on an added line.

## Looked at and not used

| Source | Why not |
| --- | --- |
| CyberNative DPO v1 | Its own audit (2026-10-06) found the weakness absent from most `chosen` answers and no security advantage in most pairs; the generator's license limits apply. |
| SecurityEval (s2e-lab) | No license on the repository or dataset card. |
| LLMSecEval | No license on the repository; the Hugging Face copies are CC BY-NC-SA or unlicensed. |
| IEEE DataPort AI-generated vs human-written vulnerability set | Needs a manual login download. Not needed to meet the deadline; can be added after Codegeist (put the file in `~/intent-raw/`, never in git). |
| Jira ticket dumps, SWE-Gym | Need running tests per ticket (mutation validation, TRAINING_SPEC 4 M3) and feed M1, which is cut until after the deadline. |
| Recorded Claude Code sessions | None were recorded for training tickets yet; benign calls come from the families, the fixed sides and safe Bash templates instead. |
