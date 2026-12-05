#!/usr/bin/env python3
"""Compile local Lean sources and replay them against an independently frozen target."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
LEAN_COMMIT = "d8204c9fd894f91bbb2cdfec5912ec8196fd8562"
MATHLIB_COMMIT = "2df2f0150c275ad53cb3c90f7c98ec15a56a1a67"
MODULE_NAME = re.compile(r"[A-Za-z_][A-Za-z_0-9]*(?:\.[A-Za-z_][A-Za-z_0-9]*)*")


def run(command, *, cwd, env, capture=False):
    return subprocess.run(
        command, cwd=cwd, env=env, text=True, check=True, timeout=60,
        stdout=subprocess.PIPE if capture else None,
    ).stdout


def check_checkout(path, commit, env):
    command = ["git", "-C", str(path)]
    revision = run(command + ["rev-parse", "HEAD"], cwd=HERE, env=env, capture=True).strip()
    if revision != commit:
        raise ValueError(f"unexpected revision for {path}: {revision}, expected {commit}")
    changes = run(command + ["status", "--porcelain", "--untracked-files=no"],
                  cwd=HERE, env=env, capture=True)
    if changes:
        raise ValueError(f"tracked changes in pinned checkout {path}")


def lean_environment(lean, mathlib):
    env = {"PATH": f"{lean.parent}{os.pathsep}{os.defpath}", "LC_ALL": "C.UTF-8"}
    version = run([str(lean), "--githash"], cwd=HERE, env=env, capture=True).strip()
    if version != LEAN_COMMIT:
        raise ValueError(f"unexpected Lean commit: {version}, expected {LEAN_COMMIT}")
    libdir = Path(run([str(lean), "--print-libdir"], cwd=HERE, env=env, capture=True).strip())
    lock = (HERE / "mathlib-lock.json").read_bytes()
    check_checkout(mathlib, MATHLIB_COMMIT, env)
    if (mathlib / "lake-manifest.json").read_bytes() != lock:
        raise ValueError("mathlib manifest does not match the pinned manifest")
    if (mathlib / "lean-toolchain").read_bytes() != (HERE / "lean-toolchain").read_bytes():
        raise ValueError("mathlib toolchain does not match the pinned toolchain")
    manifest = json.loads(lock)
    package_root = mathlib / manifest["packagesDir"]
    packages = [mathlib]
    for package in manifest["packages"]:
        path = package_root / package["name"]
        check_checkout(path, package["rev"], env)
        packages.append(path)
    env["LEAN_PATH"] = os.pathsep.join(str(path) for path in [
        libdir, *(package / ".lake/build/lib/lean" for package in packages),
    ])
    return env


def compile_module(lean, env, cwd, module, source):
    cwd.mkdir()
    source_name = f"{module}.lean"
    artifact_name = f"{module}.olean"
    print(f"Compiling {module}", flush=True)
    (cwd / source_name).write_text(source, encoding="utf-8")
    run([str(lean), "--trust=0", "--error=hasSorry", "-o", artifact_name, source_name],
        cwd=cwd, env=env)
    return cwd / artifact_name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", required=True, type=Path, help="pinned Lean binary")
    parser.add_argument("--mathlib", required=True, type=Path, help="pinned mathlib checkout")
    parser.add_argument("--imports", required=True, type=Path, help="reviewer-owned import list")
    parser.add_argument("--lean4checker", type=Path, help="optional trusted lean4checker binary")
    parser.add_argument("target", type=Path, help="reviewer-owned frozenTarget source body")
    parser.add_argument("proof", type=Path, help="candidateProof source body")
    args = parser.parse_args()

    try:
        lean = args.lean.resolve(strict=True)
        env = lean_environment(lean, args.mathlib.resolve(strict=True))
        imports = args.imports.read_text(encoding="utf-8").split()
        if any(not MODULE_NAME.fullmatch(name) for name in imports):
            raise ValueError("expected a whitespace-separated list of trusted module names")
        if len(set(imports)) != len(imports) or "Init" in imports:
            raise ValueError("imports must be unique and leave Init implicit")

        header = "".join(f"import {name}\n" for name in imports)
        # End the import header before including any source body.
        header += "set_option autoImplicit false\n\n"
        target, proof = (path.read_text(encoding="utf-8") for path in (args.target, args.proof))
        checker = args.lean4checker.resolve(strict=True) if args.lean4checker else None
        with tempfile.TemporaryDirectory(prefix="math-lean-verify-") as directory:
            cwd = Path(directory)
            frozen = compile_module(lean, env, cwd / "target", "FrozenTarget", header + target)
            fingerprint = sha256(frozen.read_bytes()).digest()
            candidate = compile_module(lean, env, cwd / "candidate", "CandidateProof", header + proof)
            if sha256(frozen.read_bytes()).digest() != fingerprint:
                raise ValueError("frozen target artifact changed during candidate compilation")
            if checker:
                print("Running lean4checker comparator", flush=True)
                checker_env = env | {
                    "LEAN_PATH": os.pathsep.join((str(frozen.parent), str(candidate.parent),
                                                  env["LEAN_PATH"])),
                }
                run([str(checker), "--verbose", "FrozenTarget", "CandidateProof"],
                    cwd=cwd, env=checker_env)
            print("Replaying declarations and checking the frozen target", flush=True)
            run([str(lean), "--trust=0", "--run", str(HERE / "Audit.lean"),
                 str(frozen), str(candidate), *imports], cwd=cwd, env=env)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Verification failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
