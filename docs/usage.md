# Usage

The command name is `confl` (the PyPI package is `conflint`), so both of these
work after installing into your environment:

```console
confl --help
python -m conflint --help
```

## `confl check`

Lint the project and report configuration drift.

```text
Usage: confl check [OPTIONS] [PATHS]...

Options:
  --config FILE
  --no-config            ignore auto-discovered config files (explicit --config still works)
  --report, --format [github|json|junit|sarif|text]   repeatable; defaults to `text`
  --fail-level [error|warning|info]          exit non-zero at/above this level
  --select RULES    only run these rule IDs (comma-separated or repeatable)
  --ignore RULES    disable these rule IDs (comma-separated or repeatable)
  --exit-zero       always exit 0 even if findings are present
  --quiet, -q       only show findings (suppress header/summary; text reporter only)
  --verbose, -v     enable debug logging
  --fix             Auto-remediate fixable findings (syncs `.env.example`)
  --no-color
  --json            shortcut for `--report json`
  --sarif           shortcut for `--report sarif`
  --github          shortcut for `--report github`
  --output FILE     write the report to a file instead of stdout (parent dirs are created)
```

Positional `PATHS` may be files or directories. Directory arguments keep the
project's default include globs; file arguments narrow discovery to those files.

The exit code is `1` if any finding reaches `--fail-level`, `2` for usage
errors, and a `0` if the project is clean.

## `confl sync`

Regenerate `.env.example` from code + sources. The rewrite is lossless with
respect to comments and grouping — it only inserts keys that were missing and
removes keys that no longer exist.

```text
Usage: confl sync [OPTIONS]

Options:
  --config FILE
  --dry-run       print the would-be `.env.example` to stdout
  --check         fail if the example file would change (does not write)
  --output FILE   write to a custom path (implies a full rewrite)
```

Use `--check` in CI to ensure the committed `.env.example` stays in sync:

```bash
confl sync --check
```

If it fails, run `confl sync` and commit the updated example file.

You can also pass `--no-config` to `sync` when you want to ignore project config files.

## `confl explain KEY`

Trace one key across the project: every read site, every definition site, and
the documented example. Helpful when a rule fires and you want the full picture.

```text
Usage: confl explain [OPTIONS] NAME

Options:
  --config FILE   path to conflint.toml / pyproject.toml
  --no-config     ignore conflint.toml / pyproject.toml config files
  --json          emit machine-readable JSON
```

JSON output includes a `found` boolean plus `usages` and `entries` arrays.

## `confl rules`

List every rule with its default severity and whether it is auto-fixable.
Add `--json` for machine-readable output. The text output includes a total rule count.

```bash
confl rules
confl rules --json
```

## `confl init`

Write a commented template `conflint.toml` in the current directory.
`--force` overwrites an existing file.

After init, run `confl check` to lint or `confl sync` to generate `.env.example`.

## `confl version`

Print the installed version. Use `--json` for machine-readable output.

## Environment variables

- `NO_COLOR` - disable colored output (any value, applies to check and explain).
- `CONFLINT_CONFIG` - default config file path when `--config` is not provided.

These environment variables are useful in CI and editor integrations.

## Troubleshooting

- **No files were scanned**: confirm the paths you passed and your `include`/`exclude` settings.
- **A rule ID is unknown**: run `confl rules` to see valid IDs.
- **Config errors**: check `conflint.toml`/`pyproject.toml` keys and value types; unknown keys are rejected.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | OK — no findings at/above the fail level |
| `1` | Findings at/above the fail level |
| `2` | Usage or configuration error |