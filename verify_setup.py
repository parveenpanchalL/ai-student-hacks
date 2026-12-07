#!/usr/bin/env python3
"""
Setup Verification Script
Run this to check if all dependencies are properly installed
"""

import sys
import subprocess
import importlib
from pathlib import Path


def check_python_version():
    """Check Python version >= 3.10"""
    version = sys.version_info
    if version.major >= 3 and version.minor >= 10:
        print(f"[OK] Python {version.major}.{version.minor}.{version.micro}")
        return True
    else:
        print(f"[FAIL] Python {version.major}.{version.minor} - Need 3.10+")
        return False


def check_command(cmd, name, version_flag="--version"):
    """Check if command exists and get version"""
    try:
        result = subprocess.run([cmd, version_flag], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            version = result.stdout.strip().split('\n')[0]
            print(f"[OK] {name}: {version}")
            return True
        else:
            print(f"[FAIL] {name}: Command failed")
            return False
    except FileNotFoundError:
        print(f"[FAIL] {name}: Not found in PATH")
        return False
    except Exception as e:
        print(f"[FAIL] {name}: Error - {e}")
        return False


def check_python_package(pkg, import_name=None):
    """Check if Python package is importable"""
    import_name = import_name or pkg
    try:
        module = importlib.import_module(import_name)
        version = getattr(module, '__version__', 'unknown')
        print(f"[OK] {pkg}: {version}")
        return True
    except ImportError:
        print(f"[FAIL] {pkg}: Not installed")
        return False


def check_ollama_model():
    """Check if Ollama model is available"""
    try:
        result = subprocess.run(["ollama", "list"], capture_output=True, text=True, timeout=10)
        if "llama3.1:8b" in result.stdout:
            print("[OK] Ollama model: llama3.1:8b")
            return True
        else:
            print("[WARN] Ollama model llama3.1:8b not found (run: ollama pull llama3.1:8b)")
            return False
    except Exception:
        print("[FAIL] Ollama: Not available")
        return False


def check_piper_model():
    """Check if Piper voice model exists"""
    model_path = Path.home() / ".local" / "share" / "piper" / "voices" / "en_US-lessac-medium.onnx"
    if model_path.exists():
        print(f"[OK] Piper model: {model_path}")
        return True
    else:
        print(f"[WARN] Piper model not found at {model_path}")
        print("   Download from: https://huggingface.co/rhasspy/piper-voices/tree/main/en_US/lessac/medium")
        return False


def check_youtube_credentials():
    """Check YouTube API credentials"""
    cred_path = Path("config/youtube_credentials.json")
    if cred_path.exists():
        print(f"[OK] YouTube credentials: {cred_path}")
        return True
    else:
        print(f"[WARN] YouTube credentials not found at {cred_path}")
        print("   Download from Google Cloud Console -> OAuth 2.0 Client ID -> Desktop App")
        return False


def check_config():
    """Check niche config"""
    config_path = Path("config/niche_config.yaml")
    if config_path.exists():
        print(f"[OK] Config: {config_path}")
        return True
    else:
        print(f"[FAIL] Config not found: {config_path}")
        return False


def check_directories():
    """Check required directories exist"""
    dirs = [
        "output/scripts", "output/audio", "output/video", "output/logs",
        "assets/fonts", "assets/music", "assets/templates"
    ]
    all_ok = True
    for d in dirs:
        path = Path(d)
        if path.exists():
            print(f"[OK] Directory: {d}")
        else:
            print(f"[WARN] Directory missing: {d} (will be created)")
            all_ok = False
    return all_ok


def run_check(name, func, *args):
    """Run a check function and return (name, result)"""
    print(f"  Checking {name}...", end=" ", flush=True)
    result = func(*args)
    return (name, result)


def main():
    print("=" * 60)
    print("AI STUDENT HACKS - SETUP VERIFICATION")
    print("=" * 60)

    checks = []

    # System
    print("\nSYSTEM CHECKS")
    checks.append(run_check("Python 3.10+", check_python_version))
    checks.append(run_check("FFmpeg", check_command, "ffmpeg", "FFmpeg"))
    checks.append(run_check("Git", check_command, "git", "Git"))

    # Python packages
    print("\nPYTHON PACKAGES")
    packages = [
        ("pyyaml", "yaml"),
        ("aiohttp", "aiohttp"),
        ("moviepy", "moviepy"),
        ("google-auth", "google.auth"),
        ("google-auth-oauthlib", "google_auth_oauthlib"),
        ("google-api-python-client", "googleapiclient.discovery"),
        ("pytrends", "pytrends"),
    ]
    for pkg, import_name in packages:
        checks.append(run_check(pkg, check_python_package, pkg, import_name))

    # External tools
    print("\nEXTERNAL TOOLS")
    checks.append(run_check("Ollama", check_command, "ollama", "Ollama", "--version"))
    checks.append(run_check("Piper TTS", check_command, "piper", "Piper", "--help"))

    # Models
    print("\nMODELS")
    checks.append(run_check("Ollama Model", check_ollama_model))
    checks.append(run_check("Piper Voice", check_piper_model))

    # Config
    print("\nCONFIGURATION")
    checks.append(run_check("Niche Config", check_config))
    checks.append(run_check("YouTube Credentials", check_youtube_credentials))
    checks.append(run_check("Directories", check_directories))

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, result in checks if result)
    total = len(checks)

    for name, result in checks:
        status = "[OK]" if result else "[FAIL]"
        print(f"  {status} {name}")

    print(f"\n{passed}/{total} checks passed")

    if passed == total:
        print("\n[SUCCESS] All systems go! Run: python run.py --max 1 --skip-upload")
        return 0
    else:
        print("\n[WARN] Some checks failed. Fix them before running the pipeline.")
        return 1


if __name__ == "__main__":
    sys.exit(main())