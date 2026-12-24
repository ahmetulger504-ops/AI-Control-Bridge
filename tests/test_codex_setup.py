import os
import stat
import tomllib
from codecs import BOM_UTF8
from pathlib import Path, PureWindowsPath

import pytest

from aicontrolbridge.codex_setup import confirm_real, save_config, update_config


def parse(data):
    return tomllib.loads(data.decode("utf-8-sig"))


def test_preserves_existing_servers_and_settings():
    before = b'model = "existing"\r\n\r\n[mcp_servers.other]\r\ncommand = "test"\r\n'
    exe = Path("/apps/Bridge/aicb.exe")
    result = update_config(before, exe, "simulate")
    assert result.startswith(before)
    parsed = parse(result)
    assert parsed["mcp_servers"].pop("ai-control-bridge-windows")["args"][-1] == "--dry-run"
    assert parsed == parse(before)
    assert update_config(result, exe, "simulate") == result
    real = update_config(result, exe, "real")
    entry = parse(real)["mcp_servers"]["ai-control-bridge-windows"]
    assert entry["args"] == ["serve", "--max-hold-seconds", "10", "--confirm-real"]
    assert "hold_key" in entry["enabled_tools"]
    assert "type_text" not in entry["enabled_tools"]
    assert update_config(real, exe, "remove") == before


def test_existing_foreign_configuration_is_not_replaced():
    before = b'[mcp_servers.ai-control-bridge-windows]\ncommand = "someone-else"\n'
    with pytest.raises(ValueError, match="already has"):
        update_config(before, Path("/apps/aicb.exe"), "simulate")


def test_changed_entry_is_not_overwritten():
    exe = Path("/apps/aicb.exe")
    result = update_config(b"", exe, "simulate").replace(b"hold_key", b"custom")
    with pytest.raises(ValueError, match="edited"):
        update_config(result, exe, "remove")


@pytest.mark.parametrize("before", [
    b"\xef\xbb\xbf", b"model = 'example'", b"# unrelated comment\n",
    b'# BEGIN AI Control Bridge Windows setup\n', b'not-toml[\n',
])
def test_preserves_independent_data_or_fails_closed(before):
    if before.startswith((b"# BEGIN", b"not-toml")):
        with pytest.raises(ValueError):
            update_config(before, Path("/apps/aicb.exe"), "simulate")
    else:
        result = update_config(before, Path("/apps/${HOME} İ 🎮/aicb.exe"), "simulate")
        assert "ai-control-bridge-windows" in parse(result)["mcp_servers"]
        assert result.startswith(before)


def test_save_creates_backup_only_for_changes(tmp_path):
    path = tmp_path / "config.toml"
    path.write_bytes(b'model = "before"\n')
    assert save_config(path, Path("/apps/aicb.exe"), "simulate")
    backups = list(tmp_path.glob("config.toml.bridge-backup-*"))
    assert [backup.read_bytes() for backup in backups] == [b'model = "before"\n']
    assert not save_config(path, Path("/apps/aicb.exe"), "simulate")
    assert list(tmp_path.glob("config.toml.bridge-backup-*")) == backups



@pytest.mark.skipif(os.name != "posix", reason="POSIX file permission bits")
def test_config_backup_is_private_even_with_a_permissive_umask(tmp_path):
    path = tmp_path / "config.toml"
    original = b"# settings may contain private values\n"
    path.write_bytes(original)
    previous = os.umask(0)
    try:
        assert save_config(path, Path("/apps/aicb.exe"), "simulate")
    finally:
        os.umask(previous)
    (backup,) = tmp_path.glob("config.toml.bridge-backup-*")
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert backup.read_bytes() == original


def test_real_permission_fails_closed_off_windows(monkeypatch):
    monkeypatch.setattr("aicontrolbridge.codex_setup.sys.platform", "linux")
    assert confirm_real() is False


@pytest.mark.parametrize(("frozen", "flags", "approved", "dry_run", "limit"), [
    (True, [], False, True, 30.0),
    (True, ["--confirm-real"], False, True, 10.0),
    (True, ["--confirm-real"], True, False, 10.0),
    (False, ["--dry-run"], True, True, 30.0),
])
def test_cli_requires_local_confirmation_for_bundled_real_mode(
    monkeypatch, frozen, flags, approved, dry_run, limit,
):
    from aicontrolbridge.cli import main

    calls = []
    monkeypatch.setattr("sys.argv", ["aicb", "serve", *flags])
    monkeypatch.setattr("sys.frozen", frozen, raising=False)
    monkeypatch.setattr("aicontrolbridge.codex_setup.confirm_real", lambda: approved)
    monkeypatch.setattr("aicontrolbridge.server.main", lambda **kwargs: calls.append(kwargs))
    main()
    assert calls == [{"dry_run": dry_run, "max_hold_seconds": limit}]


@pytest.mark.parametrize("payload", [b"", b"\n", b'model = "existing"\r\n'])
def test_bom_config_survives_reconfigure_and_remove(tmp_path, payload):
    exe = Path("/apps/aicb.exe")
    path = tmp_path / "config.toml"
    original = BOM_UTF8 + payload
    path.write_bytes(original)
    assert save_config(path, exe, "simulate")
    assert path.read_bytes().startswith(original)
    assert not save_config(path, exe, "simulate")
    assert save_config(path, exe, "real")
    entry = parse(path.read_bytes())["mcp_servers"]["ai-control-bridge-windows"]
    assert entry["args"][-1] == "--confirm-real"
    assert save_config(path, exe, "remove")
    assert path.read_bytes() == original


def test_reconfigure_when_marker_immediately_follows_bom():
    exe = Path("/apps/aicb.exe")
    existing = BOM_UTF8 + update_config(b"", exe, "simulate")
    assert update_config(existing, exe, "simulate") == existing
    assert update_config(existing, exe, "remove") == BOM_UTF8



@pytest.mark.parametrize("mode", ["simulate", "real", "remove"])
@pytest.mark.parametrize("value", [b'"private-example"', b'["private-example"]', b'42'])
def test_invalid_server_table_reports_safe_error_without_writing(tmp_path, mode, value):
    path = tmp_path / "config.toml"
    original = BOM_UTF8 + b"mcp_servers = " + value + b"\r\n"
    path.write_bytes(original)
    with pytest.raises(ValueError, match="must define mcp_servers as a TOML table") as error:
        save_config(path, Path("/apps/aicb.exe"), mode)
    assert "private-example" not in str(error.value)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("mode", ["simulate", "real", "remove"])
def test_large_existing_config_is_not_changed_or_backed_up(tmp_path, mode):
    path = tmp_path / "config.toml"
    original = b"#" + b"a" * 1_048_576
    path.write_bytes(original)
    with pytest.raises(ValueError, match="exceed the installer's 1 MiB limit"):
        save_config(path, Path("/apps/aicb.exe"), mode)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_connection_is_not_added_if_result_would_exceed_limit(tmp_path):
    path = tmp_path / "config.toml"
    original = b"#" + b"a" * (1_048_576 - 2) + b"\n"
    path.write_bytes(original)
    with pytest.raises(ValueError, match="updated Codex settings would exceed"):
        save_config(path, Path("/apps/aicb.exe"), "simulate")
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_oversized_concurrent_edit_is_preserved_and_temp_is_removed(tmp_path, monkeypatch):
    import os

    path = tmp_path / "config.toml"
    original = b"# before\n"
    concurrent = b"#" + b"a" * 1_048_576
    path.write_bytes(original)
    fsync = os.fsync

    def change_config(fd):
        fsync(fd)
        path.write_bytes(concurrent)

    monkeypatch.setattr("aicontrolbridge.codex_setup.os.fsync", change_config)
    with pytest.raises(ValueError, match="exceed the installer's 1 MiB limit"):
        save_config(path, Path("/apps/aicb.exe"), "simulate")
    assert path.read_bytes() == concurrent
    assert not list(tmp_path.glob(".bridge-*"))
    assert [backup.read_bytes() for backup in tmp_path.glob("config.toml.bridge-backup-*")] == [
        original,
    ]


@pytest.mark.parametrize("kind", ["link", "dangling link", "directory"])
def test_nonregular_config_is_not_replaced(tmp_path, kind):
    path = tmp_path / "config.toml"
    target = tmp_path / "managed.toml"
    if kind == "directory":
        path.mkdir()
    else:
        if kind == "link":
            target.write_bytes(b'# managed settings\n')
        try:
            path.symlink_to(target)
        except OSError:
            pytest.skip("This runner cannot create symlinks.")
        original_link = path.readlink()
    with pytest.raises(ValueError, match="must be a regular file"):
        save_config(path, Path("/apps/aicb.exe"), "simulate")
    if kind == "directory":
        assert path.is_dir() and not path.is_symlink()
    else:
        assert path.is_symlink() and path.readlink() == original_link
        if kind == "link":
            assert target.read_bytes() == b'# managed settings\n'
        else:
            assert not target.exists()
    assert not list(tmp_path.glob("config.toml.bridge-backup-*"))


def test_concurrent_replacement_by_link_is_preserved(tmp_path, monkeypatch):
    path = tmp_path / "config.toml"
    target = tmp_path / "managed.toml"
    original = b"# information maintained elsewhere\n"
    path.write_bytes(original)
    target.write_bytes(original)
    prepared_link = tmp_path / "prepared-link"
    try:
        prepared_link.symlink_to(target)
    except OSError:
        pytest.skip("This runner cannot create symlinks.")
    original_link = prepared_link.readlink()
    fsync = os.fsync

    def replace_config_with_link(fd):
        fsync(fd)
        prepared_link.replace(path)

    monkeypatch.setattr("aicontrolbridge.codex_setup.os.fsync", replace_config_with_link)
    with pytest.raises(ValueError, match="must be a regular file"):
        save_config(path, Path("/apps/aicb.exe"), "simulate")
    assert path.is_symlink() and path.readlink() == original_link
    assert target.read_bytes() == original
    assert not list(tmp_path.glob(".bridge-*"))


@pytest.mark.parametrize("bom", [b"", BOM_UTF8])
def test_crlf_config_retains_line_endings_across_setup_and_removal(bom):
    exe = Path("/apps/aicb.exe")
    before = bom + b'model = "example"\r\n[mcp_servers.other]\r\ncommand = "test"\r\n'
    for mode in ("simulate", "real"):
        result = update_config(before, exe, mode)
        assert result.startswith(before)
        assert b"\n" not in result.replace(b"\r\n", b"")
        assert update_config(result, exe, "remove") == before
        assert update_config(result, exe, mode) == result

    legacy = before + update_config(b"", exe, "simulate")
    converted = update_config(legacy, exe, "simulate")
    assert b"\n" not in converted.replace(b"\r\n", b"")
    assert update_config(converted, exe, "remove") == before


@pytest.mark.parametrize("mode", ["simulate", "real", "remove"])
@pytest.mark.parametrize(("original", "diagnosis"), [
    (b'# private-example\n\xff', "not valid UTF-8"),
    (BOM_UTF8 + b'private-example = "unterminated', "invalid TOML syntax"),
])
def test_setup_explains_unreadable_config_without_exposing_contents(
    tmp_path, mode, original, diagnosis,
):
    path = tmp_path / "config.toml"
    path.write_bytes(original)
    with pytest.raises(ValueError, match=diagnosis) as error:
        save_config(path, Path("/apps/aicb.exe"), mode)
    assert type(error.value) is ValueError
    assert "private-example" not in str(error.value)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_windows_unicode_install_path_round_trips():
    exe = PureWindowsPath(
        "C:/Users/Türkçe Kullanıcı/AppData/Local/Programs/AI Control Bridge/aicb.exe",
    )
    before = BOM_UTF8 + b'# unrelated\r\n[mcp_servers.other]\r\ncommand = "other"\r\n'
    result = update_config(before, exe, "simulate")
    entry = parse(result)["mcp_servers"]["ai-control-bridge-windows"]
    assert entry["command"] == exe.as_posix()
    assert entry["cwd"] == exe.parent.as_posix()
    assert entry["args"] == ["serve", "--max-hold-seconds", "10", "--dry-run"]
    assert result.startswith(before)
    assert b"\n" not in result.replace(b"\r\n", b"")
    assert update_config(result, exe, "remove") == before


@pytest.mark.parametrize(("language", "turkish"), [
    ("tr_TR", True), ("Turkish_Turkey", True), ("tr-TR", True),
    ("en_US", False), ("de_DE", False), (None, False),
])
def test_setup_language_matches_local_locale(monkeypatch, language, turkish):
    from aicontrolbridge.codex_setup import _EN, _TR, _ui_text

    monkeypatch.setattr("aicontrolbridge.codex_setup.locale.getlocale", lambda: (language, None))
    messages = _ui_text()
    assert messages is (_TR if turkish else _EN)
    assert _EN.keys() == _TR.keys()
    assert "10" in messages["consent"]
    assert all(messages.values())


def test_unknown_setup_locale_falls_back_to_english(monkeypatch):
    from aicontrolbridge.codex_setup import _EN, _ui_text

    def fail():
        raise ValueError("Unknown locale")

    monkeypatch.setattr("aicontrolbridge.codex_setup.locale.getlocale", fail)
    assert _ui_text() is _EN


@pytest.mark.parametrize("language", ["tr_TR", "en_US"])
@pytest.mark.parametrize("approved", [False, True])
def test_localized_consent_still_requires_explicit_yes(monkeypatch, language, approved):
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock

    from aicontrolbridge.codex_setup import _ui_text

    monkeypatch.setattr("aicontrolbridge.codex_setup.locale.getlocale", lambda: (language, None))
    monkeypatch.setattr("aicontrolbridge.codex_setup.sys.platform", "win32")
    root = Mock()
    prompt = Mock(return_value=approved)
    messagebox = SimpleNamespace(askyesno=prompt, NO="no")
    tk = SimpleNamespace(Tk=lambda: root, messagebox=messagebox, TclError=RuntimeError)
    monkeypatch.setitem(sys.modules, "tkinter", tk)

    assert confirm_real() is approved
    prompt.assert_called_once_with(
        "AI Control Bridge", _ui_text()["consent"], default="no", parent=root,
    )
    root.destroy.assert_called_once()


@pytest.mark.parametrize(("choice", "approved", "expected"), [
    (None, False, None),
    ("simulation", False, "--dry-run"),
    ("real", False, None),
    ("real", True, "--confirm-real"),
])
def test_turkish_setup_buttons_keep_consent_and_config_isolated(
    monkeypatch, tmp_path, choice, approved, expected,
):
    import sys
    from types import SimpleNamespace
    from unittest.mock import Mock

    from aicontrolbridge.codex_setup import _TR, launch_setup

    exe = tmp_path / "aicb.exe"
    exe.touch()
    settings = tmp_path / "codex"
    settings.mkdir()
    config = settings / "config.toml"
    original = b'[mcp_servers.unrelated]\ncommand = "keep"\n'
    config.write_bytes(original)
    monkeypatch.setenv("CODEX_HOME", str(settings))
    monkeypatch.setattr("aicontrolbridge.codex_setup.sys.platform", "win32")
    monkeypatch.setattr("sys.frozen", True, raising=False)
    monkeypatch.setattr("sys.executable", str(exe))
    monkeypatch.setattr("aicontrolbridge.codex_setup.locale.getlocale", lambda: ("tr_TR", None))

    buttons = {}
    root = Mock()

    def button(frame, *, text, command):
        buttons[text] = command
        return Mock()

    def mainloop():
        assert set(buttons) == {_TR[key] for key in ("simulation", "real", "remove")}
        if choice:
            buttons[_TR[choice]]()

    root.mainloop.side_effect = mainloop
    prompt = Mock(return_value=approved)
    messagebox = SimpleNamespace(askyesno=prompt, NO="no", showinfo=Mock(), showerror=Mock())
    ttk = SimpleNamespace(Frame=Mock(), Label=Mock(), Button=button)
    tk = SimpleNamespace(Tk=lambda: root, messagebox=messagebox, ttk=ttk)
    monkeypatch.setitem(sys.modules, "tkinter", tk)

    launch_setup()

    if choice == "real":
        prompt.assert_called_once_with(
            _TR["enable_title"], _TR["enable"], default="no", parent=root,
        )
    else:
        prompt.assert_not_called()
    if expected is None:
        assert config.read_bytes() == original
        assert list(settings.iterdir()) == [config]
    else:
        servers = parse(config.read_bytes())["mcp_servers"]
        assert servers["unrelated"] == {"command": "keep"}
        assert servers["ai-control-bridge-windows"]["args"][-1] == expected
        assert list(settings.glob("config.toml.bridge-backup-*"))
