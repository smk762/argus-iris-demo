"""Record every scene to tape/: `python -m record [--check]`. --check records again and fails if a tape would change."""

from __future__ import annotations

import importlib
import inspect
import json
import os
import sys
from importlib.metadata import distribution
from pathlib import Path

from record import virtual

virtual.install()

import vramstoker  # noqa: E402

from record.scenes import SCENES, SETUP, Scene  # noqa: E402
from record.stage import Stage  # noqa: E402

TAPE = Path(__file__).parent.parent / "tape"
REPO = "https://github.com/smk762/vramstoker/blob"


def source_ref() -> str:
    """The commit a git pin installed, else the release's tag."""
    origin = json.loads(distribution("vramstoker").read_text("direct_url.json") or "{}")
    return origin.get("vcs_info", {}).get("commit_id") or f"v{vramstoker.__version__}"


def code_link(spec: str) -> str:
    module, _, name = spec.partition(":")
    obj = importlib.import_module(module)
    for part in name.split("."):
        obj = getattr(obj, part)
    line = inspect.getsourcelines(obj)[1]
    return f"{REPO}/{source_ref()}/src/{module.replace('.', '/')}.py#L{line}"


def record(scene: Scene, seed: int) -> dict:
    async def play() -> Stage:
        stage = Stage(policy=scene.policy, **scene.config)
        if scene.key in SETUP:
            SETUP[scene.key](stage)
        await stage.open()
        await scene.play(stage)
        stage.end = stage.t  # a quiet scene sends no events after its last caption, so its length is taken here
        stage.recording = False
        return stage

    env = {"ARGUS_GPU_BROKER_TOKEN": "recording"} | scene.env
    before = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        s = virtual.run(play, seed)
    finally:
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    end = max([s.end, *(e["t"] for e in s.events)])
    return {
        "key": scene.key, "title": scene.title, "lede": scene.lede, "why": scene.why,
        "code": [{"label": label, "url": code_link(spec)} for label, spec in scene.code],
        "version": vramstoker.__version__, "start": (virtual.BASE.timestamp() + s.zero) * 1000, "duration": end,
        "http": s.http, "init": s.init, "events": s.events, "logs": s.logs, "beats": s.beats,
    }  # fmt: skip


def record_all() -> dict[str, dict]:
    return {scene.key: record(scene, i + 1) for i, scene in enumerate(SCENES)}


def dumps(tape: dict) -> str:
    return json.dumps(tape, separators=(",", ":"), ensure_ascii=False) + "\n"


def main() -> int:
    check = "--check" in sys.argv
    TAPE.mkdir(exist_ok=True)
    stale = []
    for key, tape in record_all().items():
        path, text = TAPE / f"{key}.json", dumps(tape)
        if check:
            if not path.exists() or path.read_text() != text:
                stale.append(key)
        else:
            path.write_text(text)
        print(
            f"{key}: {tape['duration']:.0f}s, {len(tape['events'])} events, {len(tape['beats'])} captions, {len(text) // 1024} KB"
        )
    if stale:
        print(f"stale tapes: {', '.join(stale)} (run `make tape`)", file=sys.stderr)
    return bool(stale)


if __name__ == "__main__":
    raise SystemExit(main())
