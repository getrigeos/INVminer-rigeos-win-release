#!/usr/bin/env python3
"""Wrap the unmodified official INVminer Windows release as a RigeOS R-scripts ZIP.

Uses rigeos-win-miner-sdk >= 1.1.0 (tools/rigeos_pack.py) to pack and verify.

Build:
  python3 pack.py --sdk ../rigeos-win-miner-sdk --output dist [--upstream dist/invminer-v2.2.0.47-windows-x86_64.zip] [--revision N]

Verify:
  python3 pack.py --verify dist/INVminer-rigeos-win-2.2.0.47.zip --sdk ../rigeos-win-miner-sdk [--upstream ...] [--public-url <url>]
"""
import argparse
from typing import Optional
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import urllib.request

HERE = Path(__file__).resolve().parent
RELEASE = json.loads((HERE / "release.json").read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_upstream(path: Optional[Path], output_dir: Path) -> Path:
    upstream = RELEASE["upstream"]
    if path is None:
        output_dir.mkdir(parents=True, exist_ok=True)
        path = output_dir / Path(upstream["url"]).name
        if not path.exists():
            req = urllib.request.Request(upstream["url"], headers={"User-Agent": "invminer-rigeos-pack"})
            with urllib.request.urlopen(req, timeout=300) as r:
                path.write_bytes(r.read())
    actual = sha256_file(path)
    if actual != upstream["sha256"]:
        sys.exit(f"upstream SHA-256 mismatch for {path}: expected {upstream['sha256']}, got {actual}")
    return path


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--sdk", type=Path, default=HERE.parent / "rigeos-win-miner-sdk",
                     help="Path to rigeos-win-miner-sdk checkout (SDK >= 1.1.0)")
    cli.add_argument("--output", type=Path, default=HERE / "dist", help="Output directory for wrapped ZIP")
    cli.add_argument("--upstream", type=Path, help="Local copy of official invminer-vX-windows-x86_64.zip")
    # 同一官方版本的 R-* 修复用 -rN：默认取 release.json 的 revision（没有就是 0，即首个封装）。
    cli.add_argument("--revision", type=int, default=int(RELEASE.get("revision", 0)),
                     help="R-script revision N for -rN suffix (default: release.json revision, 0 for initial)")
    cli.add_argument("--verify", type=Path, help="Verify an existing wrapped ZIP instead of packing")
    cli.add_argument("--public-url", help="Anonymous GitHub Release URL to download back and verify")
    opt = cli.parse_args()

    sdk_tool = opt.sdk / "tools" / "rigeos_pack.py"
    if not sdk_tool.is_file():
        sys.exit(f"rigeos_pack.py not found at {sdk_tool}; pass --sdk <rigeos-win-miner-sdk>")

    upstream = RELEASE["upstream"]
    if opt.verify:
        cmd = [sys.executable, str(sdk_tool), "verify", str(opt.verify)]
        if opt.upstream:
            cmd += ["--official", str(opt.upstream), "--official-exe", upstream["exe"]]
        if opt.public_url:
            cmd += ["--public-url", opt.public_url]
        subprocess.run(cmd, check=True)
        return

    source = ensure_upstream(opt.upstream, opt.output)
    cmd = [
        sys.executable, str(sdk_tool), "pack",
        "--official", str(source),
        "--official-exe", upstream["exe"],
        "--official-sha256", upstream["sha256"],
        "--miner", RELEASE["miner"],
        "--version", RELEASE["version"],
        "--scripts", str(HERE / "invminer"),
        "--runtime", str(HERE / "runtime.json"),
        "--repo", RELEASE["repo"],
        "--output", str(opt.output),
    ]
    for coin in RELEASE["coins"]:
        cmd += ["--coin", coin]
    for inc in upstream["includes"]:
        cmd += ["--include", inc]
    if opt.revision > 0:
        cmd += ["--revision", str(opt.revision)]

    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
