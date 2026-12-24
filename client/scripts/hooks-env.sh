# Sourced by lefthook (`rc` in the root lefthook.yml) before every hook command.
# Git hooks run without the interactive shell setup and from the repository root, so load the
# tools pinned in client/mise.toml (node, pnpm, actionlint, hadolint, gitleaks) when any of them is missing.
if command -v mise >/dev/null 2>&1; then
  for tool in pnpm actionlint hadolint gitleaks; do
    if ! command -v "$tool" >/dev/null 2>&1; then
      eval "$(mise env --cd "$(git rev-parse --show-toplevel)/client" --shell bash)"
      break
    fi
  done
fi
