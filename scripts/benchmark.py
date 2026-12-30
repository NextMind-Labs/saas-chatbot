"""How fast is THIS server? Measures a realistic Arabic question with a full context.

    python scripts/benchmark.py                          the configured model
    python scripts/benchmark.py qwen3.5:2b qwen3.5:4b    compare models (pull them first)

"First word" is the wait before text starts to appear. Read the answers too: speed means
nothing if the Arabic is poor or a price is wrong."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.config import settings  # noqa: E402
from app.services import ollama  # noqa: E402
from app.services.prompts import build_messages  # noqa: E402

FACTS = [
    "سياسة الاسترجاع: يمكن للعميل استرجاع المنتج خلال 14 يوم من الاستلام بشرط وجود الفاتورة والتغليف الأصلي.",
    "الشحن: التوصيل داخل القاهرة والجيزة خلال يومين عمل بتكلفة 60 جنيه، وباقي المحافظات من 3 إلى 5 أيام بتكلفة 90 جنيه.",
    "الدفع: متاح الدفع عند الاستلام أو بالبطاقة البنكية أو المحافظ الإلكترونية. التقسيط متاح للطلبات فوق 3000 جنيه.",
    "الضمان: كل الأجهزة عليها ضمان سنة ضد عيوب الصناعة ولا يشمل سوء الاستخدام أو الكسر.",
]
QUESTIONS = ["لو المنتج معجبنيش أقدر أرجعه في خلال كام يوم؟", "الشحن لأسيوط بكام وبياخد قد إيه؟"]


def main():
    text = "\n\n".join(f"[{i}] Source: policy.pdf, page {i}\n{f}" for i, f in enumerate(FACTS, 1))
    context = (text + "\n\n") * 10
    context = context[: settings.CONTEXT_MAX_CHARS]

    started = time.perf_counter()
    ollama.embed_texts(["تجربة"])
    started = time.perf_counter()
    ollama.embed_texts([context[:700]] * 8)
    print(f"Indexing ({settings.EMBEDDING_MODEL}): "
          f"{8 / (time.perf_counter() - started):.1f} chunks/s\n")

    for model in sys.argv[1:] or [settings.LLM_MODEL]:
        settings.LLM_MODEL = model
        print(f"=== {model}")
        list(ollama.chat_stream([{"role": "user", "content": "hi"}]))  # load it into RAM first
        for question in QUESTIONS:
            stats, first, pieces = {}, None, []
            started = time.perf_counter()
            # a different company name each time, so Ollama cannot reuse the prompt
            for piece in ollama.chat_stream(
                build_messages(f"شركة {time.time_ns()}", question, context), stats=stats
            ):
                first = first or time.perf_counter() - started
                pieces.append(piece)
            total = time.perf_counter() - started
            read = stats.get("prompt_eval_count", 0) / max(stats.get("prompt_eval_duration", 0), 1) * 1e9
            write = stats.get("eval_count", 0) / max(stats.get("eval_duration", 0), 1) * 1e9
            print(f"first word {first:.1f}s | full answer {total:.1f}s | "
                  f"reads {read:.0f} tok/s ({stats.get('prompt_eval_count')}) | "
                  f"writes {write:.1f} tok/s ({stats.get('eval_count')})")
            print(f"  Q: {question}\n  A: {''.join(pieces).strip()}\n")


if __name__ == "__main__":
    try:
        main()
    except ollama.AIServiceError as exc:
        sys.exit(f"ERROR: {exc}")
