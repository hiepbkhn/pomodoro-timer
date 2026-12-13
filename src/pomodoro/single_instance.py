"""Single-instance enforcement over a local socket (named pipe on Windows)."""

from __future__ import annotations

import logging
import os
import re
from typing import Final

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

log = logging.getLogger(__name__)

CONNECT_TIMEOUT_MS: Final[int] = 200
SERVER_PREFIX: Final[str] = "PomodoroTimer"

_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


def server_name() -> str:
    """Per-user pipe name so two Windows accounts do not collide."""
    user = os.environ.get("USERNAME") or os.environ.get("USER") or "default"
    return f"{SERVER_PREFIX}-{_SAFE.sub('_', user)}"


class SingleInstance(QObject):
    """Listens for other launches and asks the running instance to come forward."""

    activated = pyqtSignal()  # type: ignore[call-arg]

    def __init__(self, name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)  # type: ignore[arg-type]
        self._name = name or server_name()
        self._server = QLocalServer(self)
        self._server.newConnection.connect(self._on_connection)

    @property
    def name(self) -> str:
        return self._name

    def try_start(self) -> bool:
        """Return ``True`` when this process is the primary instance.

        A secondary process pokes the primary and returns ``False``.
        """
        if self._notify_primary():
            log.info("Another instance is already running; handing over")
            return False

        QLocalServer.removeServer(self._name)
        if self._server.listen(self._name):
            return True
        # A stale socket may still exist; one retry after removing it.
        QLocalServer.removeServer(self._name)
        if self._server.listen(self._name):
            return True
        log.error("Could not listen on %s: %s", self._name, self._server.errorString())
        # Failing open is better than refusing to start.
        return True

    def close(self) -> None:
        if self._server.isListening():
            self._server.close()
            QLocalServer.removeServer(self._name)

    # -- internals ---------------------------------------------------------

    def _notify_primary(self) -> bool:
        socket = QLocalSocket(self)
        socket.connectToServer(self._name)
        if not socket.waitForConnected(CONNECT_TIMEOUT_MS):
            return False
        socket.write(b"show\n")
        socket.flush()
        socket.waitForBytesWritten(CONNECT_TIMEOUT_MS)
        socket.disconnectFromServer()
        return True

    def _on_connection(self) -> None:
        while self._server.hasPendingConnections():
            socket = self._server.nextPendingConnection()
            if socket is None:
                continue
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(socket.deleteLater)
            if socket.bytesAvailable():
                self._read(socket)

    def _read(self, socket: QLocalSocket) -> None:
        payload = bytes(socket.readAll()).decode("utf-8", "replace").strip()
        if payload:
            log.debug("primary received %r", payload)
        socket.write(b"ok\n")
        socket.flush()
        self.activated.emit()
