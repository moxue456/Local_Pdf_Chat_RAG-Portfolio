# Codex development and handoff

Read PROJECT_STATUS.md, TASK_QUEUE.md and HANDOFF.md before changes. Link the task to a GitHub Issue and start a codex/issue-N-description branch from the current main. Keep changes scoped. Use a draft PR with the Issue, baseline SHA, test commands/results, limitations and artifact links. Obtain approval before merging.

Run offline pytest with the project virtual environment. Keep model and paid network calls off unless explicitly authorized and budgeted. Never commit .env, credentials, model weights, caches, private documents or unapproved media. Scan staged content with Gitleaks. Preserve upstream MIT attribution.

After each task update DEVELOPMENT_LOG.md and HANDOFF.md with modified files, errors and confirmed or pending causes, attempted fixes including failures, decisions, test results, open items, and commit or PR. Update status and queue when work changes.
