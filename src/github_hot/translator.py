"""项目描述批量翻译模块（多后端自动 fallback）

支持多个免费翻译后端，主译器失败时自动切换到备选：
- google: deep_translator.GoogleTranslator（默认主译器）
- googletrans: googletrans.Translator（备选，速度更快）

使用 deep_translator (Google Translate 免费接口) 或 googletrans 进行批量翻译。
- 项目描述：auto → zh-CN，译文再按 TERM_FIXES 修正专有名词误译
- Topics：是 GitHub 的标识符，保留英文原文，不做翻译
- 已经是中文的内容：直接保留
- 空内容：跳过
"""

import re
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Any, Optional

import requests
from tqdm import tqdm


# 机翻常见的专有名词误译 → 正确写法
# 按顺序替换，长词必须排在短词之前，否则会被短词提前命中
TERM_FIXES = [
    ("克劳德·代码", "Claude Code"),
    ("克劳德代码", "Claude Code"),
    ("克劳德密码", "Claude Code"),
    ("克劳德技能", "Claude skill"),
    ("克劳德", "Claude"),
    ("美人鱼-替代品", "Mermaid 替代方案"),
    ("美人鱼的污迹", "Mermaid 风格"),
    ("美人鱼", "Mermaid"),
    ("编码剂线束", "coding agent harness"),
    ("编码代理线束", "coding agent harness"),
    ("编码剂", "coding agent"),
    ("座席技能", "agent skill"),
    ("代理技能", "agent skill"),
    ("座席", "agent"),
    ("浏览器线束", "浏览器 harness"),
    ("代理线束", "agent harness"),
    ("线束工程", "harness 工程"),
    ("线束构建器", "harness 构建器"),
    ("开源线束", "开源 harness"),
]


class TranslatorBackend(ABC):
    """翻译后端抽象基类"""

    name: str = ""

    @abstractmethod
    def translate(self, text: str, source: str = "auto", target: str = "zh-CN") -> Optional[str]:
        """翻译单条文本，返回翻译结果或 None（失败）"""
        pass


class GoogleTranslatorBackend(TranslatorBackend):
    """deep_translator.GoogleTranslator 后端"""

    name = "google"

    def translate(self, text: str, source: str = "auto", target: str = "zh-CN") -> Optional[str]:
        try:
            from deep_translator import GoogleTranslator
            translator = GoogleTranslator(source=source, target=target)
            return translator.translate(text)
        except Exception:
            return None


class GoogletransBackend(TranslatorBackend):
    """googletrans 后端（备选，使用不同 Google 内部端点）"""

    name = "googletrans"

    def translate(self, text: str, source: str = "auto", target: str = "zh-CN") -> Optional[str]:
        try:
            from googletrans import Translator
            translator = Translator()
            result = translator.translate(text, dest=target)
            return result.text if result else None
        except Exception:
            return None


class MLXBackend(TranslatorBackend):
    """本地 MLX 翻译模型后端（Hy-MT2-MLX via mlx_lm.server）

    需要预先启动 API 服务：
        mlx_lm.server --model ~/mlx-env/models/Hy-MT2-7B-4bit --host 0.0.0.0 --port 8080

    优点：质量高（LLM→大语言模型）、无网络依赖、无速率限制
    缺点：需本地 GPU/Neural Engine 资源，持续高并发会导致排队延迟

    并发控制：使用 Semaphore(2) 限制同时请求数，避免服务过载。
    """

    name = "mlx"
    API_URL = "http://localhost:8080/v1/chat/completions"
    TIMEOUT = 60
    MAX_CONCURRENT = 2  # 同时最大并发请求数

    def __init__(self):
        import threading
        self._sem = threading.Semaphore(self.MAX_CONCURRENT)
        # 预热检测：尝试调用一次确认服务可用
        try:
            self._call_api("hello")
        except Exception as e:
            raise RuntimeError(f"MLX API 服务不可用: {e}")

    def _call_api(self, text: str) -> Optional[str]:
        """调用 MLX API（带并发限制）"""
        prompt = f"将以下英文翻译为中文，只输出翻译结果，不要添加任何解释：\n\n{text}"
        payload = {
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max(len(text) * 2, 64),
            "temperature": 0.1,
        }
        with self._sem:
            resp = requests.post(self.API_URL, json=payload, timeout=self.TIMEOUT)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    def translate(self, text: str, source: str = "auto", target: str = "zh-CN") -> Optional[str]:
        try:
            return self._call_api(text)
        except Exception:
            return None


class MultiBackendTranslator:
    """多后端翻译器，自动 fallback"""

    BACKENDS = {
        "mlx": MLXBackend,
        "google": GoogleTranslatorBackend,
        "googletrans": GoogletransBackend,
    }

    def __init__(
        self,
        backend_order: Optional[List[str]] = None,
        max_workers: int = 5,
    ):
        self.max_workers = max_workers
        self.backend_order = backend_order or ["mlx", "google", "googletrans"]
        self._backends: List[TranslatorBackend] = []
        self._init_backends()

    def _init_backends(self):
        """初始化所有后端"""
        for name in self.backend_order:
            cls = self.BACKENDS.get(name)
            if not cls:
                continue
            try:
                backend = cls()
                self._backends.append(backend)
                print(f"  ✅ 翻译后端就绪: {name}")
            except Exception as e:
                print(f"  ⚠️ 翻译后端初始化失败: {name} - {e}")

        if not self._backends:
            raise RuntimeError("没有可用的翻译后端")

    def translate(self, text: str) -> Optional[str]:
        """使用可用后端翻译，自动 fallback"""
        for backend in self._backends:
            try:
                result = backend.translate(text)
                if result and result.strip() and result.strip().lower() != text.strip().lower():
                    return self.apply_term_fixes(result)
            except Exception:
                continue
        return None

    @staticmethod
    def apply_term_fixes(text: str) -> str:
        """按 TERM_FIXES 修正机翻产生的专有名词误译"""
        if not text:
            return text
        for wrong, right in TERM_FIXES:
            text = text.replace(wrong, right)
        return text

    @staticmethod
    def _is_chinese(text: str) -> bool:
        """判断文本是否已经是中文"""
        if not text:
            return False
        chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
        return chinese_chars / max(len(text), 1) > 0.3

    def translate_project(self, project: Dict[str, Any]) -> Dict[str, str]:
        """翻译单个项目的描述，返回 {description_zh}"""
        result = {"description_zh": ""}

        desc = (project.get("description") or "").strip()
        if desc:
            if self._is_chinese(desc):
                result["description_zh"] = desc
            else:
                translated = self.translate(desc)
                result["description_zh"] = translated or desc

        return result

    def translate_projects(
        self,
        projects: List[Dict[str, Any]],
        progress: bool = True,
    ) -> List[Dict[str, Any]]:
        """批量翻译项目"""
        results = []

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_map = {executor.submit(self.translate_project, p): p for p in projects}
            iterator = tqdm(as_completed(future_map), total=len(projects), desc="翻译") if progress else as_completed(future_map)
            for future in iterator:
                project = future_map[future]
                try:
                    translated = future.result()
                    results.append({
                        "id": project["id"],
                        **translated,
                    })
                except Exception as e:
                    print(f"  ⚠️ 翻译失败 {project.get('full_name', '?')}: {e}")
                    results.append({
                        "id": project["id"],
                        "description_zh": "",
                    })

        return results
