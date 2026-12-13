#!/usr/bin/env python3
"""batch420: make assistant regexes commit to the conversation, not just to the screen.

visualTransform only changes what is drawn while streaming; the stored message
keeps the raw model output, so the model never sees its own rewritten prefix on
the next turn. GenerationHandler already calls onGenerationFinish and persists
its result, so wiring the same rewrite into that hook makes the prefix real:
the next request carries assistant history that starts with it.
"""
from pathlib import Path

TARGET = Path("app/src/main/java/me/rerere/rikkahub/data/ai/transformers/RegexOutputTransformer.kt")

MARK = "// batch420: commit the rewrite"

METHOD = """
    // batch420: commit the rewrite
    // Same pass as visualTransform, but this hook runs after generation finished
    // and its result is what gets stored. Without it the prefix exists only on
    // screen and the model never learns it said it.
    override suspend fun onGenerationFinish(
        ctx: TransformerContext,
        messages: List<UIMessage>,
    ): List<UIMessage> = visualTransform(ctx, messages)
"""


def main() -> int:
    if not TARGET.exists():
        print(f"::error title=Patch420::missing {TARGET}", flush=True)
        return 1
    text = TARGET.read_text(encoding="utf-8")
    if MARK in text:
        print("batch420: already applied", flush=True)
        return 0

    close = text.rindex("    }\n}")
    head = text[:close + len("    }\n")]
    tail = text[close + len("    }\n"):]
    TARGET.write_text(head + METHOD + tail, encoding="utf-8")
    print("batch420: onGenerationFinish wired to visualTransform", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
