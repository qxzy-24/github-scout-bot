# Changelog

All notable changes to this project will be documented in this file.

## [1.1.0] - 2026-06-08
### Improved
- **Structured Logging**: Replaced all raw `print()` calls with Python's `logging` module across all modules for production-grade observability.
- **Type Hints**: Added comprehensive type annotations to all public functions and methods.
- **Performance**: Pre-computed gender name sets as class-level constants instead of rebuilding them on every method call.
- **Code Quality**: Extracted magic strings (file extensions, scan directories) into class constants for maintainability.
- **Bug Fix**: Fixed `save_config()` call in `bot.py` that was missing the `CONFIG_PATH` argument.
- **Report Module**: Removed unused `total_problems` variable.

### Added
- **Dockerfile**: Production-ready container with non-root user and layer caching.
- **`.dockerignore`**: Optimized Docker build context.
- **Professional README**: Complete documentation rewrite with badges, architecture diagram, feature tables, and multi-platform setup instructions.
- **Expanded `.gitignore`**: Comprehensive coverage for virtual environments, IDE files, caches, and OS artifacts.

## [1.0.0] - 2026-04-03
### Added
- **AI Verification Engine**: Integrated OpenRouter AI (`gpt-4o-mini`) via `openai` package to dramatically reduce syntax false positives and provide analytical diagnostic reports.
- **Circuit Breaker Limits**: Capped inference generation to 10 max requests per repository to natively prevent execution loop stalls.
- **Live Mode Command**: Implemented `/scan_live` to stream AI-verified vulnerability payloads in real time directly into Telegram chats, bypassing batched wait times.
- **Terminal Heartbeats**: Introduced continuous index tracking (`Analyzing 1/5...`) inside the console to explicitly denote background polling.
- **Unified MIT License**: Open-sourced the architecture.

### Changed
- **Dependency Cleanups**: Removed bloated wrappers (`PyYAML`, `apscheduler`, `requests`) in favor of native asynchronous API utilization.
- **API Optimization**: Pushed the `already_reported` set natively into the PyGithub pagination handler to completely ignore seen projects and enforce a rigid 5 virgin repository sweep per execution.
- **Report Overhaul**: Scrapped raw terminal string outputs in favor of Markdown-tailored context (including `ai_explanation` parsing).

### Fixed
- Fixed critical HTTP hanging exception during `/scan` where standard Telegram timeouts crashed the asynchronous execution array before dispatching background jobs.
