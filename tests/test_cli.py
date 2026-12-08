"""CLI tests via Click's CliRunner."""

from __future__ import annotations

from click.testing import CliRunner

from conflint.cli import main


def _run(args, monkeypatch, cwd):
    monkeypatch.chdir(cwd)
    return CliRunner().invoke(main, args, catch_exceptions=False)


class TestCheck:
    def test_exit_codes_and_summary(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
                ".env": "UNUSED=1\n",
            },
        )
        result = _run(["check", str(tmp_path)], monkeypatch, ".")
        assert result.exit_code == 1
        assert "files checked" in result.output
        assert "CL001" in result.output

    def test_clean_exit_zero(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.getenv('OK')\n",
                ".env": "OK=1\n",
                ".env.example": "OK=1\n",
            },
        )
        result = _run(["check", str(tmp_path)], monkeypatch, ".")
        assert result.exit_code == 0
        assert "No configuration issues found" in result.output

    def test_json_flag(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
                ".env": "X=1\n",
            },
        )
        result = _run(["check", "--json", str(tmp_path)], monkeypatch, ".")
        assert result.exit_code == 1
        assert result.output.strip().startswith("{")

    def test_fail_level_overrides_exit(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.getenv('MISSING_OPTIONAL')\n",
                ".env": "UNUSED=1\n",
            },
        )
        result = _run(["check", "--fail-level", "error", str(tmp_path)], monkeypatch, ".")
        # Only warning/info-level findings exist -> no failures, exit 0.
        assert result.exit_code == 0

    def test_empty_project_passes(self, tmp_path, monkeypatch):
        result = _run(["check", str(tmp_path)], monkeypatch, ".")
        assert result.exit_code == 0

    def test_select_rules_filters_findings(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
                ".env": "UNUSED=1\n",
            },
        )
        result = _run(["check", str(tmp_path), "--select", "CL001"], monkeypatch, ".")
        assert result.exit_code == 1
        assert "CL001" in result.output
        assert "CL002" not in result.output

    def test_ignore_rules_filters_findings(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
                ".env": "UNUSED=1\n",
            },
        )
        result = _run(["check", str(tmp_path), "--ignore", "CL001"], monkeypatch, ".")
        assert result.exit_code == 0
        assert "CL001" not in result.output

    def test_exit_zero_forces_success(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
            },
        )
        result = _run(["check", str(tmp_path), "--exit-zero"], monkeypatch, ".")
        assert result.exit_code == 0
        assert "CL001" in result.output

    def test_format_alias_for_report(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.getenv('OK')\n",
                ".env": "OK=1\n",
                ".env.example": "OK=\n",
            },
        )
        result = _run(["check", str(tmp_path), "--format", "json"], monkeypatch, ".")
        assert result.exit_code == 0
        assert '"findings"' in result.output

    def test_quiet_suppresses_summary(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
            },
        )
        result = _run(["check", str(tmp_path), "--quiet"], monkeypatch, ".")
        assert result.exit_code == 1
        assert "CL001" in result.output
        assert "files checked" not in result.output

    def test_no_color_env_disables_color(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.environ['MISSING']\n"})
        monkeypatch.setenv("NO_COLOR", "1")
        result = _run(["check", str(tmp_path)], monkeypatch, ".")
        assert result.exit_code == 1
        assert "CL001" in result.output

    def test_verbose_flag_runs(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {"app.py": "import os\nx=os.getenv('OK')\n", ".env": "OK=1\n", ".env.example": "OK=\n"},
        )
        result = _run(["check", str(tmp_path), "--verbose"], monkeypatch, ".")
        assert result.exit_code == 0

    def test_unknown_rule_id_errors(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {"app.py": "import os\nx=os.getenv('A')\n", ".env": "A=1\n", ".env.example": "A=\n"},
        )
        result = _run(["check", str(tmp_path), "--select", "CL999"], monkeypatch, ".")
        assert result.exit_code == 2
        assert "unknown rule id" in result.output

    def test_rule_selection_case_insensitive(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
                ".env": "UNUSED=1\n",
            },
        )
        result = _run(["check", str(tmp_path), "--select", "cl001"], monkeypatch, ".")
        assert result.exit_code == 1
        assert "CL001" in result.output
        assert "CL002" not in result.output

    def test_warns_when_no_files_scanned(self, tmp_path, monkeypatch):
        result = _run(["check", str(tmp_path)], monkeypatch, ".")
        assert result.exit_code == 0
        assert "No files were scanned" in result.output
        assert "Tip:" in result.output

    def test_no_config_ignores_config_file(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.environ['MISSING']\n",
                ".env": "UNUSED=1\n",
                "conflint.toml": 'select = ["CL002"]\n',
            },
        )
        # config would select only CL002, but --no-config should ignore it
        result = _run(["check", str(tmp_path), "--no-config"], monkeypatch, ".")
        assert result.exit_code == 1
        assert "CL001" in result.output


class TestOtherCommands:
    def test_rules(self, monkeypatch):
        result = _run(["rules"], monkeypatch, ".")
        assert result.exit_code == 0
        assert "CL001" in result.output
        assert "CL009" in result.output

    def test_init_creates_template(self, tmp_path, monkeypatch):
        result = _run(["init"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert (tmp_path / "conflint.toml").exists()

    def test_init_refuses_overwrite(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"conflint.toml": "x"})
        result = _run(["init"], monkeypatch, tmp_path)
        assert result.exit_code == 2

    def test_sync_creates_example(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.getenv('A')\n"})
        result = _run(["sync"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert (tmp_path / ".env.example").exists()

    def test_sync_dry_run_no_write(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.getenv('A')\n"})
        result = _run(["sync", "--dry-run"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert "A=" in result.output
        assert not (tmp_path / ".env.example").exists()

    def test_sync_output_creates_parent_dirs(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.getenv('A')\n"})
        out = tmp_path / "nested" / "dir" / ".env.example"
        result = _run(["sync", "--output", str(out)], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert out.exists()
        assert "A=" in out.read_text(encoding="utf-8")

    def test_sync_check_fails_when_out_of_date(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.getenv('A')\n"})
        result = _run(["sync", "--check"], monkeypatch, tmp_path)
        assert result.exit_code == 1
        assert "out of date" in result.output
        assert "Run `confl sync`" in result.output
        assert not (tmp_path / ".env.example").exists()

    def test_sync_check_passes_when_up_to_date(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx=os.getenv('A')\n",
                ".env.example": "A=\n",
            },
        )
        # normalize to what build_example produces
        result = _run(["sync"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        result = _run(["sync", "--check"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert "up to date" in result.output

    def test_explain_known_key(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.getenv('HOST')\n",
                ".env": "HOST=localhost\n",
            },
        )
        result = _run(["explain", "HOST"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert "localhost" in result.output
        assert "place(s)" in result.output

    def test_explain_unknown_key(self, tmp_path, monkeypatch):
        result = _run(["explain", "NOPE"], monkeypatch, tmp_path)
        assert result.exit_code == 1
        assert "not used or defined" in result.output

    def test_version(self, monkeypatch):
        result = _run(["version"], monkeypatch, ".")
        assert result.exit_code == 0
        assert result.output.startswith("confl")

    def test_explain_json_output(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.getenv('HOST')\n",
                ".env": "HOST=localhost\n",
            },
        )
        result = _run(["explain", "HOST", "--json"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert '"name": "HOST"' in result.output
        assert '"found": true' in result.output.lower() or '"found": true' in result.output
        assert '"usages"' in result.output
        assert '"entries"' in result.output

    def test_rules_shows_fixable_column(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(main, ["rules"], catch_exceptions=False)
        assert result.exit_code == 0
        assert "Fix" in result.output
        assert "rules" in result.output.lower()

    def test_version_json(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(main, ["version", "--json"], catch_exceptions=False)
        assert result.exit_code == 0
        assert '"version"' in result.output
        assert '"conflint"' in result.output

    def test_explain_no_config_ignores_config(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx = os.getenv('HOST')\n",
                ".env": "HOST=localhost\n",
                "conflint.toml": 'select = ["CL002"]\n',
            },
        )
        result = _run(["explain", "HOST", "--no-config"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert "HOST" in result.output

    def test_sync_no_config_flag(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path,
            {
                "app.py": "import os\nx=os.getenv('A')\n",
                "conflint.toml": 'example-files = [".env.sample"]\n',
            },
        )
        # with --no-config, default example file should be used (.env.example)
        result = _run(["sync", "--no-config"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert (tmp_path / ".env.example").exists()

    def test_explain_unknown_json(self, tmp_path, monkeypatch):
        (tmp_path / "app.py").write_text("x=1\n")
        result = _run(["explain", "NOPE", "--json"], monkeypatch, tmp_path)
        assert result.exit_code == 1
        assert '"found": false' in result.output.lower() or '"found": false' in result.output

    def test_output_creates_parent_dirs(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.environ['MISSING']\n"})
        out = tmp_path / "reports" / "out.json"
        result = _run(["check", str(tmp_path), "--json", "--output", str(out)], monkeypatch, ".")
        assert result.exit_code == 1
        assert out.exists()
        assert '"findings"' in out.read_text(encoding="utf-8")

    def test_quiet_does_not_affect_json(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.environ['MISSING']\n"})
        result = _run(["check", str(tmp_path), "--json", "--quiet"], monkeypatch, ".")
        assert result.exit_code == 1
        assert '"findings"' in result.output
        assert '"rule": "CL001"' in result.output

    def test_explain_respects_no_color(self, tmp_path, write_files, monkeypatch):
        write_files(
            tmp_path, {"app.py": "import os\nx=os.getenv('HOST')\n", ".env": "HOST=localhost\n"}
        )
        monkeypatch.setenv("NO_COLOR", "1")
        result = _run(["explain", "HOST"], monkeypatch, tmp_path)
        assert result.exit_code == 0
        assert "HOST" in result.output

    def test_sync_check_output_path(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.getenv('A')\n"})
        out = tmp_path / "custom.env.example"
        result = _run(["sync", "--check", "--output", str(out)], monkeypatch, tmp_path)
        assert result.exit_code == 1
        assert "out of date" in result.output

    def test_rules_json_output(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(main, ["rules", "--json"], catch_exceptions=False)
        assert result.exit_code == 0
        assert '"id": "CL001"' in result.output
        assert '"fixable"' in result.output

    def test_version_plain(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(main, ["version"], catch_exceptions=False)
        assert result.exit_code == 0
        assert result.output.startswith("confl ")

    def test_check_invalid_config_path_errors(self, tmp_path, monkeypatch):
        (tmp_path / "app.py").write_text("x=1\n")
        result = CliRunner().invoke(
            main, ["check", str(tmp_path), "--config", "missing.toml"], catch_exceptions=False
        )
        assert result.exit_code == 2
        assert "confl:" in result.output

    def test_init_creates_config(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        result = CliRunner().invoke(main, ["init"], catch_exceptions=False)
        assert result.exit_code == 0
        assert (tmp_path / "conflint.toml").exists()

    def test_init_refuses_overwrite_without_force(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "conflint.toml").write_text("# existing\n", encoding="utf-8")
        result = CliRunner().invoke(main, ["init"], catch_exceptions=False)
        assert result.exit_code == 2
        assert "already exists" in result.output

    def test_init_force_overwrites(self, monkeypatch, tmp_path):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "conflint.toml").write_text("# existing\n", encoding="utf-8")
        result = CliRunner().invoke(main, ["init", "--force"], catch_exceptions=False)
        assert result.exit_code == 0
        assert "created" in result.output

    def test_sync_reports_unchanged(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"app.py": "import os\nx=os.getenv('A')\n"})
        r1 = _run(["sync"], monkeypatch, tmp_path)
        assert r1.exit_code == 0
        r2 = _run(["sync"], monkeypatch, tmp_path)
        assert r2.exit_code == 0
        assert "unchanged:" in r2.output


class TestConfigErrors:
    def test_invalid_config_is_fatal(self, tmp_path, write_files, monkeypatch):
        write_files(tmp_path, {"conflint.toml": "bogus = true\n"})
        result = _run(["check", str(tmp_path)], monkeypatch, ".")
        assert result.exit_code == 2
        assert "bogus" in result.output
