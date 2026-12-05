"""Check the isolated HS sample's normal shutdown and fresh restart without a browser."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import signal
import socket
import sys
import tempfile
import threading
import time
from unittest.mock import patch
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler

WEB = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WEB))
import uvicorn

spec = importlib.util.spec_from_file_location('hs_demo', Path(__file__).with_name('editor-hs-demo.py'))
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)
original_run = uvicorn.Server.run
original_temp = tempfile.TemporaryDirectory
folders = []
rounds = []


class TrackedTemporaryDirectory(original_temp):
    def __enter__(self):
        directory = super().__enter__()
        folders.append(Path(directory))
        return directory


def checked_run(server, sockets=None):
    thread = threading.Thread(target=original_run, args=(server,), kwargs={'sockets': sockets}, daemon=True)
    thread.start()
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor())
    origin = f'http://{demo.HOST}:{server.config.port}'
    try:
        deadline = time.monotonic() + 15
        while True:
            try:
                with opener.open(origin + '/health/live', timeout=1) as response:
                    assert json.load(response) == {'status': 'live'}
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(.05)
        with opener.open(origin + '/hs-demo', timeout=3) as response:
            assert '以合成作者进入编辑器' in response.read().decode('utf-8')
        with opener.open(origin + '/hs-demo/start', timeout=3) as response:
            assert response.status == 200
            assert response.geturl().endswith('/communities/hs-synthetic/compose')
        rounds.append({'live': True, 'landing': True, 'syntheticEntry': True})
    finally:
        # Exercise Uvicorn's normal Ctrl+C handler, not forced process termination.
        server.handle_exit(signal.SIGINT, None)
        thread.join(15)
        assert not thread.is_alive(), 'sample failed to stop'


def main():
    for _ in range(2):
        with socket.socket() as probe:
            probe.bind((demo.HOST, 0))
            port = probe.getsockname()[1]
        with patch.object(sys, 'argv', ['editor-hs-demo.py', '--port', str(port)]), \
                patch.object(uvicorn.Server, 'run', checked_run), \
                patch.object(tempfile, 'TemporaryDirectory', TrackedTemporaryDirectory):
            demo.main()
        assert not folders[-1].exists(), 'temporary sample directory remains'
        rounds[-1]['temporaryDirectoryRemoved'] = True
    assert folders[0] != folders[1]
    result = {'rounds': rounds, 'freshDirectories': True, 'normalShutdownHandler': True,
              'actualConsoleCtrlC': 'not tested', 'passed': True}
    output = Path(__file__).with_name('editor-hs-lifecycle-result.json')
    output.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
