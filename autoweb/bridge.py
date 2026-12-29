"""Concurrent JSON lines transport to the local Node process."""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import threading
from concurrent.futures import Future
from itertools import count
from pathlib import Path


class AutoWebError(RuntimeError):
    def __init__(self, code, message, outcome=None):
        self.outcome = outcome
        super().__init__(message)
        self.code = code


def node_command(script, *args):
    node = shutil.which("node")
    if not node:
        raise AutoWebError("Runtime", "Node.js 22.4+ is required. Install an approved Node.js LTS "
                           "release and make node available on PATH.")
    return [node, str(script), *args]


def engine_env():
    return {**os.environ, "AUTOWEB_PYTHON": sys.executable}


def _validate_numbers(value):
    if isinstance(value, (int, float)) and abs(value) > 2**53 - 1:
        raise AutoWebError("Precision", "Use strings for large integers and exact decimals")
    if isinstance(value, dict):
        if any(not isinstance(k, str) for k in value):
            raise AutoWebError("Checkpoint", "Checkpoint object keys must be strings")
        value = value.values()
    elif not isinstance(value, (list, tuple)):
        return
    for child in value:
        _validate_numbers(child)


class Bridge:
    def __init__(self):
        script = Path(__file__).parent / "engine" / "rpc.mjs"
        self.proc = subprocess.Popen(node_command(script), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, encoding="utf-8", env=engine_env())
        self.lock = threading.Lock()
        self.ids = count(1)
        self.pending = {}
        self.closed = False
        self.reader = threading.Thread(target=self._receive, daemon=True)
        self.reader.start()

    def _receive(self):
        try:
            for line in self.proc.stdout:
                reply = json.loads(line)
                with self.lock:
                    future = self.pending.pop(reply["id"])
                if not future.set_running_or_notify_cancel():
                    continue
                if "error" in reply:
                    future.set_exception(AutoWebError(**reply["error"]))
                else:
                    future.set_result(reply.get("result"))
        finally:
            with self.lock:
                self.closed = True
                pending, self.pending = self.pending, {}
            for future in pending.values():
                if future.set_running_or_notify_cancel():
                    future.set_exception(AutoWebError("Disconnected", "Node engine exited"))

    def send(self, method, args=(), page_id=None, spec=None):
        if method in ("journalOpen", "journalFinish", "recovery", "runWorkflow", "prepareRows"):
            _validate_numbers(args)
        with self.lock:
            if self.closed:
                raise AutoWebError("Disconnected", "Engine closed")
            ident = next(self.ids)
            data = json.dumps(dict(id=ident, method=method, args=args, pageId=page_id,
                                   spec=spec), allow_nan=False)
            future = self.pending[ident] = Future()
            future.command_id = ident
            self.proc.stdin.write(data + "\n")
            self.proc.stdin.flush()
            return future

    async def wait(self, future):
        try:
            return await asyncio.wrap_future(future)
        except asyncio.CancelledError:
            # Do not return cancellation to the caller until Node stops the pending command.
            if not self.closed:
                ack = self.send("cancelRequest", [future.command_id])
                await asyncio.shield(asyncio.wrap_future(ack))
            raise

    def stop(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.reader.join()
        self.proc.stdout.close()
