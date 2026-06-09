"""Convenience entry point."""

from __future__ import annotations


def main() -> None:
    print(
        "CCR Compliance Agent\n\n"
        "Run stages with:\n"
        "  python -m ccr_agent.discover\n"
        "  python -m ccr_agent.extract\n"
        "  python -m ccr_agent.coverage\n"
        "  python -m ccr_agent.index\n"
        "  python -m ccr_agent.agent \"What CCR sections apply to a restaurant in California?\"\n"
    )


if __name__ == "__main__":
    main()

