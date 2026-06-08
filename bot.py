"""
GitHub Scout Bot
Scans repos, analyzes code, filters contributors, reports problems on Telegram.
Reports every 4 hours automatically. Also supports manual /scan command.
"""

import os
import logging
import asyncio
from datetime import datetime

from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    CallbackQueryHandler,
)
from github.GithubException import RateLimitExceededException

from scanner import GitHubScanner
from report import build_report
from state import load_config, save_config

load_dotenv()

# ─── Configuration ───────────────────────────────────────────────────────────

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID_STR = os.getenv("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_CHAT_ID = int(TELEGRAM_CHAT_ID_STR) if TELEGRAM_CHAT_ID_STR else None
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()

if not all([GITHUB_TOKEN, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID]):
    print("Setup required:")
    print("  Copy .env.example to .env and fill in your tokens:")
    print("  - GITHUB_TOKEN from https://github.com/settings/tokens")
    print("  - TELEGRAM_BOT_TOKEN from @BotFather")
    print("  - TELEGRAM_CHAT_ID from @userinfobot")
    raise SystemExit(1)

# ─── Logging ─────────────────────────────────────────────────────────────────

logging.basicConfig(
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

logging.getLogger("httpx").setLevel(logging.WARNING)

# ─── Globals ─────────────────────────────────────────────────────────────────

CONFIG_PATH = "settings.json"
SCAN_LOCK = asyncio.Lock()


def task_exception_handler(task: asyncio.Task) -> None:
    """Log exceptions from background tasks instead of silently swallowing."""
    try:
        task.result()
    except Exception as e:
        logger.error("Background task failed: %s", e)


async def scan_once_async(
    config: dict,
    send_to_chat_id: int | None = None,
    context: ContextTypes.DEFAULT_TYPE | None = None,
    live_mode: bool = False,
) -> list[dict]:
    """
    Run a full scan cycle.
    Returns the list of scan result dicts.
    """
    scanner = GitHubScanner(GITHUB_TOKEN, ai_key=OPENROUTER_API_KEY)
    filters = config.get("filters", {})
    settings = config.get("scan_settings", {})

    language = filters.get("language", "any")
    if language.lower() in ("any", "all", "none"):
        language = None

    # Step 1: Search repos
    logger.info("Searching repos with filters: %s", filters)
    try:
        repos = await asyncio.to_thread(
            scanner.search_repos,
            language=language,
            stars_min=settings.get("stars_min", 1),
            stars_max=settings.get("stars_max", 5000),
            age_days=settings.get("age_days"),
            sort=settings.get("sort", "stars"),
            order=settings.get("order", "desc"),
            exclude_repos=set(config.get("reported_repos", []))
        )
    except RateLimitExceededException:
        logger.warning("GitHub Rate Limit hit during repository search.")
        if send_to_chat_id and context:
            await context.bot.send_message(send_to_chat_id, "⚠️ *GitHub API Rate Limit Exceeded!*\nScan paused until limit resets.", parse_mode="Markdown")
        return []

    logger.info("Found %d repos", len(repos))

    # Step 2: Analyze each repo
    scan_results = []
    already_reported = set(config.get("reported_repos", []))

    for idx, repo_info in enumerate(repos, 1):
        if not repo_info:
            continue

        repo_name = repo_info.get("name", "")
        if repo_name in already_reported:
            continue

        logger.info("Analyzing %d/%d: %s...", idx, len(repos), repo_name)

        try:
            repo_obj = await asyncio.to_thread(scanner.client.get_repo, repo_name)
        except RateLimitExceededException:
            logger.warning("GitHub Rate Limit hit fetching repo.")
            if send_to_chat_id and context:
                await context.bot.send_message(send_to_chat_id, "⚠️ *GitHub API Rate Limit Exceeded!*\nScan paused until limit resets.", parse_mode="Markdown")
            break
        except Exception as e:
            logger.error("Could not load repo %s: %s", repo_name, e)
            continue

        # Analyze code
        try:
            problems = await asyncio.to_thread(scanner.analyze_code, repo_obj)
            contributors = await asyncio.to_thread(scanner.get_contributor_profiles, repo_obj, filters)
        except RateLimitExceededException:
            logger.warning("GitHub Rate Limit hit analyzing repo.")
            if send_to_chat_id and context:
                await context.bot.send_message(send_to_chat_id, "⚠️ *GitHub API Rate Limit Exceeded!*\nScan paused until limit resets.", parse_mode="Markdown")
            break
        except Exception as e:
            logger.error("Error analyzing %s: %s", repo_name, e)
            continue

        if problems:
            result_dict = {
                "repo": repo_info,
                "problems": problems,
                "contributors": contributors,
            }
            scan_results.append(result_dict)
            already_reported.add(repo_name)

            if live_mode and send_to_chat_id and context:
                # Live dispatch: Send report chunk immediately for this singular repo
                chunks = build_report([result_dict], filters_used=filters)
                for chunk in chunks:
                    try:
                        await context.bot.send_message(chat_id=send_to_chat_id, text=chunk, parse_mode="Markdown", disable_web_page_preview=True)
                    except Exception:
                        try:
                            await context.bot.send_message(chat_id=send_to_chat_id, text=chunk.replace("*", "").replace("_", ""), disable_web_page_preview=True)
                        except Exception as e2:
                            logger.error("Live stream send failed: %s", e2)

        if idx % 5 == 0 and send_to_chat_id and context:
            if not live_mode:
                logger.info("Sending progress ping for repo %d...", idx)
            try:
                await context.bot.send_message(chat_id=send_to_chat_id, text=f"🔄 *Progress:* Scanned {idx}/{len(repos)} repos...", parse_mode="Markdown")
            except Exception:
                pass

    # Update config with last scan time and reported list
    config["last_scan"] = datetime.now().isoformat()
    config["reported_repos"] = list(already_reported)[-200:]
    save_config(config, CONFIG_PATH)

    # Step 3: Build and send report
    if not live_mode:
        report_chunks = build_report(scan_results, filters_used=filters)
        logger.info("Report ready: %d chunks, %d repos with problems", len(report_chunks), len(scan_results))

        # Send to Telegram
        if send_to_chat_id and context:
            for chunk in report_chunks:
                try:
                    await context.bot.send_message(
                        chat_id=send_to_chat_id,
                        text=chunk,
                        parse_mode="Markdown",
                        disable_web_page_preview=True,
                    )
                except Exception:
                    try:
                        await context.bot.send_message(
                            chat_id=send_to_chat_id,
                            text=chunk.replace("*", "").replace("_", ""),
                            disable_web_page_preview=True,
                        )
                    except Exception as e2:
                        logger.error("Failed to send message: %s", e2)
    else:
        # Final Live Mode dispatch wrapper
        if send_to_chat_id and context:
            summary = f"✅ *Live Scan Finished*\nBroadcasted {len(scan_results)} vulnerable repos." if scan_results else "🔍 *Live Scan Finished*\nNo problems found matching your filters."
            try:
                await context.bot.send_message(chat_id=send_to_chat_id, text=summary, parse_mode="Markdown")
            except Exception:
                pass

    return scan_results


# ─── Telegram Command Handlers ───────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Welcome message."""
    msg = f"""Hello! I'm GitHub Scout Bot.

I scan GitHub for problems in code and notify you.

*Commands:*
/start - Show this message
/scan - Run a manual batched scan now
/scan_live - Run a real-time streaming scan
/status - Show current settings and last scan
/filters - View current filters
/set\\_country <country> - Filter by contributor country
/set\\_gender - Filter by gender (interactive)
/set\\_language - Filter by repos (interactive)
/help - Show help

*Current schedule:* Reports every 4 hours"""

    await update.message.reply_text(msg, parse_mode="Markdown")


async def manual_scan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run a manual scan."""
    if SCAN_LOCK.locked():
        await update.message.reply_text("A scan is already running! Please wait.")
        return
    try:
        await update.message.reply_text("Scanning GitHub... this may take a minute. You can still use other commands!")
    except Exception as e:
        logger.warning("API timeout replying to /scan, but task will run: %s", e)
    config = load_config(CONFIG_PATH)
    chat_id = update.effective_chat.id

    # Fire off scan in background task so we don't block
    async def locked_scan():
        async with SCAN_LOCK:
            await scan_once_async(config, send_to_chat_id=chat_id, context=context)

    task = asyncio.create_task(locked_scan())
    task.add_done_callback(task_exception_handler)


async def manual_scan_live(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run a live-streamed scan."""
    if SCAN_LOCK.locked():
        await update.message.reply_text("A scan is already running! Please wait.")
        return
    try:
        await update.message.reply_text("📡 *Live Scan Started*...\nI will report vulnerable repositories exactly as I find them!", parse_mode="Markdown")
    except Exception as e:
        logger.warning("API timeout replying to /scan_live, but task will run: %s", e)
    config = load_config(CONFIG_PATH)
    chat_id = update.effective_chat.id

    async def locked_scan():
        async with SCAN_LOCK:
            await scan_once_async(config, send_to_chat_id=chat_id, context=context, live_mode=True)

    task = asyncio.create_task(locked_scan())
    task.add_done_callback(task_exception_handler)


async def show_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show current config."""
    config = load_config(CONFIG_PATH)
    filters = config.get("filters", {})
    settings = config.get("scan_settings", {})
    last = config.get("last_scan", "Never")
    reported = len(config.get("reported_repos", []))

    msg = f"""*Current Settings:*

*Filters:*
  Country: {filters.get('country', 'any')}
  Gender: {filters.get('gender', 'any')}
  Language: {filters.get('language', 'python')}

*Scan Settings:*
  Stars range: {settings.get('stars_min', 1)} - {settings.get('stars_max', 5000)}
  Report interval: {config.get('scan_interval_hours', 4)} hours
  AI Verification: {'🟢 Enabled' if OPENROUTER_API_KEY else '🔴 Disabled (Add OPENROUTER_API_KEY to .env)'}

*Last scan:* {last}
*Repos already reported:* {reported}"""

    await update.message.reply_text(msg, parse_mode="Markdown")


async def show_filters(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show current filters."""
    config = load_config(CONFIG_PATH)
    filters = config.get("filters", {})

    msg = f"""*Active Filters:*

Country: `{filters.get('country', 'any')}`
Gender: `{filters.get('gender', 'any')}`
Language: `{filters.get('language', 'python')}`

*To change:*
/set\\_country <name>
/set\\_gender
/set\\_language"""

    await update.message.reply_text(msg, parse_mode="Markdown")


async def set_country(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set country filter."""
    if not context.args:
        await update.message.reply_text("Please provide a country: `/set_country United States` or `/set_country any`", parse_mode="Markdown")
        return

    config = load_config(CONFIG_PATH)
    value = " ".join(context.args)
    config["filters"]["country"] = value
    save_config(config, CONFIG_PATH)
    await update.message.reply_text(f"Country filter set to: `{value}`", parse_mode="Markdown")


async def set_gender(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set gender filter using interactive buttons."""
    keyboard = [
        [
            InlineKeyboardButton("Male", callback_data="gender_male"),
            InlineKeyboardButton("Female", callback_data="gender_female"),
            InlineKeyboardButton("Any", callback_data="gender_any"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("Please choose the gender filter criteria:", reply_markup=reply_markup)


async def set_language(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Set language filter using interactive buttons."""
    keyboard = [
        [
            InlineKeyboardButton("Python", callback_data="lang_python"),
            InlineKeyboardButton("JavaScript", callback_data="lang_javascript")
        ],
        [
            InlineKeyboardButton("Java", callback_data="lang_java"),
            InlineKeyboardButton("Go", callback_data="lang_go")
        ],
        [
            InlineKeyboardButton("Ruby", callback_data="lang_ruby"),
            InlineKeyboardButton("Any", callback_data="lang_any")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("Please choose the primary programming language filter:", reply_markup=reply_markup)


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handles inline keyboard button presses."""
    query = update.callback_query
    await query.answer()

    data = query.data
    config = load_config(CONFIG_PATH)

    if data.startswith("gender_"):
        val = data.split("_")[1]
        config["filters"]["gender"] = val
        save_config(config, CONFIG_PATH)
        await query.edit_message_text(f"✅ Gender filter updated successfully to: `{val}`", parse_mode="Markdown")

    elif data.startswith("lang_"):
        val = data.split("_")[1]
        config["filters"]["language"] = val
        save_config(config, CONFIG_PATH)
        await query.edit_message_text(f"✅ Language filter updated successfully to: `{val}`\nYou can change this anytime with /set\\_language.", parse_mode="Markdown")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Extended help."""
    msg = """*GitHub Scout Bot Command Reference*

/start - Welcome message
/scan - Run a manual scan right now
/status - Show current settings and last scan
/filters - Show all active filters
/set\\_country <name> - Filter contributors by country manually
/set\\_gender - Open interactive gender filter
/set\\_language - Open interactive language filter
/help - This message

*How it works:*
The bot searches GitHub every 4 hours, checks repos for:
- Security issues (injection, hardcoded secrets, weak crypto)
- Bugs (open issues, error patterns)
- Architecture problems (missing README/LICENSE, bad patterns)
- Missing tests
- Outdated dependencies

It verifies if problems are fixed in closed PRs and sends formatted reports!"""

    await update.message.reply_text(msg, parse_mode="Markdown")


async def scheduled_scan(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Called every 4 hours by the job queue."""
    if SCAN_LOCK.locked():
        logger.info("Scheduled scan skipped (already running).")
        return
    logger.info("Running scheduled scan...")
    config = load_config(CONFIG_PATH)
    chat_id = TELEGRAM_CHAT_ID

    async def locked_scan():
        async with SCAN_LOCK:
            await scan_once_async(config, send_to_chat_id=chat_id, context=context)

    task = asyncio.create_task(locked_scan())
    task.add_done_callback(task_exception_handler)


# ─── Main ────────────────────────────────────────────────────────────────────

def main() -> None:
    """Start the bot."""
    # Load config
    config = load_config(CONFIG_PATH)
    interval = config.get("scan_interval_hours", 4)

    # Create and start the bot with expanded timeouts for network stability
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).connect_timeout(60).read_timeout(60).write_timeout(60).build()

    # Register handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("scan", manual_scan))
    app.add_handler(CommandHandler("scan_live", manual_scan_live))
    app.add_handler(CommandHandler("status", show_status))
    app.add_handler(CommandHandler("filters", show_filters))
    app.add_handler(CommandHandler("set_country", set_country))
    app.add_handler(CommandHandler("set_gender", set_gender))
    app.add_handler(CommandHandler("set_language", set_language))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))

    # Schedule periodic scans
    app.job_queue.run_repeating(
        scheduled_scan,
        interval=interval * 60 * 60,  # convert hours to seconds
        first=60,  # first run 60 seconds after start
    )

    logger.info("Starting GitHub Scout Bot (report every %dh)...", interval)
    app.run_polling()


if __name__ == "__main__":
    main()
