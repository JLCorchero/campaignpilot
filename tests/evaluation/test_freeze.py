"""T6.0: la congelación del benchmark se comprueba contra la etiqueta `bench-v1-final`."""

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from campaignpilot.evaluation.freeze import verify_freeze

ROOT = Path(__file__).resolve().parents[2]
FREEZE = json.loads((ROOT / "eval/config/freeze_v1.json").read_text(encoding="utf-8"))
TAG = "bench-v1-final"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _freeze_for(files: dict[str, bytes]) -> dict:
    return {"files": {path: _sha(content) for path, content in files.items()}}


def test_t60_valid_at_points_to_the_published_benchmark_tag():
    assert FREEZE.get("valid_at") == TAG
    assert FREEZE["frozen_at_commit"].startswith("49c0e36")


def test_t60_verify_freeze_accepts_identical_contents(tmp_path):
    files = {"a/x.py": b"print(1)\n", "b/y.yaml": b"k: v\n"}
    for rel, content in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes(content)
    assert verify_freeze(_freeze_for(files), lambda rel: (tmp_path / rel).read_bytes()) == []


@pytest.mark.parametrize("target", ["a/x.py", "b/y.yaml"])
def test_t60_verify_freeze_reports_a_single_mutated_byte(tmp_path, target):
    files = {"a/x.py": b"print(1)\n", "b/y.yaml": b"k: v\n"}
    freeze = _freeze_for(files)
    mutated = dict(files)
    mutated[target] = bytes([files[target][0] ^ 1]) + files[target][1:]
    assert verify_freeze(freeze, lambda rel: mutated[rel]) == [target]


def test_t60_verify_freeze_reports_missing_files_without_raising():
    freeze = _freeze_for({"a/x.py": b"1", "c/z.py": b"2"})
    contents = {"a/x.py": b"1"}

    def read(rel: str) -> bytes:
        if rel not in contents:
            raise FileNotFoundError(rel)
        return contents[rel]

    assert verify_freeze(freeze, read) == ["c/z.py"]


def test_t60_verify_freeze_only_checks_files_not_assembled_prompts():
    freeze = {"files": {"a/x.py": _sha(b"1")}, "prompts": {"A.system": "0" * 64}}
    assert verify_freeze(freeze, lambda rel: b"1") == []


def _git_show(rel: str) -> bytes:
    result = subprocess.run(
        ["git", "show", f"{TAG}:{rel}"], cwd=ROOT, capture_output=True, check=False
    )
    if result.returncode != 0:
        raise FileNotFoundError(rel)
    return result.stdout


def test_t60_freeze_matches_the_tag_contents():
    probe = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{TAG}^{{commit}}"],
        cwd=ROOT,
        capture_output=True,
        check=False,
    )
    if probe.returncode != 0:
        pytest.skip(f"la etiqueta {TAG} no existe en este clon")
    assert len(FREEZE["files"]) == 9
    assert verify_freeze(FREEZE, _git_show) == []
