"""Download optional weights only when the user explicitly runs this script."""
import argparse
from pathlib import Path

from course_model import LOCATIONS

REPOS = {
    "bge": "BAAI/bge-small-zh-v1.5",
    "qwen": "Qwen/Qwen2.5-0.5B-Instruct",
}


def check(path: Path):
    configs = ("config.json", "tokenizer_config.json", "tokenizer.json")
    missing = [f for f in configs if not (path / f).is_file()]
    if not list(path.glob("*.safetensors")):
        missing.append("*.safetensors")
    if missing:
        raise SystemExit(f"{path} 缺少模型文件 {', '.join(missing)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="光栅实验室的可选本地模型")
    parser.add_argument("--check", action="store_true", help="只检查本地文件，不联网")
    args = parser.parse_args()
    for key, repo in REPOS.items():
        target = LOCATIONS[key]
        if not args.check:
            from huggingface_hub import snapshot_download
            if (target / "config.json").exists() and list(target.glob("*.safetensors")):
                print(f"保留原有目录 {target}")
            else:
                print(f"下载 {repo} 到 {target}")
                snapshot_download(repo_id=repo, local_dir=str(target), max_workers=2,
                                  allow_patterns=["*.json", "*.txt", "*.safetensors", "LICENSE*"])
        check(target)
        print(f"{key} 文件检查通过")
