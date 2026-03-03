from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstanceGuard(QObject):
    show_requested = Signal()

    def __init__(self, key: str):
        super().__init__()
        self._key = key
        self._server: QLocalServer | None = None
        self._secondary = self._notify_existing_instance()
        if not self._secondary:
            self._start_server()

    @property
    def is_secondary(self) -> bool:
        return self._secondary

    def _notify_existing_instance(self) -> bool:
        sock = QLocalSocket()
        sock.connectToServer(self._key)
        if not sock.waitForConnected(150):
            return False
        try:
            sock.write(b"show")
            sock.flush()
            sock.waitForBytesWritten(150)
        finally:
            sock.disconnectFromServer()
        return True

    def _start_server(self) -> None:
        QLocalServer.removeServer(self._key)
        server = QLocalServer(self)
        if not server.listen(self._key):
            # Try one more time in case of stale socket name.
            QLocalServer.removeServer(self._key)
            server.listen(self._key)
        server.newConnection.connect(self._on_new_connection)
        self._server = server

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if sock is None:
                return
            if sock.waitForReadyRead(100):
                _ = bytes(sock.readAll())
            sock.disconnectFromServer()
            self.show_requested.emit()
