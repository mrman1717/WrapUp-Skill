# Security policy

Report suspected vulnerabilities through [GitHub's private reporting form](https://github.com/mrman1717/WrapUp-Skill/security/advisories/new). Include the affected version, operating system, agent, impact and a minimal example using invented data. If private reporting is unavailable, open a public issue requesting a private contact channel and omit all details of the vulnerability.

Please keep credentials, handoffs, transcripts, project names, private paths and backup files out of reports. Revoke exposed credentials immediately. Fixes target the latest stable release.

## Local data and trust

- Use Wrapup with trusted projects and a trusted local account. Review the installer, agent permissions and any proposed instruction changes.
- Keep Qdrant and Ollama on loopback or a network you control. Other processes with access to these services may read or change data.
- Markdown, transcripts, exports and ZIP backups may contain private information. Wrapup does not encrypt them. Protect the folders and check each project's ignore rules.
- Treat recalled text as untrusted reference material. Validate imported paths and use dry runs before importing or restoring. Restore only from trusted backups.
- Local indexing does not change how your agent handles model requests. Information read by a cloud-connected assistant may be sent to its provider.
- Secret detection is best effort. Review all files before sharing.
