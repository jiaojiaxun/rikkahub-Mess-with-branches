#!/usr/bin/env python3
"""batch419: assistant regexes no longer rewrite the reasoning block.

A rule whose whole purpose is "make the reply start with a given word" has no
business firing inside the model's private chain-of-thought - and it made the
thought drawer open with a stray prefix. The transformer now rewrites Text parts
only; Reasoning parts pass through untouched.
"""
from pathlib import Path

TARGET = Path("app/src/main/java/me/rerere/rikkahub/data/ai/transformers/RegexOutputTransformer.kt")

OLD = """                        is UIMessagePart.Reasoning -> {
                            part.copy(reasoning = part.reasoning.replaceRegexes(assistant, scope, visual = false))
                        }

"""

NEW = """                        // Reasoning is deliberately left alone: an output regex is
                        // meant to shape the visible reply, not the model's thinking.
"""


def main() -> int:
    if not TARGET.exists():
        print(f"::error title=Patch419::missing {TARGET}", flush=True)
        return 1
    text = TARGET.read_text(encoding="utf-8")
    if NEW in text:
        print("batch419: already applied", flush=True)
        return 0
    if OLD not in text:
        print("::error title=Patch419::anchor not found in RegexOutputTransformer.kt", flush=True)
        return 1
    TARGET.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    print("batch419: reasoning is no longer rewritten", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
