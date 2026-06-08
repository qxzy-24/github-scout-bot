"""
Report formatter. Turns scanner findings into Telegram-friendly messages.
Max 4096 chars per Telegram message, so we chunk if needed.
"""

import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def build_report(scan_results: list[dict], filters_used: dict | None = None) -> list[str]:
    """
    Build a markdown report from scan results.
    scan_results: list of dicts from the scanner, each with:
        {repo, problems, contributors}
    Returns a list of message strings (chunked for Telegram's 4096 char limit).
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = []
    lines.append("🔍 *GitHub Scout Report*")
    lines.append(f"_{timestamp}_")
    lines.append("")

    if filters_used:
        f_parts = []
        for k, v in filters_used.items():
            if v and v.lower() not in ("any", "all", "none"):
                f_parts.append(f"{k}: {v}")
        if f_parts:
            lines.append(f"*Filters:* {', '.join(f_parts)}")
            lines.append("")

    if not scan_results:
        lines.append("No new problems found in this scan.")
        return ["\n".join(lines)]

    for result in scan_results:
        repo = result.get("repo", {})
        problems = result.get("problems", {})
        contributors = result.get("contributors", [])

        repo_header = f"""📦 *[{repo.get('name', '?')}]({repo.get('url', '')})* 
🌟 *Stars:* {repo.get('stars', 0)} | 💻 *Lang:* {repo.get('language', 'Unknown')} | 🕒 *Updated:* _({repo.get('updated', 'never')})_
"""
        lines.append(repo_header)
        lines.append("_Here is exactly what I found that caught my attention:_")

        # Problems section
        if problems:
            for category, items in problems.items():
                if not items:
                    continue

                emoji = {
                    "security": "🔴",
                    "bugs": "🟠",
                    "architecture": "🟡",
                    "dependencies": "🔵",
                    "tests": "⚪",
                }.get(category, "•")

                lines.append(f"  {emoji} *{category.upper()}* ({len(items)}):")
                for item in items:
                    if isinstance(item, dict):
                        detail = item.get("issue", item.get("title", "?"))
                        severity = item.get("severity", "")
                        file_path = item.get("file", "")
                        line_num = item.get("line", "")
                        url = item.get("url", "")

                        if file_path:
                            pos = f" in `{file_path}` (Line {line_num})" if line_num else f" in `{file_path}`"
                        else:
                            pos = ""

                        sev_tag = f" *[{severity.capitalize()}]*" if severity else ""
                        link = f" [View Issue]({url})" if url else ""

                        explanation = item.get("ai_explanation", "")
                        if not explanation:
                            if category == "security":
                                explanation = "This is a major security vulnerability that could be exploited."
                            elif category == "bugs":
                                explanation = "This represents an unresolved flaw or bug affecting reliability."
                            elif category == "architecture":
                                explanation = "This points to technical debt or poor code structuring."

                        lines.append(f"    👉 *{detail}*{sev_tag}{pos}")
                        if explanation:
                            lines.append(f"       _Why identified: {explanation}_{link}")
                    else:
                        lines.append(f"    👉 {item}")
                        if category == "dependencies":
                            lines.append("       _Why identified: Unpinned dependencies risk sudden breakage when external packages update silently._")
                        elif category == "tests":
                            lines.append("       _Why identified: Without tests, any new code contribution is highly risky and prone to breaking blindly._")
            lines.append("")
        else:
            lines.append("  No major problems found.")
            lines.append("")

        # Contributors section (only if any)
        if contributors:
            lines.append(f"  *Contributors* ({len(contributors)}):")
            for c in contributors[:5]:  # top 5
                gender = c.get("estimated_gender", "unknown")
                g = {"male": "M", "female": "F", "unknown": "?"}.get(gender, "?")
                loc = c.get("location", "Unknown")
                commits = c.get("commits", 0)
                link = c.get("url", "")
                lines.append(f"    - [{c.get('login', '?')}]({link}) ({g}) from {loc} — {commits} commits")
            lines.append("")

        lines.append("─" * 30)
        lines.append("")

    # Footer
    lines.append(f"Total problems found: {sum(len(v) for r in scan_results for v in r.get('problems', {}).values())}")
    lines.append("")
    lines.append("*Tip:* Check linked issues/PRs before creating new ones.")

    full = "\n".join(lines)

    # Telegram max is 4096 chars per message
    chunks = _split_message(full, 4000)
    return chunks


def _split_message(text: str, max_len: int = 4000) -> list[str]:
    """Split a message into chunks at natural line breaks."""
    if len(text) <= max_len:
        return [text]

    chunks = []
    lines = text.split("\n")
    current = ""
    for line in lines:
        if len(line) > max_len:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(line), max_len):
                chunks.append(line[i:i+max_len])
        elif len(current) + len(line) + 1 > max_len:
            chunks.append(current)
            current = line
        else:
            current = current + "\n" + line if current else line
    if current:
        chunks.append(current)
    return chunks
