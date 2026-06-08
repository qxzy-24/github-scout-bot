"""
GitHub Scanner Module.
Searches repos, analyzes code health, checks issues, and finds problems.
"""

import logging
from typing import Optional

from github import Github, Auth
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class GitHubScanner:
    """Scans GitHub for repos with problems."""

    # Unified Analysis Categories with logic routing
    PATTERNS = {
        "security": {
            "eval(": {"severity": "high", "skip_if_comment": True},
            "exec(": {"severity": "high", "skip_if_comment": True},
            "innerHTML": {"severity": "medium", "skip_if_comment": True},
            "document.write(": {"severity": "medium", "skip_if_comment": True},
            "mysql_query(": {"severity": "high", "skip_if_comment": True},
            ".execute('SELECT": {"severity": "high", "skip_if_comment": True},
            "__import__(sys": {"severity": "high", "skip_if_comment": True},
            "subprocess.call(": {"severity": "high", "skip_if_comment": True},
            "os.system(": {"severity": "high", "skip_if_comment": True},
            "dangerouslySetInnerHTML": {"severity": "medium", "skip_if_comment": True},
            "md5(": {"severity": "high", "skip_if_comment": True},
            "sha1(": {"severity": "high", "skip_if_comment": True},
            "DES.": {"severity": "high", "skip_if_comment": True},
            "DESede": {"severity": "high", "skip_if_comment": True},
            "password": {"severity": "critical", "skip_if_comment": True, "check_secrets": True},
            "secret_key": {"severity": "critical", "skip_if_comment": True, "check_secrets": True},
            "api_key": {"severity": "critical", "skip_if_comment": True, "check_secrets": True},
            "token =": {"severity": "critical", "skip_if_comment": True, "check_secrets": True},
            "PRIVATE KEY": {"severity": "critical", "skip_if_comment": True},
        },
        "architecture": {
            "TODO:": {"skip_if_comment": False},
            "FIXME:": {"skip_if_comment": False},
            "HACK:": {"skip_if_comment": False},
            "// removed": {"skip_if_comment": False},
            "// delete": {"skip_if_comment": False},
            "console.log(": {"skip_if_comment": True},
            "print(": {"skip_if_comment": True},
            "import *": {"skip_if_comment": True},
        },
        "bugs": {
            "try:": {"skip_if_comment": True},
            "catch (Exception": {"skip_if_comment": True},
            "function undefined": {"skip_if_comment": True},
        }
    }

    TEST_PATTERNS = [
        "test",
        "spec",
        "__tests__",
    ]

    # ── Pre-computed gender name sets (computed once at class load) ──
    _MALE_NAMES = {
        "ahmed", "mohamed", "john", "james", "william", "david", "richard",
        "joseph", "thomas", "charles", "daniel", "matthew", "anthony", "mark",
        "paul", "steven", "andrew", "kenneth", "joshua", "george", "kevin",
        "brian", "edward", "ronald", "timothy", "jason", "jeffrey", "ryan",
        "jacob", "gary", "nicholas", "eric", "jonathan", "stephen", "larry",
        "justin", "scott", "brandon", "benjamin", "samuel", "frank", "raymond",
        "gregory", "alexander", "patrick", "jack", "dennis", "jerry", "tyler",
        "aaron", "carlos", "henry", "douglas", "adam", "peter", "nathan",
        "zachary", "walter", "kyle", "harold", "carl", "arthur", "lawrence",
        "jordan", "jesse", "bryan", "lucas", "robert", "michael", "ali",
        "hassan", "omar", "khalid", "yusuf", "ibrahim", "abdullah", "amir",
        "wei", "lei", "ming", "qiang", "jun", "hao", "jian", "peng",
        "takeshi", "haruto", "sota", "rikuto", "minato", "hiro",
        "vladimir", "alexei", "nikolai", "sergei", "dmitri", "ivan", "andre",
        "luis", "pedro", "juan", "miguel", "diego", "fernando",
    }

    _FEMALE_NAMES = {
        "mary", "patricia", "jennifer", "linda", "barbara", "elizabeth",
        "susan", "jessica", "sarah", "karen", "nancy", "lisa", "betty",
        "margaret", "sandra", "ashley", "dorothy", "kimberly", "emily",
        "donna", "michelle", "carol", "amanda", "melissa", "deborah",
        "stephanie", "rebecca", "sharon", "laura", "cynthia", "kathleen",
        "amy", "angela", "shirley", "anna", "brenda", "pamela", "emma",
        "nicole", "helen", "samantha", "katherine", "christine", "debra",
        "rachel", "carolyn", "janet", "catherine", "maria", "heather",
        "diane", "ruth", "julie", "olivia", "joyce", "virginia", "victoria",
        "lauren", "kelly", "fatima", "aisha", "maryam", "zara",
        "hana", "maya", "lina", "sara", "nora", "mei", "ying", "li",
        "sakura", "aoi", "hina", "ren", "misaki", "natsumi",
        "olga", "natalia", "elena", "tatiana", "irina", "marina",
        "lucia", "carmen", "sofia", "isabella", "ana", "paula",
    }

    # Remove ambiguous names that appear in both sets
    _OVERLAP = _MALE_NAMES & _FEMALE_NAMES
    _MALE_NAMES = _MALE_NAMES - _OVERLAP
    _FEMALE_NAMES = _FEMALE_NAMES - _OVERLAP

    # Supported source file extensions
    _CODE_EXTENSIONS = (".py", ".js", ".ts", ".java", ".rb", ".go", ".php", ".sh")
    _SCAN_DIRECTORIES = ("src", "lib", "app", "core", "main")

    def __init__(self, github_token: str, ai_key: Optional[str] = None) -> None:
        """Initialize with GitHub token and optional AI key for verification."""
        auth = Auth.Token(github_token)
        self.client = Github(auth=auth, per_page=30)

        if ai_key:
            try:
                from openai import OpenAI
                self.ai_client = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=ai_key)
                logger.info("AI Engine: ONLINE (OpenRouter Connected)")
            except ImportError:
                logger.warning("AI key provided but 'openai' package missing. Run: pip install openai")
                self.ai_client = None
        else:
            self.ai_client = None

    def search_repos(
        self,
        language: Optional[str] = None,
        stars_min: int = 10,
        stars_max: int = 5000,
        age_days: Optional[int] = None,
        sort: str = "stars",
        order: str = "desc",
        exclude_repos: Optional[set] = None,
    ) -> list[dict]:
        """Search for repos matching criteria.
        Returns list of repo info dicts.
        """
        query_parts = [f"stars:{stars_min}..{stars_max}"]

        if language:
            query_parts.append(f"language:{language}")

        if age_days:
            cutoff = (datetime.now() - timedelta(days=age_days)).strftime("%Y-%m-%d")
            query_parts.append(f"pushed:>{cutoff}")

        query = " ".join(query_parts)
        query += " size:<50000"  # skip massive repos

        logger.info("Searching: %s", query)
        repos = []
        for repo in self.client.search_repositories(query, sort=sort, order=order):
            if exclude_repos and repo.full_name in exclude_repos:
                continue

            repos.append(self._get_repo_info(repo))
            if len(repos) >= 5:
                break

        return repos

    def _get_repo_info(self, repo_obj) -> Optional[dict]:
        """Extract full info from a GitHub repo object."""
        repo = repo_obj
        try:
            return {
                "name": repo.full_name,
                "url": repo.html_url,
                "stars": repo.stargazers_count,
                "language": repo.language,
                "description": repo.description or "",
                "updated": repo.updated_at,
                "created": repo.created_at,
                "topics": repo.get_topics(),
                "open_issues_count": repo.open_issues_count,
                "has_tests": self._check_has_tests(repo),
                "last_commit": repo.pushed_at,
            }
        except Exception as e:
            logger.error("Error fetching %s: %s", repo.full_name, e)
            return None

    def _check_has_tests(self, repo) -> bool:
        """Check if repo has a test directory."""
        for path in ["", "src", "lib", "app", "core", "tests", "test", "__tests__"]:
            try:
                contents = repo.get_contents(path)
                for item in contents:
                    if any(t in item.name.lower() for t in self.TEST_PATTERNS):
                        return True
            except Exception:
                pass  # Expected: most paths don't exist, 404 is normal
        return False

    def analyze_code(self, repo_obj) -> dict[str, list]:
        """Analyze code for issues.
        Returns a dict of category -> list of problems (empty categories excluded).
        """
        repo = repo_obj
        problems = {k: [] for k in self.PATTERNS.keys()}
        ai_calls_repo_allowance = 10  # Max AI verifications strictly capped per repo
        problems.update({
            "dependencies": [],
            "tests": [],
        })

        # --- Test Coverage Check ---
        if not self._check_has_tests(repo):
            problems["tests"].append("No test directory found")

        # --- Open Issues Analysis ---
        issues = repo.get_issues(state="open")
        for issue in issues:
            if issue.pull_request:
                continue
            if len(problems["bugs"]) >= 5:
                break
            problem = {
                "title": issue.title,
                "url": issue.html_url,
                "created": issue.created_at.strftime("%Y-%m-%d"),
                "labels": tuple(l.name for l in issue.labels),
            }
            problems["bugs"].append(problem)

        # --- Code Content Scan (main branch files) ---
        try:
            contents = repo.get_contents("")
            files_to_check = []
            for item in contents:
                if item.type == "file" and item.name.endswith(self._CODE_EXTENSIONS):
                    files_to_check.append(item)
                elif item.type == "dir" and item.name in self._SCAN_DIRECTORIES:
                    try:
                        for f in repo.get_contents(item.path):
                            if f.type == "file" and f.name.endswith(self._CODE_EXTENSIONS):
                                files_to_check.append(f)
                    except Exception:
                        pass  # Expected: subfolder might not exist or be inaccessible

            for f in files_to_check[:10]:  # check first 10 files
                try:
                    if f.size > 1000000 or f.decoded_content is None:
                        continue
                    code = f.decoded_content.decode("utf-8", errors="ignore")
                    lines = code.split("\n")

                    for i, line in enumerate(lines, 1):
                        stripped = line.strip().lower()

                        # Identify if the line is a comment
                        is_comment = stripped.startswith("#") or stripped.startswith("//") or stripped.startswith("*")

                        # Scan with Unified PATTERNS dictionary
                        for category, patterns in self.PATTERNS.items():
                            for pattern, rules in patterns.items():
                                if pattern.lower() in stripped:
                                    if rules.get("skip_if_comment") and is_comment:
                                        continue

                                    if rules.get("check_secrets"):
                                        if "=" not in line:
                                            continue
                                        # Check if it looks like a real value, not a variable ref
                                        if not any(q in line for q in ("'", '"', "sk-", "ghp_", "AIza", "AKIA")):
                                            continue

                                    severity = rules.get("severity")
                                    issue_text = f"Risk: `{pattern.strip('(')}` usage" if category == "security" else f"Marked/Code Smell: {stripped}"
                                    if rules.get("check_secrets"):
                                        issue_text = f"Possible hardcoded secret in `{f.name}`"

                                    problem_data = {
                                        "file": f.path,
                                        "line": i,
                                        "issue": issue_text,
                                    }
                                    if severity:
                                        problem_data["severity"] = severity

                                    # --- AI Verification Pipeline ---
                                    if self.ai_client and ai_calls_repo_allowance > 0:
                                        ai_calls_repo_allowance -= 1
                                        try:
                                            snippet = "\n".join(lines[max(0, i-5):i+5])
                                            sys_msg = "You are a senior security auditor. I found a suspicious keyword. Determine if this code snippet is a genuine risk (YES) or a harmless false positive / safe usage (NO). Reply EXACTLY with YES or NO on the first line. On the second line, provide a 1-sentence analytical explanation."
                                            usr_msg = f"Keyword flagged: `{pattern}`\nCategory: `{category}`\n\nCode Snippet:\n```\n{snippet}\n```"

                                            response = self.ai_client.chat.completions.create(
                                                model="openai/gpt-4o-mini",
                                                messages=[
                                                    {"role": "system", "content": sys_msg},
                                                    {"role": "user", "content": usr_msg}
                                                ],
                                                max_tokens=80,
                                            )

                                            # Parse multi-line response
                                            ai_text = response.choices[0].message.content.strip().split("\n")
                                            if "NO" in ai_text[0].upper():
                                                continue  # AI marked as false positive -> silently drop

                                            # Append AI explanation to pass down to the UI later if it's a YES
                                            if len(ai_text) > 1:
                                                exp = " ".join(ai_text[1:]).replace("YES", "").replace("-", "").strip()
                                                if exp:
                                                    problem_data["ai_explanation"] = f"AI Analysis: {exp}"

                                        except Exception as e:
                                            logger.warning("AI Verification failed for %s: %s", f.path, e)

                                    problems[category].append(problem_data)

                except Exception:
                    pass  # skip binary or unreadable files
        except Exception as e:
            logger.error("Could not scan contents of %s: %s", repo.full_name, e)

        # --- Dependency Check ---
        try:
            dep_files = {"requirements.txt", "package.json", "Gemfile", "go.mod", "composer.json", "Cargo.toml"}
            for df in dep_files:
                if self._path_exists(repo, df):
                    self._analyze_dependencies(repo, df, problems)
        except Exception:
            pass  # Unexpected but non-critical — repo structure may be odd

        # --- Readme Check ---
        if not self._path_exists(repo, "README.md") and not self._path_exists(repo, "README"):
            problems["architecture"].append({
                "issue": "No README file — project lacks documentation",
            })

        # --- License Check ---
        if not self._path_exists(repo, "LICENSE") and not self._path_exists(repo, "LICENSE.md"):
            problems["architecture"].append({
                "issue": "No LICENSE file — unclear usage rights",
            })

        # Remove duplicates and empty categories
        problems = {k: [dict(t) for t in {tuple(sorted(d.items())) for d in v}]
                     if all(isinstance(x, dict) for x in v) else list(set(v))
                     for k, v in problems.items()}

        # Verify against check_if_fixed for code-level issues
        try:
            recent_closed_issues = list(repo.get_issues(state="closed")[:20])
        except Exception:
            recent_closed_issues = []

        for category in ("security", "bugs"):
            if category in problems:
                filtered = []
                for p in problems[category]:
                    title = p.get("issue") or p.get("title", "")
                    if not title or not self.check_if_fixed(repo, title, recent_closed_issues):
                        filtered.append(p)
                problems[category] = filtered

        return {k: v for k, v in problems.items() if v}

    def _path_exists(self, repo, path: str) -> bool:
        """Check if a path exists in the repo."""
        try:
            repo.get_contents(path)
            return True
        except Exception:
            return False  # Expected: most paths don't exist, 404 is normal

    def _analyze_dependencies(self, repo, dep_file: str, problems: dict) -> None:
        """Analyze dependency files for outdated or vulnerable deps."""
        try:
            content = repo.get_contents(dep_file)
            if not content.decoded_content:
                return
            code = content.decoded_content.decode("utf-8")
            if dep_file == "requirements.txt":
                unpinned = sum(1 for line in code.split("\n") if line.strip() and not line.strip().startswith("#") and "==" not in line and ">=" not in line and "~=" not in line)
                if unpinned > 0:
                    problems["dependencies"].append(f"Found {unpinned} unpinned dependencies in requirements.txt (risk of sudden breakage)")
            elif dep_file == "package.json":
                import json
                data = json.loads(code)
                deps = data.get("dependencies", {})
                unpinned = sum(1 for v in deps.values() if isinstance(v, str) and ("^" in v or "~" in v or "*" in v or v == "latest"))
                if unpinned > 0:
                    problems["dependencies"].append(f"Found {unpinned} unpinned/floating dependencies in package.json")
        except Exception as e:
            logger.warning("Failed to parse %s for %s: %s", dep_file, repo.full_name, e)

    def get_contributor_profiles(self, repo_obj, filters: Optional[dict] = None) -> list[dict]:
        """Get contributor info for a repo with optional filters.
        filters: dict with keys like 'country', 'gender', 'language'
        """
        repo = repo_obj
        contributors = []

        try:
            # ONLY pull the top 10 contributors to avoid crippling the 5000/hr Rate Limit
            for contributor in repo.get_contributors()[:10]:
                profile = {
                    "login": contributor.login,
                    "url": contributor.html_url,
                    "commits": contributor.contributions,
                    "name": contributor.name or "",
                    "company": contributor.company or "",
                    "location": contributor.location or "Unknown",
                    "bio": contributor.bio or "",
                    "public_repos": contributor.public_repos,
                    "followers": contributor.followers,
                    "following": contributor.following,
                }

                # Apply filters if provided
                if filters:
                    # Country filter
                    if "country" in filters and filters["country"] and filters["country"].lower() not in ("any", "all"):
                        if filters["country"].lower() not in profile["location"].lower():
                            continue

                    # Language filter (check bio/name for hints)
                    if "language" in filters and filters["language"] and filters["language"].lower() not in ("any", "all"):
                        lang_hints = [filters["language"].lower()]
                        target_text = (profile.get("bio", "") or "").lower() + (profile.get("company", "") or "").lower()
                        if not any(h in target_text for h in lang_hints):
                            continue

                # Gender detection from name (heuristic, not definitive!)
                gender = self._estimate_gender(profile["name"])
                profile["estimated_gender"] = gender

                if "gender" in filters and filters["gender"]:
                    if filters["gender"].lower() not in ("any", "all"):
                        if profile["estimated_gender"] != filters["gender"].lower():
                            continue

                contributors.append(profile)
        except Exception as e:
            logger.error("Error fetching contributors for %s: %s", repo.full_name, e)

        return contributors

    def _estimate_gender(self, name: str) -> str:
        """Heuristic gender estimate from name. Not deterministic!"""
        if not name:
            return "unknown"

        first = name.split()[0].lower().strip(".,!?")
        if first in self._MALE_NAMES:
            return "male"
        if first in self._FEMALE_NAMES:
            return "female"
        return "unknown"

    def check_if_fixed(self, repo_obj, problem_title: str, closed_issues=None) -> bool:
        """Check if a problem is already fixed in closed PRs or closed issues."""
        repo = repo_obj
        if not problem_title:
            return False
        keywords = problem_title.lower().split()[:3]
        if not keywords:
            return False

        issues_to_check = closed_issues if closed_issues is not None else repo.get_issues(state="closed")[:20]

        # Check closed issues
        for issue in issues_to_check:
            if issue.pull_request:
                # It was a PR — check if title matches
                if any(kw in issue.title.lower() for kw in keywords):
                    return True
            else:
                # Check comments for 'fixed' references
                try:
                    comments = issue.get_comments()
                    for comment in comments:
                        body_lower = comment.body.lower()
                        if any(w in body_lower for w in ("fixed", "resolved", "done", "patched", "merged")):
                            if any(kw in issue.title.lower() for kw in keywords):
                                return True
                except Exception as e:
                    logger.warning("Failed to read comments on %s#%d: %s", repo.full_name, issue.number, e)
        return False
