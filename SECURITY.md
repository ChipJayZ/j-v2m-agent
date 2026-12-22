# Security Notes

- Do not place API keys, credentials, private customer records, or unredacted personal data in case JSON or examples.
- Review samples before sharing a Markdown export.
- Treat `verified` and `evidence_ref` on payment feedback as an explicit inputter attestation; the agent does not independently verify a transaction.
- The demo and deterministic run work offline. The infer command sends case data to your local chat server. Check its data handling and model settings. The optional GitLab snapshot script contacts the public API when invoked.
- Keep trace HTML, rejected drafts and case JSON in a private directory. Review every export for identifying details.
- Treat host adapters as untrusted boundaries: validate JSON, limit file access, and require explicit approval for external actions.
- Report a reproducible security issue privately to the project owner before public disclosure.
- Keep profile files, recall results and personalized rankings outside the repository. Local notes use plain JSON in the state directory’s private subdirectory. Only recall and ranking with --history read these notes.
