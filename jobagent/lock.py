import socket

BOT_PORT, SCAN_PORT = 47811, 47812


def acquire(port: int) -> socket.socket | None:
    """Hold a local port as a lock. It is freed even if the program crashes."""
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", port))
        return lock
    except OSError:
        lock.close()
        return None
