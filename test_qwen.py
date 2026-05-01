"""
Minimal test: Qwen (DashScope) OpenAI-compatible chat completion.
Uses `.env` in this folder (via python-dotenv), or export QWEN_API_KEY / DASHSCOPE_API_KEY.
"""
import os
import sys
from pathlib import Path

# Windows consoles often default to cp1252; model output may include emoji/Unicode.
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")

from openai import OpenAI

# Singapore / international compatible-mode (if your key is for another region, switch BASE_URL)
BASE_URL = os.environ.get(
    "QWEN_BASE_URL",
    "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
)
# China mainland alternative:
# https://dashscope.aliyuncs.com/compatible-mode/v1

# QWEEN_API_KEY = common typo; QWEN_API_KEY = preferred
API_KEY = (
    os.environ.get("QWEN_API_KEY")
    or os.environ.get("QWEEN_API_KEY")
    or os.environ.get("DASHSCOPE_API_KEY")
)
MODEL = os.environ.get("QWEN_MODEL", "qwen-max")


def main() -> None:
    if not API_KEY:
        print(
            "No API key found. Add QWEN_API_KEY=sk-... to .env in this folder, or run:\n"
            "  export QWEN_API_KEY='sk-...'\n"
            "  python test_qwen.py",
            file=sys.stderr,
        )
        sys.exit(1)

    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

    print(f"Base URL: {BASE_URL}\nModel: {MODEL}\n---")

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Salom menga o'rta osiyodagi davlatlar haqida ma'lumot berib bera olasizmi?"},
        ],
        max_tokens=1000,
    )

    msg = response.choices[0].message
    print(msg.content)
    print("---")
    print(f"Usage: {getattr(response, 'usage', None)}")


if __name__ == "__main__":
    main()
