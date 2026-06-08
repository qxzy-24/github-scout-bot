<div align="center">

# 🔎 GitHub Scout Bot

**An autonomous AI-powered Telegram bot that hunts for security vulnerabilities, code quality issues, and architecture flaws across GitHub — then reports them straight to your chat.**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Telegram Bot](https://img.shields.io/badge/Telegram-Bot-26A5E4?logo=telegram&logoColor=white)](https://core.telegram.org/bots)
[![PyGithub](https://img.shields.io/badge/PyGithub-API-181717?logo=github&logoColor=white)](https://github.com/PyGithub/PyGithub)
[![OpenRouter AI](https://img.shields.io/badge/AI-OpenRouter-FF6B35)](https://openrouter.ai)

---

*Scans GitHub repos on a schedule, analyzes source code with static analysis + AI verification, filters out false positives, and streams formatted vulnerability reports to Telegram.*

</div>

---

## ✨ Key Features

| Feature | Description |
|---|---|
| 🤖 **AI Verification** | Uses OpenRouter (`gpt-4o-mini`) to audit flagged code snippets and eliminate false positives |
| 📡 **Live Streaming** | `/scan_live` streams findings in real-time as they're discovered |
| 🔒 **Security Scanning** | Detects `eval()`, SQL injection, XSS, hardcoded secrets, weak cryptography |
| 🏗️ **Architecture Analysis** | Flags missing README/LICENSE, TODO/FIXME debt, debug statements |
| 📦 **Dependency Auditing** | Identifies unpinned or floating dependency versions |
| 🧪 **Test Coverage** | Reports repositories missing test directories |
| 🔄 **Fix Verification** | Cross-references closed PRs/issues to filter already-fixed problems |
| 👤 **Contributor Filters** | Filter by country, gender (heuristic), or programming language |
| ⏰ **Scheduled Reports** | Automatic scanning every 4 hours via built-in job queue |
| 🛡️ **Rate Limit Protection** | Graceful handling of GitHub API rate limits with user notifications |

---

## 🏛️ Architecture

```
┌──────────────────────────────────────────────────────┐
│                   Telegram Chat                      │
│          /scan  /scan_live  /status  /filters         │
└──────────────────┬───────────────────────────────────┘
                   │
          ┌────────▼────────┐
          │     bot.py      │ ← Command handlers, job scheduler,
          │   (Telegram)    │   async scan orchestration
          └────────┬────────┘
                   │
          ┌────────▼────────┐
          │   scanner.py    │ ← GitHub search, code analysis,
          │   (Analysis)    │   AI verification pipeline
          └────────┬────────┘
                   │
     ┌─────────────┼─────────────┐
     │             │             │
┌────▼────┐  ┌────▼────┐  ┌────▼────┐
│report.py│  │state.py │  │OpenRouter│
│(Format) │  │(Persist)│  │  (AI)   │
└─────────┘  └─────────┘  └─────────┘
```

---

## 🔍 What It Monitors

| Category | What Gets Flagged |
|---|---|
| 🔴 **Security** | `eval()`, `exec()`, `os.system()`, SQL injection patterns, XSS (`innerHTML`), hardcoded secrets/tokens, weak crypto (`md5`, `sha1`, `DES`) |
| 🟠 **Bugs** | Open issues, error-handling patterns, undefined references |
| 🟡 **Architecture** | Missing README/LICENSE, `TODO`/`FIXME`/`HACK` markers, debug statements, wildcard imports |
| 🔵 **Dependencies** | Unpinned versions in `requirements.txt`, floating semver in `package.json` |
| ⚪ **Tests** | Missing `test/`, `spec/`, or `__tests__/` directories |

---

## 🚀 Getting Started

### Prerequisites

- **Python 3.10+**
- A [GitHub Personal Access Token](https://github.com/settings/tokens) (scopes: `repo`, `read:user`)
- A [Telegram Bot Token](https://t.me/BotFather) from @BotFather
- Your [Telegram Chat ID](https://t.me/userinfobot) from @userinfobot
- *(Optional)* An [OpenRouter API Key](https://openrouter.ai) for AI-powered verification

### Installation

```bash
# Clone the repository
git clone https://github.com/qxzy-24/github-scout-bot.git
cd github-scout-bot

# Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
# .venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt
```

### Configuration

```bash
# Copy the example environment file
cp .env.example .env        # Linux/macOS
# copy .env.example .env    # Windows
```

Edit `.env` with your credentials:

```env
GITHUB_TOKEN=ghp_your_token_here
TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_CHAT_ID=123456789
OPENROUTER_API_KEY=sk-or-...  # Optional
```

### Running

```bash
# Direct execution
python bot.py

# Background (Linux)
nohup python bot.py &

# As a systemd service (Linux)
sudo cp github-scout-bot.service /etc/systemd/system/
sudo systemctl enable --now github-scout-bot
```

### Docker

```bash
# Build and run
docker build -t github-scout-bot .
docker run -d --env-file .env --name scout github-scout-bot
```

---

## 🎮 Telegram Commands

| Command | Description |
|---|---|
| `/start` | Welcome message and command overview |
| `/scan` | Run a batched scan — results sent when complete |
| `/scan_live` | Stream results in real-time as repos are analyzed |
| `/status` | View current settings, AI status, and last scan time |
| `/filters` | Display all active filters |
| `/set_country <name>` | Filter contributors by country (e.g., `United States`, `any`) |
| `/set_gender` | Interactive gender filter (inline keyboard) |
| `/set_language` | Interactive language filter (inline keyboard) |
| `/help` | Full command reference |

---

## 🧠 AI Verification Pipeline

When an OpenRouter API key is configured, flagged code snippets are sent to an LLM (`gpt-4o-mini`) for verification:

1. **Detection** — Static pattern matching identifies suspicious code
2. **Context Extraction** — Surrounding ±5 lines are captured as context
3. **AI Audit** — The snippet is sent to the LLM with the flagged pattern and category
4. **Verdict** — `YES` (genuine risk) keeps the finding; `NO` (false positive) drops it silently
5. **Explanation** — AI-generated reasoning is included in the Telegram report

> **Circuit Breaker:** Capped at 10 AI verifications per repository to prevent runaway API usage.

---

## 📁 Project Structure

```
github-scout-bot/
├── bot.py                    # Telegram bot handlers and orchestration
├── scanner.py                # GitHub search + code analysis engine
├── report.py                 # Telegram message formatter with chunking
├── state.py                  # JSON-based config and state persistence
├── requirements.txt          # Pinned Python dependencies
├── .env.example              # Environment variable template
├── Dockerfile                # Production container image
├── github-scout-bot.service  # Systemd unit file for Linux deployment
├── CHANGELOG.md              # Version history
└── LICENSE                   # MIT License
```

---

## 🤝 Contributing

Contributions are welcome! Here's how:

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/amazing-feature`)
3. **Commit** your changes (`git commit -m 'Add amazing feature'`)
4. **Push** to the branch (`git push origin feature/amazing-feature`)
5. **Open** a Pull Request

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

Built with ❤️ by [qxzy-24](https://github.com/qxzy-24)

</div>
