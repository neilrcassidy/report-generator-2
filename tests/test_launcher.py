"""The launcher (__main__): a second start only opens the browser; a busy port is avoided."""

import socket
from contextlib import closing

import pytest

import report_generator.__main__ as launcher


def test_app_already_running_means_no_new_server(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(launcher, "already_running", lambda host, port: True)
    assert launcher.choose_port("127.0.0.1", 8000) is None


def test_free_port_is_used_as_is(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(launcher, "already_running", lambda host, port: False)
    port = launcher.free_port("127.0.0.1")
    assert launcher.choose_port("127.0.0.1", port) == port


def test_port_held_by_another_program_moves_to_a_free_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(launcher, "already_running", lambda host, port: False)
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as other:
        other.bind(("127.0.0.1", 0))
        other.listen()
        busy = other.getsockname()[1]
        chosen = launcher.choose_port("127.0.0.1", busy)
    assert chosen is not None and chosen != busy


def test_already_running_is_false_when_nothing_answers() -> None:
    assert launcher.already_running("127.0.0.1", launcher.free_port("127.0.0.1")) is False


def test_second_start_only_opens_the_browser(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(launcher, "already_running", lambda host, port: True)
    monkeypatch.setattr(launcher.webbrowser, "open", opened.append)
    monkeypatch.setattr(launcher, "create_app", lambda s: pytest.fail("started a second server"))
    launcher.main()
    assert opened == ["http://127.0.0.1:8000/"]
