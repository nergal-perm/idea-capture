# Project guidance

Read [README.md](README.md) for the product scope, current state, configuration,
and secret-check hook. For the existing Omarchy client, read
[apps/omarchy/README.md](apps/omarchy/README.md) before changing it.

Write all project documentation in English. Communicate with the owner in
Russian in chat.

Keep machine-specific paths, live configuration, credentials, and personal
notes outside the repository. Use external configuration and neutral examples.

Create commits or push changes only when the owner explicitly asks.

## Markdown formatting

Write each prose paragraph on one physical line and separate paragraphs with a blank line. Let the editor or renderer wrap text visually; do not hard-wrap prose to a fixed column width or put each sentence on a separate line.

Preserve structural line breaks in headings, lists, tables, blockquotes and code blocks. Use explicit line breaks within prose only when the content requires them.

Apply this rule to Markdown files and to generated GitHub issue, comment and pull-request bodies, including temporary publication files. Before publishing text copied from a hard-wrapped source, join the prose lines within each paragraph without flattening the Markdown structure. GitHub Issues renders those source newlines as visible breaks.

## Agent skills

### Issue tracker

Issues and Wayfinder maps live in GitHub Issues for `nergal-perm/idea-capture`.
See `docs/agents/issue-tracker.md`.

### Triage labels

Use the standard five triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: root `GLOSSARY.md` and `docs/adr/`.
See `docs/agents/domain.md`.
