"""Attachment files on disk, stored as <files_dir>/<task id>/<name>."""

import base64
import os
import shutil
import unicodedata

MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FILES_PER_TASK = 10
MAX_NAME_CHARS = 100
MAX_NAME_BYTES = 255
MAX_CONTENT_CHARS = (MAX_FILE_BYTES + 2) // 3 * 4


def valid_name(name):
    """A plain file name: no separators, control characters or leading dot."""
    if not isinstance(name, str) or not 0 < len(name) <= MAX_NAME_CHARS:
        return False
    if name.startswith(".") or "/" in name or "\\" in name:
        return False
    if any(unicodedata.category(c).startswith("C") for c in name):
        return False
    return len(name.encode("utf-8")) <= MAX_NAME_BYTES


def decode_content(content):
    """Return the decoded bytes, or raise ValueError with a message for the caller."""
    if not isinstance(content, str) or not content:
        raise ValueError("content must be a non-empty base64 string")
    too_big = f"file must be at most {MAX_FILE_BYTES} bytes"
    if len(content) > MAX_CONTENT_CHARS:
        raise ValueError(too_big)
    try:
        data = base64.b64decode(content, validate=True)
    except ValueError:
        raise ValueError("content must be valid base64") from None
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(too_big)
    return data


class AttachmentStore:
    def __init__(self, root):
        self.root = os.path.realpath(root)

    def _folder(self, task_id):
        return os.path.join(self.root, str(int(task_id)))

    def _path(self, task_id, name):
        """Resolved path of an attachment, or PermissionError if it leaves the task folder."""
        folder = self._folder(task_id)
        path = os.path.realpath(os.path.join(folder, name))
        if os.path.dirname(path) != folder:
            raise PermissionError("path leaves the attachment folder")
        return path

    def count(self, task_id):
        try:
            return len(os.listdir(self._folder(task_id)))
        except FileNotFoundError:
            return 0

    def save(self, task_id, name, data):
        """Write a new file; raise FileExistsError rather than overwrite."""
        path = self._path(task_id, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        f = open(path, "xb")
        try:
            with f:
                f.write(data)
        except OSError:
            os.remove(path)
            raise

    def read(self, task_id, name):
        """Return the file's bytes, or None if there is no such file."""
        path = self._path(task_id, name)
        if not os.path.isfile(path):
            return None
        with open(path, "rb") as f:
            return f.read()

    def clear(self, task_id):
        folder = self._folder(task_id)
        if os.path.islink(folder) or os.path.isfile(folder):
            os.remove(folder)  # never follow a link out of the root
        elif os.path.exists(folder):
            shutil.rmtree(folder)
