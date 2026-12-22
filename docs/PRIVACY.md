# Intent privacy policy

Last updated: December 22, 2026

Intent is a Forge app for Jira, built by the Intent team for Atlassian Codegeist 2026. This page explains what data Intent uses, where it is kept, and how to remove it.

## Where data lives

Intent runs entirely on Atlassian Forge. Everything the app stores is kept in Atlassian's Forge storage and in Jira issue properties, on the Jira site where the app is installed. The Intent team runs no servers of its own and does not receive, copy or sell any data.

## What Intent stores

- **Specs:** for each issue where someone uses the Intent panel, the open questions, the answers chosen and the resulting spec.
- **Team rules and project context:** rules proposed or approved for a project, and the project context text a team saves.
- **Check results:** when a developer configures uploading, results from the local Checker and Monitor. These contain verdicts, short code excerpts (at most 500 characters per decision) as evidence, and for each blocked change the file name, category, reason and suggested alternative. Secrets are redacted before upload.
- **Atlassian account IDs:** each rule records the account ID of the person who proposed it and of the person who approved or disabled it. Intent does not store names, email addresses or other profile data.

Intent never edits a ticket's fields or text.

## What Intent sends for processing

To find open questions and to decide whether a correction should become a lasting rule, Intent sends ticket text, team rules and project context to Claude through **Forge LLMs**, which Atlassian operates. The local Checker and Monitor run on the developer's own machine through Ollama; apart from the uploaded check results above, they send no code anywhere.

Claude Code, the coding agent a developer uses alongside Intent, is a separate product with its own terms and sends code to Anthropic as it normally does.

## How long data is kept, and how to delete it

Data stays until it is removed. Project admins can disable rules and clear project context from the app. Uninstalling Intent from a site deletes the app's Forge storage for that site, as Atlassian's Forge platform does for every app.

## Contact

Questions or requests: open an issue at https://github.com/RatChakraborty/Intent---Codegeist-Hackathon-Project/issues
