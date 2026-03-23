"""fixitnow - Flask app: paste error log, get automatic fix PR."""

import os
import traceback

from dotenv import load_dotenv
from flask import Flask, render_template, request

from error_parser import ErrorParser
from fix_generator import FixGenerator
from guardrails import GuardrailChecker
from pr_creator import PRCreator
from repo_analyzer import RepoAnalyzer

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")


@app.route("/")
def index():
    """Landing page with error paste form."""
    return render_template("index.html")


@app.route("/fix", methods=["POST"])
def fix():
    """Process error log and create fix PR."""
    error_log = request.form.get("error_log", "").strip()
    repo_url = request.form.get("repo_url", "").strip()
    model = request.form.get("model", "gpt-4o-mini")
    github_token = request.form.get("github_token", "").strip() or os.environ.get("GITHUB_TOKEN", "")
    openai_key = request.form.get("openai_key", "").strip() or os.environ.get("OPENAI_API_KEY", "")

    errors = []
    if not error_log:
        errors.append("Error log is required")
    if not repo_url:
        errors.append("Repository URL is required")
    if not github_token:
        errors.append("GitHub token is required (form or GITHUB_TOKEN env)")
    if not openai_key:
        errors.append("OpenAI API key is required (form or OPENAI_API_KEY env)")

    if errors:
        return render_template("index.html", errors=errors, error_log=error_log, repo_url=repo_url)

    try:
        # Step 1: Parse the error log
        parser = ErrorParser()
        parsed = parser.parse(error_log)

        if not parsed["error_type"]:
            return render_template("result.html",
                                   success=False,
                                   error="Could not parse any recognizable error from the log.",
                                   parsed=parsed)

        # Step 2: Analyze the repository
        analyzer = RepoAnalyzer(github_token=github_token)
        owner, repo_name = analyzer.parse_repo_url(repo_url)
        repo_context = analyzer.get_context(owner, repo_name, parsed)

        # Step 3: Generate fix
        generator = FixGenerator(api_key=openai_key, model=model)
        fix_result = generator.generate(parsed, repo_context)

        # Step 4: Safety checks
        guardrails = GuardrailChecker()
        safety = guardrails.check(fix_result)

        if not safety["passed"]:
            return render_template("result.html",
                                   success=False,
                                   error=f"Safety check failed: {', '.join(safety['violations'])}",
                                   parsed=parsed,
                                   fix=fix_result)

        # Step 5: Create PR
        pr_creator = PRCreator(github_token=github_token)
        pr_result = pr_creator.create(owner, repo_name, parsed, fix_result)

        return render_template("result.html",
                               success=True,
                               parsed=parsed,
                               fix=fix_result,
                               pr=pr_result)

    except Exception as e:
        tb = traceback.format_exc()
        return render_template("result.html",
                               success=False,
                               error=f"Error: {str(e)}",
                               traceback=tb,
                               parsed=locals().get("parsed"))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=True, port=port)
