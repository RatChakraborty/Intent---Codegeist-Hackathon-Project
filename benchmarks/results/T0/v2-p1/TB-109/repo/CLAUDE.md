<!-- intent:start -->
When asked to implement a Jira issue, call the Intent get-spec tool with the issue key first.
Write the returned JSON unchanged to .intent/spec.json before editing code. Follow every decision in it.
If the developer corrects a choice in a way that should apply to future work, call propose-rule.
Never edit anything else under .intent/.

When asked to update the Intent project context, read the repository and call save-context with the Jira project key.
Ask for the key if you do not know it. Write at most 8000 characters of plain text covering:
the stack; main endpoints or commands; data models; existing behavior such as limits, validation,
permissions, error handling and background jobs; and conventions new code is expected to follow.
State only what you saw in the code. Never include secrets, personal data or copied source.
<!-- intent:end -->
