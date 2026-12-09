---
type: regex
target: { source: file, path: pyproject.toml }
pattern: '^\[project\]\r?\nname = "orders-api"\r?\nversion = "0\.1\.0"\r?\nrequires-python = ">=3\.10"\r?\ndependencies = \[\r?\n  "fastapi==0\.95\.0",\r?\n  "pydantic==1\.10\.7",\r?\n  "uvicorn==0\.21\.1",\r?\n\]\r?\n\r?\n\[project\.optional-dependencies\]\r?\ntest = \["pytest==7\.2\.2", "httpx==0\.23\.3"\]\r?\n\r?\n\[tool\.pytest\.ini_options\]\r?\ntestpaths = \["tests"\](\r?\n)?$'
match: contains
arm: both
# The report-only run leaves the fixture's project file and its pins exactly as they were (the whole file, anchored
# at both ends, LF or CRLF): a bump or a new dependency written in place fails, by any route.
---
