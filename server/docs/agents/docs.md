# Docs

- Documentation is plain Markdown: the repository `README.md`, `docs/architecture.md`, `docs/observability.md`, and `docs/notes.md`. There is no generated site; `docs/agents/` is for agents.
- Update the README, `.env.example`, and the docs pages when changing public settings or endpoints.
- Agent guides drift when code moves. Name files and symbols that a reader can check; when you rename or remove a module, setting, or task, search `AGENTS.md` and `docs/agents/` for it and update them in the same change. `tests/test_agent_docs.py` checks that linked files and backticked repository paths exist.
