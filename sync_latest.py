#!/usr/bin/env python3
"""Check getrigeos/INVminer-Release for a newer official Windows release and sync INVminer-rigeos-win-release.

Idempotent: exits 0 with UP_TO_DATE JSON when the latest official version is already published.
When a newer official Windows ZIP is available, updates release.json / README.md / examples/,
packs and verifies via rigeos-win-miner-sdk (SDK >= 1.1.0), commits & pushes main, creates the
GitHub Release, and completes anonymous --public-url verification.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import zipfile

HERE = Path(__file__).resolve().parent
SDK_DIR = HERE.parent / "rigeos-win-miner-sdk"
DIST_DIR = HERE / "dist"
UPSTREAM_REPO = "getrigeos/INVminer-Release"
WRAPPER_REPO = "getrigeos/INVminer-rigeos-win-release"
GH_BIN = "/opt/homebrew/bin/gh" if Path("/opt/homebrew/bin/gh").exists() else "gh"
TRUSTED_PUBLISHER_SPKI_SHA256 = "612c43a49ff25ba9ca3dc4e477e32bd76737c84a3e52b971f8677269d3b6c829"
PUBLISHER_PUBKEY_NAME = "invminer-release-2026b.pem"


def detect_proxy_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:{env.get('PATH', '')}"
    if env.get("https_proxy") or env.get("HTTPS_PROXY"):
        return env
    try:
        out = subprocess.check_output(["scutil", "--proxy"], text=True, timeout=5)
        enabled = re.search(r"HTTPSEnable\s*:\s*1", out)
        host = re.search(r"HTTPSProxy\s*:\s*(\S+)", out)
        port = re.search(r"HTTPSPort\s*:\s*(\d+)", out)
        if enabled and host and port:
            proxy = f"http://{host.group(1)}:{port.group(1)}"
            env["https_proxy"] = proxy
            env["http_proxy"] = proxy
    except Exception:
        pass
    return env


def fetch_json(url: str, env: dict[str, str]) -> dict:
    cmd = ["curl", "-fsSL", "--max-time", "30", "-H", "User-Agent: invminer-rigeos-sync"]
    tok = env.get("GITHUB_TOKEN") or env.get("GH_TOKEN")
    if tok:
        cmd += ["-H", f"Authorization: Bearer {tok}"]
    cmd.append(url)
    out = subprocess.check_output(cmd, env=env, text=True)
    return json.loads(out)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    env = detect_proxy_env()
    upstream = fetch_json(f"https://api.github.com/repos/{UPSTREAM_REPO}/releases/latest", env)
    tag = upstream["tag_name"]
    version = tag[1:] if tag.startswith("v") else tag

    win_assets = [a for a in upstream.get("assets", []) if a["name"].endswith("-windows-x86_64.zip")]
    if not win_assets:
        print(json.dumps({"status": "skipped", "reason": f"official {tag} has no windows-x86_64.zip yet"}))
        return
    asset = win_assets[0]

    # Check if wrapper already published this exact version
    try:
        current = fetch_json(f"https://api.github.com/repos/{WRAPPER_REPO}/releases/tags/{tag}", env)
        published_names = [a["name"] for a in current.get("assets", []) if a.get("state") == "uploaded"]
        expected_name = f"INVminer-rigeos-win-{version}.zip"
        if not current.get("draft") and expected_name in published_names:
            print(json.dumps({
                "status": "up_to_date",
                "version": version,
                "release_url": current["html_url"],
            }))
            return
    except subprocess.CalledProcessError:
        pass

    # Pull latest wrapper repo and SDK before building
    subprocess.run(["git", "-C", str(HERE), "pull", "--ff-only"], env=env, check=True)
    if (SDK_DIR / ".git").exists():
        subprocess.run(["git", "-C", str(SDK_DIR), "pull", "--ff-only"], env=env, check=True)

    # Download official Windows ZIP via curl
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    official_zip = DIST_DIR / asset["name"]
    subprocess.run(
        ["curl", "-fsSL", "--retry", "2", "--max-time", "300", "-o", str(official_zip), asset["browser_download_url"]],
        env=env,
        check=True,
    )
    official_sha = sha256_file(official_zip)
    api_digest = (asset.get("digest") or "").removeprefix("sha256:")
    if api_digest and official_sha != api_digest:
        sys.exit(f"official ZIP SHA-256 mismatch: expected {api_digest}, got {official_sha}")

    # Mandatory Publisher Signature Gate (Owner Policy, 2026-12-12):
    # Refuse to wrap/publish unless upstream release has valid RSA-3072 publisher .sig files
    # for SHA256SUMS.txt, RELEASE-MANIFEST.json, and the Windows ZIP verified against trusted SPKI.
    asset_urls = {a["name"]: a["browser_download_url"] for a in upstream.get("assets", [])}
    req_sig_assets = [
        PUBLISHER_PUBKEY_NAME,
        "SHA256SUMS.txt",
        "SHA256SUMS.txt.sig",
        "RELEASE-MANIFEST.json",
        "RELEASE-MANIFEST.json.sig",
        f"{asset['name']}.sig",
    ]
    missing_sig = [n for n in req_sig_assets if n not in asset_urls]
    if missing_sig:
        sys.exit(f"PUBLISHER_SIGNATURE_GATE FAILED: upstream {tag} missing required signature assets: {missing_sig}")
    sig_dir = DIST_DIR / f".sig-verify-{tag}"
    sig_dir.mkdir(parents=True, exist_ok=True)
    for name in req_sig_assets:
        subprocess.run(
            ["curl", "-fsSL", "--retry", "2", "--max-time", "60", "-o", str(sig_dir / name), asset_urls[name]],
            env=env,
            check=True,
        )
    pub_der = subprocess.check_output(
        ["openssl", "pkey", "-pubin", "-in", str(sig_dir / PUBLISHER_PUBKEY_NAME), "-outform", "DER"]
    )
    actual_spki = hashlib.sha256(pub_der).hexdigest()
    if actual_spki != TRUSTED_PUBLISHER_SPKI_SHA256:
        sys.exit(f"PUBLISHER_SIGNATURE_GATE FAILED: {PUBLISHER_PUBKEY_NAME} SPKI {actual_spki} != {TRUSTED_PUBLISHER_SPKI_SHA256}")
    for data_file, sig_file in [
        (sig_dir / "SHA256SUMS.txt", sig_dir / "SHA256SUMS.txt.sig"),
        (sig_dir / "RELEASE-MANIFEST.json", sig_dir / "RELEASE-MANIFEST.json.sig"),
        (official_zip, sig_dir / f"{asset['name']}.sig"),
    ]:
        subprocess.run(
            ["openssl", "dgst", "-sha256", "-verify", str(sig_dir / PUBLISHER_PUBKEY_NAME),
             "-signature", str(sig_file), str(data_file)],
            check=True,
        )

    # Inspect member hashes inside official ZIP
    rel_path = HERE / "release.json"
    rel = json.loads(rel_path.read_text(encoding="utf-8"))
    old_version = rel["version"]
    exe_member = rel["upstream"]["exe"]
    includes = rel["upstream"]["includes"]

    with zipfile.ZipFile(official_zip) as z:
        names = set(z.namelist())
        for req_file in [exe_member, *includes]:
            if req_file not in names:
                sys.exit(f"official ZIP {official_zip.name} missing expected member: {req_file}")
        exe_sha = hashlib.sha256(z.read(exe_member)).hexdigest()
        include_sha = {
            k: hashlib.sha256(z.read(k)).hexdigest()
            for k in ("invminer/proxima_bridge.dll", "invminer/invminer-neb.exe", "invminer/neb-datasets.bin")
            if k in names
        }

    wrapped_name = f"INVminer-rigeos-win-{version}.zip"
    install_url = f"https://github.com/{WRAPPER_REPO}/releases/download/{tag}/{wrapped_name}"

    rel["version"] = version
    rel.pop("revision", None)  # 新的官方版本从首个封装开始，不带 -rN
    rel["upstream"]["release_url"] = f"https://github.com/{UPSTREAM_REPO}/releases/tag/{tag}"
    rel["upstream"]["url"] = asset["browser_download_url"]
    rel["upstream"]["sha256"] = official_sha
    rel["upstream"]["exe_sha256"] = exe_sha
    rel["upstream"]["include_sha256"] = include_sha
    rel["url"] = install_url
    rel_path.write_text(json.dumps(rel, indent=2) + "\n", encoding="utf-8")

    # Update README.md and examples/*.json
    readme = HERE / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace(old_version, version), encoding="utf-8")

    ex_dir = HERE / "examples"
    for old_ex in sorted(ex_dir.glob(f"*.{old_version}.json")):
        new_ex = ex_dir / old_ex.name.replace(old_version, version)
        text = old_ex.read_text(encoding="utf-8").replace(old_version, version)
        subprocess.run(["git", "-C", str(HERE), "mv", str(old_ex), str(new_ex)], check=True)
        new_ex.write_text(text, encoding="utf-8")

    # Pack & local verify
    subprocess.run(
        [sys.executable, str(HERE / "pack.py"), "--sdk", str(SDK_DIR), "--output", str(DIST_DIR),
         "--upstream", str(official_zip)],
        env=env,
        check=True,
    )
    wrapped_zip = DIST_DIR / wrapped_name
    wrapped_sha = sha256_file(wrapped_zip)
    wrapped_size = wrapped_zip.stat().st_size

    # Release notes
    notes_path = DIST_DIR / f"release-notes-{tag}.md"
    notes_path.write_text(
        f"# INVminer-rigeos-win {version}\n\n"
        f"RigeOS Win Client R-scripts wrapper package (`adapter: \"r-scripts\"`, protocol v1) for official "
        f"**INVminer {tag}** Windows x64. Requires **RigeOS Win Client 0.1.39+**.\n\n"
        f"- **Official upstream release**: https://github.com/{UPSTREAM_REPO}/releases/tag/{tag}\n"
        f"- **Official Windows asset**: `{asset['name']}`\n"
        f"  - SHA-256: `{official_sha}`\n"
        f"- **Wrapped RigeOS asset**: `{wrapped_name}` ({wrapped_size:,} bytes)\n"
        f"  - SHA-256: `{wrapped_sha}`\n"
        f"- **Supported coins**: `TRAI`, `PRL` / `PEARL`, `Z0`, `MCA`, `NEB`, `PROX` / `PROXIMA`, `QUAN`, `NOID`\n"
        f"- **Byte-identical official files bundled**: `invminer.exe`, `proxima_bridge.dll`, `neb-datasets.bin`, "
        f"`BUILD-INFO.json`, `EULA.txt`, `LICENSE-NEB-Apache-2.0`, `NOTICE-NEB`, `THIRD-PARTY-NOTICES.txt`.\n",
        encoding="utf-8",
    )

    # Commit & push main
    subprocess.run(["git", "-C", str(HERE), "add", "release.json", "README.md", "examples/"], check=True)
    subprocess.run(["git", "-C", str(HERE), "commit", "-m", f"Update INVminer RigeOS Win wrapper to official {tag}"], check=True)
    subprocess.run(["git", "-C", str(HERE), "push", "origin", "main"], env=env, check=True)

    # Publish GitHub Release
    subprocess.run(
        [GH_BIN, "release", "create", tag, str(wrapped_zip), "-R", WRAPPER_REPO,
         "--title", f"INVminer-rigeos-win {version}", "--notes-file", str(notes_path)],
        env=env,
        check=True,
    )

    # Mandatory anonymous public-URL verification
    subprocess.run(
        [sys.executable, str(HERE / "pack.py"), "--verify", str(wrapped_zip),
         "--sdk", str(SDK_DIR), "--upstream", str(official_zip), "--public-url", install_url],
        env=env,
        check=True,
    )

    print(json.dumps({
        "status": "published",
        "version": version,
        "release_url": f"https://github.com/{WRAPPER_REPO}/releases/tag/{tag}",
        "install_url": install_url,
        "sha256": wrapped_sha,
        "bytes": wrapped_size,
    }))


if __name__ == "__main__":
    main()
