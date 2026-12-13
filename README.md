# CodePulse

**A clearer way to review code quality and security signals.**

CodePulse turns a source-code project into a focused review workflow. Teams can import a repository, run static analysis, inspect findings with file-level context, and share the results as reports.

## Why CodePulse matters

Code reviews are easier when potential risks and maintainability issues are visible in one place. CodePulse helps teams:

- Spot patterns that may deserve attention before release.
- See where a finding occurs and why it was raised.
- Review security and code-quality signals together.
- Share analysis results in downloadable reports.

Findings are **signals for human review**, not confirmed vulnerabilities. CodePulse does not claim that an automated scan replaces an engineer's judgment.

## Account access

CodePulse provides email-based account registration and sign-in. The social sign-in buttons are marked “Soon” in this demo and are not active.

### 1. Create an account

New users can register with their name, email address, and password.

<img src="docs/screenshots/account-01-sign-up.png" alt="CodePulse account registration screen" width="800">

### 2. Sign in

Returning users can sign in with their account credentials. The email and password fields in this documentation copy have been redacted.

<img src="docs/screenshots/account-02-log-in.png" alt="CodePulse sign-in screen with personal fields redacted" width="800">
## Product walkthrough

The screenshots follow the main workflow, from reviewing a project to sharing analysis results. Personal account details have been removed from the copies used here.

### 1. Project overview

The dashboard brings project status, recent analysis, findings, and available modules together.

<img src="docs/screenshots/showcase-01-dashboard.png" alt="CodePulse project dashboard" width="1000">

### 2. Bring a project into CodePulse

Import a source archive or connect a Git repository to begin a review.

<img src="docs/screenshots/showcase-02-project-import.png" alt="Import a project archive or Git repository" width="1000">

### 3. Choose an analysis

Start a scan and select the available analyzers for the project.

<img src="docs/screenshots/showcase-03-run-analysis.png" alt="Choose analyzers and start a project analysis" width="1000">

### 4. Review the completed scan

See the scan outcome, files analyzed, and a summary of the results.

<img src="docs/screenshots/showcase-04-analysis-results.png" alt="Completed analysis with a summary of analyzer results" width="1000">

### 5. Investigate security signals

Security findings include a severity, source location, and an explanation to help an engineer decide what to review next.

<img src="docs/screenshots/showcase-05-security-findings.png" alt="Security finding with location and explanation" width="1000">

### 6. Improve maintainability

CodePulse also highlights maintainability patterns, such as functions whose complexity may make them harder to understand or change.

<img src="docs/screenshots/showcase-06-maintainability-finding.png" alt="Maintainability finding showing a high-complexity function" width="1000">

### 7. Share the results

Download reports in JSON, HTML, or PDF, and revisit the analysis history.

<img src="docs/screenshots/showcase-07-reports.png" alt="Analysis history and downloadable reports" width="1000">

## Capabilities

- Project import from ZIP archives and Git repositories.
- Static analysis for security and code-quality patterns.
- Findings with severity, file and line references, code context, and review guidance.
- Analysis history and JSON, HTML, and PDF reports.
- Python, Jest, and Vitest test runs in isolated Docker containers when the sandbox images are built.
- Read-only GitHub Actions workflow history and GitHub deployment history for GitHub-imported projects.
- An optional OpenAI-compatible assistant configured on the server.

GitHub Actions and deployments are read-only in CodePulse: the app displays GitHub's existing
history and does not trigger workflows or deployments. Public repositories can be queried without a
token; private repositories require a server-side fine-grained token with read-only Actions and
Deployments permissions. The assistant needs an OpenAI-compatible API endpoint and model. These
credentials are optional and are never stored in the browser. The existing GitLab integration API
code is retained, while the CI/CD and Deployments pages use GitHub data.

## Technology

Django REST Framework · React · TypeScript · PostgreSQL · Redis · Celery · Docker

---

*The included demo project uses synthetic example code for demonstration. Analysis findings are heuristic indicators that should be reviewed in context.*
