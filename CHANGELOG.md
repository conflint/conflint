# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `confl sync --check` to verify `.env.example` is up to date (CI-friendly).
- `--select` / `--ignore` rule filters for `confl check`.
- `--format` alias for `--report` and `--exit-zero` for rollout use.
- `--quiet` and `--verbose` output controls for `confl check`.
- `--no-config` to skip project config files.
- `confl explain --json` and `confl version --json` machine-readable output.
- `NO_COLOR` and `CONFLINT_CONFIG` environment variable support.

### Fixed

- Normalize line endings when comparing generated `.env.example` content.
- Create parent directories when writing sync output.
- Treat unknown rule IDs as usage errors.
- Warn when no files are scanned.

## [0.1.2] - 2026-10-11

### Added

- Official GitHub Action (`conflint/conflint`) for CI, with `reporter`,
  `fail-level`, `paths` and `version` inputs.
- Animated terminal demo in the README.

### Changed

- Broader PyPI keywords and classifiers for discoverability.

## [0.1.1] - 2026-10-11

Initial public release on PyPI, published via GitHub Actions trusted
publishing.

### Added

- Code-aware configuration linter with scanners for Python, JavaScript, Go and
  Ruby.
- Configuration sources: dotenv, docker-compose, GitHub Actions, Kubernetes and
  Terraform.
- Nine rules (CL001–CL009) covering missing, unused, misspelled, secret,
  drift, empty, duplicate, weak and undocumented values.
- Reporters: text, JSON, SARIF, GitHub annotations and JUnit.
- `confl` CLI with `check`, `sync` (example-file generator), `explain`, `init`
  and `rules` commands.
- `conflint.toml` / `[tool.conflint]` configuration with CLI overrides.
- Plugin entry points for third-party scanners, sources and rules.
- Test suite (135 tests), strict mypy typing, ruff linting/formatting, CI
  (GitHub Actions) and pre-commit hooks.