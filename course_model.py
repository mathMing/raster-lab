"""Private inference. The web process never fetches weights on a request."""
import os
import logging
import threading
from pathlib import Path
from functools import lru_cache

ROOT = Path(__file__).resolve().parent
MODELS = Path(os.getenv("COURSE_MODELS", ROOT / "models"))
LOCATIONS = {
    "bge": Path(os.getenv("BGE_PATH", MODELS / "bge")),
    "qwen": Path(os.getenv("QWEN_PATH", MODELS / "qwen")),
}
_lock = threading.Lock()
_failed = set()
logger = logging.getLogger("review.models")


def available(name):
    return name not in _failed and (LOCATIONS[name] / "config.json").is_file()


@lru_cache(maxsize=2)
def _load(name):
    import torch
    from transformers import AutoModel, AutoModelForCausalLM, AutoTokenizer
    torch.set_num_threads(min(4, torch.get_num_threads()))
    path = LOCATIONS[name]
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    common = {"local_files_only": True, "use_safetensors": True}
    if name == "bge":
        model = AutoModel.from_pretrained(path, **common)
    else:
        gpu = torch.cuda.is_available()
        model = AutoModelForCausalLM.from_pretrained(
            path, torch_dtype=torch.float16 if gpu else torch.float32, **common
        ).to("cuda" if gpu else "cpu")
    return tokenizer, model.eval()


def _inference(name, run):
    if not available(name):
        raise RuntimeError("未启用本地模型")
    if not _lock.acquire(timeout=12):
        raise RuntimeError("模型忙")
    try:
        if not available(name):
            raise RuntimeError("模型暂不可用")
        import torch
        with torch.inference_mode():
            return run(*_load(name))
    except Exception as exc:
        _failed.add(name)
        logger.warning("%s 推理失败，已停用，检查依赖和设备后重启。%s", name, type(exc).__name__)
        raise RuntimeError("推理服务暂不可用") from exc
    finally:
        _lock.release()


def embed(texts):
    def encode(tokenizer, model):
        import torch
        batch = tokenizer(texts, padding=True, truncation=True, return_tensors="pt", max_length=320)
        vectors = model(**batch).last_hidden_state[:, 0]
        return torch.nn.functional.normalize(vectors, dim=1).tolist()
    return _inference("bge", encode)


def chat(question, system, limit=160):
    def complete(tokenizer, model):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": question}]
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        encoded = tokenizer(prompt, return_tensors="pt").to(model.device)
        ids = model.generate(**encoded, max_new_tokens=limit, do_sample=False,
                             temperature=None, top_p=None, top_k=None)
        return tokenizer.decode(ids[0, encoded.input_ids.shape[1]:], skip_special_tokens=True).strip()
    return _inference("qwen", complete)
