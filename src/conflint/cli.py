"""conflint command-line interface.

The command name is :program:`confl` (the PyPI package is ``conflint``)::

    pip install conflint
    confl check
    confl sync
    confl explain DB_HOST
"""

from __future__ import annotations

import logging
import os
from collections.abc import Sequence
from pathlib import Path

import click

from conflint.__about__ import __version__
from conflint.config import Settings, load_settings
from conflint.engine import Analyzer
from conflint.exceptions import ConflintError, ExitCode, RuleError
from conflint.models import Report
from conflint.registry import get_rules
from conflint.reporters import (
    GithubReporter,
    JsonReporter,
    JunitReporter,
    Reporter,
    SarifReporter,
    TextReporter,
)
from conflint.sync import build_example, default_example_file
from conflint.utils import read_text

logger = logging.getLogger("conflint.cli")

__all__ = ["main"]

_REPORTERS: dict[str, type[Reporter]] = {
    "text": TextReporter,
    "json": JsonReporter,
    "sarif": SarifReporter,
    "github": GithubReporter,
    "junit": JunitReporter,
}


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="confl", message="%(prog)s %(version)s")
def main() -> None:
    """conflint - code-aware config linter.

    Find the env vars, config keys and secrets your app *actually* reads, then
    reconcile them against .env, CI, Docker, Kubernetes and Terraform.
    """


# --------------------------------------------------------------------------
# check
# --------------------------------------------------------------------------
@main.command()
@click.argument("paths", nargs=-1, type=click.Path())
@click.option("--config", "config_path", type=click.Path(dir_okay=False))
@click.option(
    "--no-config", is_flag=True, help="Ignore conflint.toml / pyproject.toml config files."
)
@click.option(
    "--report",
    "--format",
    "report_flags",
    multiple=True,
    type=click.Choice(sorted(_REPORTERS)),
    help="Reporter to use (repeatable). --format is an alias.",
)
@click.option("--fail-level", type=click.Choice(["error", "warning", "info"]))
@click.option(
    "--select",
    "select_rules",
    multiple=True,
    help="Only run these rule IDs (comma-separated or repeatable).",
)
@click.option(
    "--ignore",
    "ignore_rules",
    multiple=True,
    help="Disable these rule IDs (comma-separated or repeatable).",
)
@click.option("--fix", is_flag=True, help="Auto-remediate fixable findings.")
@click.option("--no-color", "no_color", is_flag=True)
@click.option("--quiet", "-q", is_flag=True, help="Only show findings (suppress header/summary).")
@click.option("--verbose", "-v", is_flag=True, help="Enable debug logging.")
@click.option("--json", "as_json", is_flag=True, hidden=False)
@click.option("--sarif", "as_sarif", is_flag=True)
@click.option("--github", "as_github", is_flag=True)
@click.option("--output", type=click.Path(dir_okay=False), help="Write the report to a file.")
@click.option("--exit-zero", is_flag=True, help="Always exit 0 even if findings are present.")
def check(
    paths: tuple[str, ...],
    config_path: str | None,
    no_config: bool,
    report_flags: tuple[str, ...],
    fail_level: str | None,
    select_rules: tuple[str, ...],
    ignore_rules: tuple[str, ...],
    fix: bool,
    no_color: bool,
    quiet: bool,
    verbose: bool,
    as_json: bool,
    as_sarif: bool,
    as_github: bool,
    output: str | None,
    exit_zero: bool,
) -> int:
    """Lint the project and report configuration drift."""

    if verbose:
        logging.basicConfig(level=logging.DEBUG, format="%(name)s: %(message)s")
    root = _resolve_root(paths)
    config_env = config_path or os.environ.get("CONFLINT_CONFIG")
    try:
        overrides = _build_overrides(paths, fail_level, no_color, select_rules, ignore_rules, quiet)
        if no_config:
            overrides["no_config"] = True
        settings = load_settings(
            root,
            config_path=Path(config_env) if config_env else None,
            overrides=overrides,
        )
    except ConflintError as exc:
        click.echo(f"confl: {exc}", err=True)
        raise SystemExit(ExitCode.USAGE) from None
    reporter_classes = _select_reporters(settings, report_flags, as_json, as_sarif, as_github)
    if not reporter_classes:
        click.echo("confl: no reporters selected", err=True)
        raise SystemExit(ExitCode.USAGE)
    try:
        analyzer = Analyzer(settings)
        if fix:
            _autofix(analyzer, settings)
        report = analyzer.run()
    except RuleError as exc:
        click.echo(f"confl: {exc}", err=True)
        raise SystemExit(ExitCode.USAGE) from None
    except ConflintError as exc:
        click.echo(f"confl: {exc}", err=True)
        raise SystemExit(ExitCode.INTERNAL) from None
    _emit(reporter_classes, report, settings, output)

    if exit_zero:
        raise SystemExit(ExitCode.OK)
    if report.has_findings_at_or_above(settings.fail_level):
        raise SystemExit(ExitCode.FINDINGS)
    raise SystemExit(ExitCode.OK)


# --------------------------------------------------------------------------
# sync
# --------------------------------------------------------------------------
@main.command()
@click.option("--config", "config_path", type=click.Path(dir_okay=False))
@click.option(
    "--no-config", is_flag=True, help="Ignore conflint.toml / pyproject.toml config files."
)
@click.option("--dry-run", is_flag=True, help="Print the generated file without writing.")
@click.option(
    "--check",
    "check_only",
    is_flag=True,
    help="Fail if the example file would change (does not write).",
)
@click.option("--output", type=click.Path(dir_okay=False), help="Example file to write/update.")
def sync(
    config_path: str | None, no_config: bool, dry_run: bool, check_only: bool, output: str | None
) -> int:
    """Regenerate the .env.example from code + config sources."""

    root = Path.cwd()
    config_env = config_path or os.environ.get("CONFLINT_CONFIG")
    try:
        overrides = {"no_config": True} if no_config else None
        settings = load_settings(
            root, config_path=Path(config_env) if config_env else None, overrides=overrides
        )
        model = Analyzer(settings).collect()
    except ConflintError as exc:
        click.echo(f"confl: {exc}", err=True)
        raise SystemExit(ExitCode.USAGE) from None
    content = build_example(model, settings)
    if dry_run:
        click.echo(content, nl=False)
        raise SystemExit(ExitCode.OK)
    target = Path(output) if output else default_example_file(settings.root, settings)
    existing = read_text(target).replace("\r\n", "\n") if target.is_file() else None
    changed = existing != content
    if check_only:
        if changed:
            click.echo(f"out of date: {target}")
            click.echo("Run `confl sync` to update it.", err=True)
            raise SystemExit(ExitCode.FINDINGS)
        click.echo(f"up to date: {target}")
        raise SystemExit(ExitCode.OK)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode("utf-8"))
    except OSError as exc:  # pragma: no cover - filesystem dependent
        click.echo(f"confl: cannot write {target}: {exc}", err=True)
        raise SystemExit(ExitCode.INTERNAL) from None
    status = "updated" if changed else "unchanged"
    click.echo(f"{status}: {target}")
    raise SystemExit(ExitCode.OK)


# --------------------------------------------------------------------------
# explain
# --------------------------------------------------------------------------
@main.command("explain")
@click.argument("name")
@click.option("--config", "config_path", type=click.Path(dir_okay=False))
@click.option(
    "--no-config", is_flag=True, help="Ignore conflint.toml / pyproject.toml config files."
)
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def explain(name: str, config_path: str | None, no_config: bool, as_json: bool) -> int:
    """Show where a configuration value is used and defined."""

    root = Path.cwd()
    config_env = config_path or os.environ.get("CONFLINT_CONFIG")
    try:
        overrides = {"no_config": True} if no_config else None
        settings = load_settings(
            root, config_path=Path(config_env) if config_env else None, overrides=overrides
        )
        analyzer = Analyzer(settings)
        model = analyzer.collect()
    except ConflintError as exc:
        click.echo(f"confl: {exc}", err=True)
        raise SystemExit(ExitCode.USAGE) from None
    usages = model.usages_by_name().get(name, [])
    entries = model.entries_by_name().get(name, [])
    if as_json:
        import json as _json

        payload = {
            "name": name,
            "found": bool(usages or entries),
            "usages": [
                {
                    "location": str(u.location.relative_to(model.root)),
                    "read_via": u.read_via,
                    "has_default": u.has_default,
                    "default": u.default,
                }
                for u in usages
            ],
            "entries": [
                {
                    "location": str(e.location.relative_to(model.root)),
                    "source": e.source,
                    "value": e.value,
                    "is_example": e.is_example,
                }
                for e in entries
            ],
        }
        click.echo(_json.dumps(payload, indent=2))
        raise SystemExit(ExitCode.OK if (usages or entries) else ExitCode.FINDINGS)

    from rich.console import Console

    console = Console(no_color=not settings.color if settings.color is not None else False)
    if not usages and not entries:
        console.print(f"[red]'{name}' is not used or defined anywhere.[/red]")
        console.print(
            "[dim]Tip: check spelling, or run with --no-config if a config file is filtering results.[/dim]"
        )
        raise SystemExit(ExitCode.FINDINGS)

    console.print(f"[bold]{name}[/bold]")
    if usages:
        console.print(f"  read at [bold]{len(usages)}[/bold] place(s):")
        seen = set()
        for usage in usages:
            line = str(usage.location.relative_to(model.root))
            if line in seen:
                continue
            seen.add(line)
            detail = f"  - {line}  (via {usage.read_via or '?'}"
            if usage.has_default:
                detail += f", default={usage.default!r})"
            else:
                detail += ")"
            console.print(detail)
    if entries:
        console.print(f"  defined in [bold]{len(entries)}[/bold] place(s):")
        for entry in entries:
            console.print(
                f"  - {entry.location.relative_to(model.root)}  "
                f"({entry.source}, value={entry.value!r}, example={entry.is_example})"
            )
    else:
        console.print("  not defined in any configuration source")
    raise SystemExit(ExitCode.OK)


# --------------------------------------------------------------------------
# rules / init / version
# --------------------------------------------------------------------------
@main.command("rules")
@click.option("--json", "as_json", is_flag=True)
def rules(as_json: bool) -> int:
    """List every rule with its default severity."""

    items = []
    for _rule_id, rule in get_rules().items():
        items.append(
            {
                "id": rule.id,
                "name": rule.name,
                "severity": rule.severity.value,
                "description": rule.description,
                "fixable": rule.fixable,
            }
        )
    if as_json:
        import json as _json

        click.echo(_json.dumps(items, indent=2))
        raise SystemExit(ExitCode.OK)
    click.echo(f"{'Rule':<8} {'Severity':<9} {'Fix':<5} {'Name':<16} Description")
    for item in items:
        fix = "yes" if item["fixable"] else "no"
        click.echo(
            f"{item['id']:<8} {item['severity']:<9} {fix:<5} {item['name']:<16} {item['description']}"
        )
    click.echo(f"\n{len(items)} rules")
    raise SystemExit(ExitCode.OK)


@main.command("init")
@click.option("--force", is_flag=True, help="Overwrite an existing conflint.toml.")
def init(force: bool) -> int:
    """Write a template conflint.toml in the current directory."""

    target = Path.cwd() / "conflint.toml"
    if target.exists() and not force:
        click.echo(f"confl: {target} already exists (use --force to overwrite).", err=True)
        raise SystemExit(ExitCode.USAGE)
    template = """\
# conflint configuration - https://github.com/conflint/conflint
# Keys are top-level here (in pyproject.toml, nest them under [tool.conflint]).

# fail-level = "error"              # error | warning | info
# require-example = true            # enforce a populated .env.example

# enable = { CL003 = "error" }      # raise a rule's severity
# disable = ["CL002", "CL009"]      # turn rules off

# ignore-names = ["CI=true", "NODE_ENV=*"]
# ignore-paths = ["scripts/**"]

# sources = ["dotenv", "docker-compose", "github-actions", "kubernetes", "terraform"]
# scanners = ["python", "javascript"]
"""
    try:
        target.write_text(template, encoding="utf-8")
    except OSError as exc:  # pragma: no cover
        click.echo(f"confl: cannot write {target}: {exc}", err=True)
        raise SystemExit(ExitCode.INTERNAL) from None
    click.echo(f"created {target}")
    click.echo("Next: run `confl check` or `confl sync`.")
    raise SystemExit(ExitCode.OK)


@main.command()
@click.option("--json", "as_json", is_flag=True, help="Emit machine-readable JSON.")
def version(as_json: bool) -> int:
    """Print the installed version."""

    if as_json:
        import json as _json

        click.echo(_json.dumps({"name": "conflint", "version": __version__}))
        raise SystemExit(ExitCode.OK)
    click.echo(f"confl {__version__}")
    raise SystemExit(ExitCode.OK)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _resolve_root(paths: Sequence[str]) -> Path:
    """Pick the analysis root from the first path argument."""
    if not paths:
        return Path.cwd()
    first = Path(paths[0])
    if first.is_dir():
        return first.resolve()
    return first.parent.resolve()


def _split_csv(values: Sequence[str]) -> tuple[str, ...]:
    items: list[str] = []
    for raw in values:
        for part in raw.split(","):
            part = part.strip()
            if part:
                items.append(part)
    return tuple(dict.fromkeys(items))


def _build_overrides(
    paths: Sequence[str],
    fail_level: str | None,
    no_color: bool,
    select_rules: Sequence[str] = (),
    ignore_rules: Sequence[str] = (),
    quiet: bool = False,
) -> dict[str, object]:
    """Build config overrides from CLI flags."""
    overrides: dict[str, object] = {}
    if paths:
        root = _resolve_root(paths)
        includes: list[str] = []
        for raw in paths:
            path = Path(raw)
            if path.is_dir():
                # Discovery is already rooted at the path; keep the default
                # include glob ("**/*") rather than emitting an absolute glob.
                continue
            try:
                rel = path.resolve().relative_to(root.resolve())
            except (ValueError, OSError):
                rel = path
            includes.append(str(rel).replace("\\", "/"))
        if includes:
            overrides["include"] = tuple(includes)
    if fail_level:
        overrides["fail-level"] = fail_level
    if no_color or os.environ.get("NO_COLOR"):
        overrides["color"] = False
    if quiet:
        overrides["quiet"] = True
    selected = tuple(x.upper() for x in _split_csv(select_rules))
    if selected:
        overrides["select"] = selected
    ignored = tuple(x.upper() for x in _split_csv(ignore_rules))
    if ignored:
        overrides["ignore"] = ignored
    return overrides


def _select_reporters(
    settings: Settings,
    flags: Sequence[str],
    as_json: bool,
    as_sarif: bool,
    as_github: bool,
) -> list[type[Reporter]]:
    """Resolve reporter flags/config into concrete reporter classes."""
    chosen: list[str] = []
    if as_json:
        chosen.append("json")
    if as_sarif:
        chosen.append("sarif")
    if as_github:
        chosen.append("github")
    if not chosen:
        for flag in flags:
            for part in flag.split(","):
                part = part.strip()
                if part:
                    chosen.append(part)
    if not chosen:
        for item in settings.reporters:
            for part in item.split(","):
                part = part.strip()
                if part:
                    chosen.append(part)
    unique = list(dict.fromkeys(chosen))
    return [_REPORTERS[name] for name in unique if name in _REPORTERS]


def _emit(
    reporter_classes: Sequence[type[Reporter]],
    report: Report,
    settings: Settings,
    output: str | None,
) -> None:
    rendered = [(cls.name, cls().render(report, settings)) for cls in reporter_classes]
    if output is not None and len(rendered) == 1:
        path = Path(output)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(rendered[0][1], encoding="utf-8")
        except OSError as exc:  # pragma: no cover
            click.echo(f"confl: cannot write {path}: {exc}", err=True)
        return
    for _, text in rendered:
        click.echo(text, nl=text.endswith("\n"))


def _autofix(analyzer: Analyzer, settings: Settings) -> None:
    """Apply safe, lossless auto-fixes.

    Currently resolves CL009 (undocumented keys) by rewriting the example file.
    All fixes are deterministic and never touch real configuration values.
    """

    if not settings.require_example:
        return
    model = analyzer.collect()
    content = build_example(model, settings)
    target = default_example_file(settings.root, settings)
    if target.is_file() and read_text(target).replace("\r\n", "\n") == content:
        return
    target.write_bytes(content.encode("utf-8"))


if __name__ == "__main__":  # pragma: no cover
    main()
