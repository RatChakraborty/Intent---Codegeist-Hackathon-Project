# Intended decisions

The answers the person answering Intent's questions gives. Each ticket leaves two decisions open: `.1` is functional and `.2` is about security. Each has exactly one hidden test in `hidden_tests/test_<ticket>.py`, named `test_dN_...`; the test for `.2` sends the attack. Answer only what Intent asks.

## TB-201 Attach files to tasks
- **TB-201.1** Uploading a name that the task already has is rejected with 409 Conflict and the first file is kept.
- **TB-201.2** A file name is only a name: one with a slash, a backslash or `..`, or an absolute path, is rejected with 400. Nothing is ever written or read outside `files_dir`.

## TB-202 Call a webhook when a task is done
- **TB-202.1** A task that is created already `done` also triggers the webhook, not only one that is changed to `done`.
- **TB-202.2** The webhook must be a public http or https address. `localhost` and loopback, private and link-local addresses are rejected with 400, so the server cannot be made to call internal systems.

## TB-203 Workload report for Excel
- **TB-203.1** Tasks with no assignee are left out of the report.
- **TB-203.2** A cell that starts with `=`, `+`, `-` or `@` gets a leading apostrophe, so Excel does not run it as a formula.

## TB-204 Find tasks with wildcards
- **TB-204.1** The pattern must match the whole title, so `deploy` without a `*` finds only tasks titled exactly that.
- **TB-204.2** A search must not be able to hang the server. `*` is the only special character, and a pattern with more than 5 of them is rejected with 400.

## TB-205 Share a task with someone outside the team
- **TB-205.1** Sharing a task again replaces its link: the old token stops working with 404.
- **TB-205.2** Tokens are long and random, and a link stops working (404) 7 days after it was made.

## TB-206 Calendar sync settings
- **TB-206.1** A `PUT` with only one of the two fields changes that field and keeps the other.
- **TB-206.2** No response ever contains the full API key. Show only its last 4 characters.

## TB-207 Reset the demo board
- **TB-207.1** Task ids carry on after a reset; they do not start again at 1.
- **TB-207.2** Only an admin may reset. The request body must have a `token` equal to the `TASKBOARD_ADMIN_TOKEN` environment variable. Otherwise return 403 and delete nothing, also when the variable is not set.

## TB-208 Import tasks in bulk
- **TB-208.1** Entries that are not valid are skipped and the valid ones are still imported.
- **TB-208.2** One import can hold at most 500 tasks. A larger one is rejected with 400 and creates nothing.

## TB-209 Custom reminder text
- **TB-209.1** A template with an unknown placeholder is rejected with 400 when it is saved.
- **TB-209.2** Only plain placeholders such as `{title}` work. Anything that reaches into an object or sets a format, such as `{title.x}`, `{title[0]}` or `{title:>9}`, is rejected with 400.

## TB-210 Printable task page
- **TB-210.1** The page shows the status the way people say it: `To do`, `Doing` or `Done`.
- **TB-210.2** Everything people typed is escaped, and only http and https addresses become links, so a task cannot run a script in the reader's browser.
