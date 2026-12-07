"""Documentation Agent: writes the engineering summary for the workflow into
the workspace and returns it for the dashboard / final report."""
from pathlib import Path

def run(ctx: dict) -> dict:
    ws = Path(ctx["workspace"])
    summary = (
        f"# Engineering summary — workflow {ctx['workflow_id']}\n\n"
        f"- Requirement: {ctx['requirement']}\n"
        f"- Scenario: {ctx.get('scenario', 'brownfield')}\n"
        f"- Change: {ctx.get('change_summary', 'see task outputs')}\n"
        f"- Tests: {ctx.get('test_summary', 'see testing task')}\n"
        f"- Review: {ctx.get('review_note', 'see review task')}\n"
        "- Approval: human approval required before merge; rollback available on reject.\n"
    )
    out = ws / "ENGINEERING_SUMMARY.md"
    out.write_text(summary, encoding="utf-8")
    return {"agent": "documentation", "summary": summary, "file": "ENGINEERING_SUMMARY.md"}
