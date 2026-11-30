"""Publish the Streamlit app to a Hugging Face Space (used by .github/workflows/deploy-space.yml).

Needs HF_TOKEN (write token) and HF_SPACE ("user/space-name"). Creates the Space if needed,
uploads only what the app needs, and stores OPENAI_API_KEY as a Space secret when given.
"""
from pathlib import Path
import os
import shutil
import tempfile

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[2]
INCLUDE = ["Code", "data", ".streamlit", "streamlit_app.py", "requirements.txt"]


def fail(message: str) -> None:
    # ::error:: shows the reason on the workflow summary page (never prints secrets).
    print(f"::error title=Space deploy failed::{message}")
    raise SystemExit(1)


def main() -> None:
    token, space = os.getenv("HF_TOKEN", "").strip(), os.getenv("HF_SPACE", "").strip()
    if not token:
        fail("Secret HF_TOKEN is missing or empty.")
    if space.count("/") != 1 or space.startswith("/") or space.endswith("/"):
        fail(f"Variable HF_SPACE must look like 'username/space-name', got '{space}'.")
    api = HfApi(token=token)
    try:
        user = api.whoami()
    except Exception as exc:  # invalid or revoked token
        fail(f"Hugging Face rejected HF_TOKEN ({type(exc).__name__}). Create a new Write token.")
    owner = space.split("/")[0]
    names = {user.get("name")} | {o.get("name") for o in user.get("orgs", [])}
    if owner not in names:
        fail(f"HF_SPACE owner '{owner}' does not match the token's account '{user.get('name')}'.")
    role = (user.get("auth", {}).get("accessToken", {}) or {}).get("role")
    if role and role not in {"write", "fineGrained"}:
        fail(f"HF_TOKEN has role '{role}'; it needs Write permission.")
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder)
        for name in INCLUDE:
            source = ROOT / name
            if source.is_dir():
                shutil.copytree(source, target / name,
                                ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyc"))
            else:
                shutil.copy2(source, target / name)
        shutil.copy2(ROOT / "deploy" / "huggingface" / "Dockerfile", target / "Dockerfile")
        shutil.copy2(ROOT / "deploy" / "huggingface" / "README.md", target / "README.md")
        api.upload_folder(folder_path=str(target), repo_id=space, repo_type="space",
                          commit_message="Deploy Course Compass from GitHub")
    key = os.getenv("OPENAI_API_KEY")
    if key:
        api.add_space_secret(space, "OPENAI_API_KEY", key)
    for name, value in (("DAILY_BUDGET_USD", os.getenv("DAILY_BUDGET_USD", "2")),):
        api.add_space_variable(space, name, value)
    print(f"::notice title=Deployed::https://huggingface.co/spaces/{space}")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        fail(f"{type(exc).__name__}: {str(exc)[:300]}")
