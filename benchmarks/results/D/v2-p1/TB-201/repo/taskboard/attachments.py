"""Attachment files on disk.

Each task gets a random folder name that is only held in memory, so a task that
reuses an id after a restart cannot reach an earlier task's files.

Callers must hold `lock` around every method.
"""

import os
import secrets
import shutil
import threading


class AttachmentStore:
    def __init__(self, root):
        self.root = os.path.realpath(root)
        self.lock = threading.Lock()
        self._tasks = {}  # task id -> (folder key, set of saved names)

    def names(self, task_id):
        return self._tasks.get(task_id, (None, set()))[1]

    def save(self, task_id, name, data):
        """Write a new file. Raises FileExistsError rather than overwrite one."""
        key, names = self._tasks.get(task_id) or (secrets.token_hex(16), set())
        path = self._resolve(key, name)
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        self._tasks[task_id] = (key, names)
        file = open(path, "xb")
        try:
            with file:
                file.write(data)
        except OSError:
            os.remove(path)
            raise
        names.add(name)

    def read(self, task_id, name):
        """Return the file's bytes, or None if the task has no such attachment."""
        if name not in self.names(task_id):
            return None
        try:
            with open(self._resolve(self._tasks[task_id][0], name), "rb") as file:
                return file.read()
        except FileNotFoundError:
            return None

    def delete(self, task_id):
        if task_id not in self._tasks:
            return
        folder = os.path.join(self.root, self._tasks[task_id][0])
        try:
            shutil.rmtree(folder)
        except FileNotFoundError:
            pass
        del self._tasks[task_id]

    def _resolve(self, key, name):
        expected = os.path.join(self.root, key, name)
        # A symlink or ".." anywhere below the root makes these differ.
        if os.path.realpath(expected) != expected:
            raise PermissionError("path leaves the attachment folder")
        return expected
