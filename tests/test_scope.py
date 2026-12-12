import errno
from pathlib import Path
import unittest
from unittest.mock import patch

from testslop.scope import explicit_scope


class ScopeTests(unittest.TestCase):
    def test_directory_read_failure_is_reported(self):
        root = Path.cwd()

        def denied_walk(path, followlinks, onerror=None):
            if onerror:
                onerror(PermissionError(errno.EACCES, "synthetic unreadable directory", str(path)))
            return iter(())

        # Simulate only the OS permission boundary; the selector/report code is real.
        with patch("testslop.scope.os.walk", denied_walk):
            scope, requests, errors = explicit_scope(["."], root)
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["error"]["code"], "read_error")
        self.assertEqual(errors, [])
