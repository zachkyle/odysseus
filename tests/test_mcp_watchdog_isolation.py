"""One hung MCP server must not stop the watchdog from checking the rest."""
import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

from src import mcp_manager
from src.mcp_manager import McpManager


def _row(sid):
    return SimpleNamespace(id=sid, name=sid, transport="http", command=None,
                           args=None, env=None, url="http://x/mcp")


def _manager(monkeypatch, *ids):
    db = MagicMock()
    db.query.return_value.filter.return_value.all.return_value = [_row(i) for i in ids]
    monkeypatch.setattr(mcp_manager, "SessionLocal", lambda: db)
    m = McpManager()
    monkeypatch.setattr(McpManager, "_WATCHDOG_REMOTE_LIMIT_S", 0.1)
    return m


def test_server_that_ignores_cancellation_does_not_block_others(monkeypatch):
    m = _manager(monkeypatch, "stuck", "healthy")
    release, pings = None, []

    async def go():
        nonlocal release
        release = asyncio.Event()

        async def stubborn():
            while not release.is_set():
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    pass

        async def ping():
            pings.append("healthy")

        m._sessions = {"stuck": SimpleNamespace(send_ping=stubborn),
                       "healthy": SimpleNamespace(send_ping=ping)}
        await asyncio.wait_for(m.ensure_connections_alive(), timeout=2)
        await asyncio.wait_for(m.ensure_connections_alive(), timeout=2)
        fails = m._watchdog_state["stuck"]["fails"]
        release.set()
        await asyncio.sleep(0.05)
        return fails

    assert asyncio.run(go()) == 1
    assert pings == ["healthy", "healthy"]


def test_dropped_server_is_still_reconnected(monkeypatch):
    m = _manager(monkeypatch, "gone")
    calls = []

    async def connect(srv):
        calls.append(srv.id)
        return True

    m._connect_with_timeout = connect
    asyncio.run(m.ensure_connections_alive())
    assert calls == ["gone"]
    assert m._watchdog_state["gone"]["fails"] == 0


def test_failed_reconnect_backs_off(monkeypatch):
    m = _manager(monkeypatch, "down")
    calls = []

    async def connect(srv):
        calls.append(srv.id)
        return False

    m._connect_with_timeout = connect

    async def go():
        await m.ensure_connections_alive()
        await m.ensure_connections_alive()

    asyncio.run(go())
    assert calls == ["down"]


def test_new_connect_replaces_one_that_ignores_cancellation(monkeypatch):
    m = McpManager()
    real_wait = asyncio.wait
    monkeypatch.setattr(mcp_manager.asyncio, "wait",
                        lambda tasks, timeout=None: real_wait(tasks, timeout=min(timeout, 0.1)))

    async def go():
        release = asyncio.Event()

        async def stubborn():
            while not release.is_set():
                try:
                    await release.wait()
                except asyncio.CancelledError:
                    pass

        m._connect_tasks["s"] = asyncio.create_task(stubborn())
        await asyncio.sleep(0)

        async def ok(server_id, name, url):
            return True

        m._connect_http = ok
        result = await asyncio.wait_for(m._start_http_connect("s", "s", "http://x"), timeout=2)
        release.set()
        return result

    assert asyncio.run(go()) is True


def test_self_cancelled_check_backs_off_and_others_continue(monkeypatch):
    m = _manager(monkeypatch, "dropped", "healthy")
    calls = []

    async def connect(srv):
        calls.append(srv.id)
        if srv.id == "dropped":
            raise asyncio.CancelledError()
        return True

    m._connect_with_timeout = connect

    async def go():
        await m.ensure_connections_alive()
        await m.ensure_connections_alive()

    asyncio.run(go())
    assert calls == ["dropped", "healthy", "healthy"]
    assert m._watchdog_state["dropped"]["fails"] == 1


def test_connect_cancelled_by_its_transport_is_an_error_not_a_cancellation():
    m = McpManager()

    async def dropped(server_id, name, url):
        raise asyncio.CancelledError()

    m._connect_http = dropped
    assert asyncio.run(m._start_http_connect("s", "s", "http://x")) is False
    assert m._connections["s"]["status"] == "error"
