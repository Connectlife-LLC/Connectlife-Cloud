#!/usr/bin/env python3
"""Build connectlife-cloud locally.

PyPI uploads happen in GitHub Actions (OIDC trusted publishing), not here.
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
import re


def get_version():
    """Get version from pyproject.toml or setup.py."""
    script_dir = Path(__file__).parent

    pyproject_path = script_dir / "pyproject.toml"
    if pyproject_path.exists():
        content = pyproject_path.read_text(encoding="utf-8")
        match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', content)
        if match:
            return match.group(1)

    setup_path = script_dir / "setup.py"
    if setup_path.exists():
        content = setup_path.read_text(encoding="utf-8")
        match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', content)
        if match:
            return match.group(1)

    return None


def clean_build_dirs(script_dir):
    """Clean previous build directories."""
    for dir_name in ("build", "dist"):
        dir_path = script_dir / dir_name
        if dir_path.exists():
            print(f"Removing {dir_path}...")
            shutil.rmtree(dir_path)

    for egg_info in script_dir.glob("*.egg-info"):
        if egg_info.is_dir():
            print(f"Removing {egg_info}...")
            shutil.rmtree(egg_info)


def run_command(cmd, cwd=None, check=True):
    """Run a command and return the result."""
    print(f"\n{'=' * 60}")
    print(f"Running: {' '.join(cmd)}")
    print(f"{'=' * 60}")
    result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)

    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr, file=sys.stderr)

    if check and result.returncode != 0:
        print(f"\n❌ Error: Command failed with return code {result.returncode}")
        sys.exit(1)

    return result


def main():
    """Build the package and check its metadata."""
    parser = argparse.ArgumentParser(
        description="Build connectlife-cloud. Upload is done by GitHub Actions."
    )
    parser.add_argument(
        "--skip-check",
        action="store_true",
        help="Skip twine check after the build",
    )
    parser.add_argument(
        "--skip-clean",
        action="store_true",
        help="Skip cleaning previous builds",
    )
    args = parser.parse_args()

    script_dir = Path(__file__).parent

    if not (script_dir / "pyproject.toml").exists() and not (script_dir / "setup.py").exists():
        print("❌ Error: pyproject.toml or setup.py not found.")
        sys.exit(1)

    version = get_version()
    if not version:
        print("❌ Error: Could not determine package version.")
        sys.exit(1)

    print("\n📦 Package: connectlife-cloud")
    print(f"📌 Version: {version}")
    print(f"📁 Directory: {script_dir}")

    print("\n🔧 Checking build tools...")
    run_command(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            "setuptools>=65.0",
            "wheel>=0.37.0",
            "twine>=4.0.0",
            "build>=0.10.0",
            "packaging>=21.0",
        ],
        check=False,
    )

    if not args.skip_clean:
        print("\n🧹 Cleaning previous builds...")
        clean_build_dirs(script_dir)

    print("\n🔨 Building package...")
    run_command([sys.executable, "-m", "build"], cwd=script_dir)

    if not args.skip_check:
        artifacts = sorted((script_dir / "dist").glob("*"))
        if not artifacts:
            print("❌ Error: dist/ is empty after build.")
            sys.exit(1)
        print("\n✅ Checking package...")
        run_command(
            [sys.executable, "-m", "twine", "check", *[str(path) for path in artifacts]],
            cwd=script_dir,
        )

    print(f"\n{'=' * 60}")
    print("✅ Build finished. Artifacts are in dist/.")
    print("Publish by creating a GitHub Release. Actions uploads with OIDC.")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
