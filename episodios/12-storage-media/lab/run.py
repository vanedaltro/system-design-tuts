"""Laboratório de upload direto e HLS com dados sintéticos."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading

ROOT = Path(__file__).resolve().parent


@contextmanager
def server(command, env):
    process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
    lines = queue.Queue()
    threading.Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True).start()
    try:
        line = lines.get(timeout=10).strip()
        name, _, port = line.partition("=")
        if name != "PORT" or not port.isdecimal():
            raise RuntimeError(f"porta local ausente: {line}")
        yield port
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        process.stdout.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise SystemExit(f"instale {tool}; a demo requer FFmpeg com libx264")
    go, cargo = os.getenv("GO", "go"), os.getenv("CARGO", "cargo")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}
    if args.test:
        subprocess.run([sys.executable, "-m", "unittest", "-v"], cwd=ROOT / "python", env=env, check=True)
        subprocess.run([go, "vet", "go/main.go"], cwd=ROOT, check=True)
    ext = ".exe" if os.name == "nt" else ""
    with TemporaryDirectory(prefix="sd-ep12-") as tmp:
        tmp = Path(tmp)
        storage = tmp / ("storage" + ext)
        target = tmp / "rust-target"
        subprocess.run([go, "build", "-o", storage, "go/main.go"], cwd=ROOT, check=True)
        subprocess.run([cargo, "build", "--locked", "--quiet"], cwd=ROOT / "rust", check=True,
                       env={**env, "CARGO_TARGET_DIR": str(target)})
        media, bad = tmp / "fixture.mp4", tmp / "corrupt.mp4"
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                        "-i", "testsrc2=size=160x90:rate=12", "-t", "3", "-an",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "1",
                        "-movflags", "+faststart", str(media)], timeout=15, check=True)
        bad.write_bytes(b"Esta fixture nao e um MP4.")
        h = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        datadir = tmp / "data"
        client = target / "debug" / ("sd-media-client" + ext)
        with server([storage, "--root", datadir, "--port", "0"], env) as origin:
            with server([sys.executable, "python/server.py", "--root", datadir, "--port", "0"], env) as api:
                subprocess.run([client, api, origin, media, h(media), bad, h(bad)], check=True)
                manifest = f"http://127.0.0.1:{origin}/media/teaser-0001/v1/index.m3u8"
                res = subprocess.check_output(
                    ["ffprobe", "-v", "error", "-protocol_whitelist", "http,tcp",
                     "-select_streams", "v:0", "-count_frames", "-show_entries",
                     "stream=nb_read_frames", "-of", "json", manifest],
                    timeout=15, env=env,
                )
                frames = int(json.loads(res)["streams"][0]["nb_read_frames"])
                if frames != 36:
                    raise RuntimeError(f"esperava 36 quadros decodificados, recebi {frames}")
                print(f"FFprobe sobre HTTP: {frames} quadros decodificados pela URL versionada.")


if __name__ == "__main__":
    main()
