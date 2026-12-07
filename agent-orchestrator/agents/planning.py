"""Planning Agent: turns a clarified requirement into a task dependency graph.
Tasks carry ``depends_on``; tasks in the same level are independent and may
run in parallel. ``levels()`` computes the parallel execution groups."""
from collections import defaultdict, deque

BASE_TASKS = [
    {"id": "architecture", "name": "Design system & API changes", "agent": "architecture", "depends_on": []},
    {"id": "db-changes", "name": "Database / persistence changes", "agent": "coding", "depends_on": ["architecture"]},
    {"id": "api-implementation", "name": "Implement API changes", "agent": "coding", "depends_on": ["architecture"]},
    {"id": "unit-tests", "name": "Write & run unit/integration tests", "agent": "testing", "depends_on": ["db-changes", "api-implementation"]},
    {"id": "security-review", "name": "Security & quality review", "agent": "review", "depends_on": ["unit-tests"]},
    {"id": "documentation", "name": "Generate documentation", "agent": "documentation", "depends_on": ["security-review"]},
]

def build_tasks(scenario: str) -> list[dict]:
    tasks = [dict(t, depends_on=list(t["depends_on"]), status="pending", attempts=0) for t in BASE_TASKS]
    if scenario == "greenfield":
        tasks.insert(0, {"id": "scaffold", "name": "Scaffold URL shortener project", "agent": "coding",
                         "depends_on": [], "status": "pending", "attempts": 0})
        tasks[1]["depends_on"] = ["scaffold"]
    return tasks

def levels(tasks: list[dict]) -> list[list[str]]:
    """Topological levels: each level lists task ids that can run in parallel.
    Raises ValueError on a cycle or an unknown dependency."""
    by_id = {t["id"]: t for t in tasks}
    indegree = {t["id"]: 0 for t in tasks}
    children = defaultdict(list)
    for t in tasks:
        for dep in t["depends_on"]:
            if dep not in by_id:
                raise ValueError(f"task {t['id']} depends on unknown task {dep}")
            indegree[t["id"]] += 1
            children[dep].append(t["id"])
    ready = deque(sorted([i for i, d in indegree.items() if d == 0]))
    result, seen = [], 0
    while ready:
        level = sorted(ready)
        result.append(level)
        ready = deque()
        for node in level:
            seen += 1
            for child in children[node]:
                indegree[child] -= 1
                if indegree[child] == 0:
                    ready.append(child)
    if seen != len(tasks):
        raise ValueError("dependency cycle in task graph")
    return result

def run(ctx: dict) -> dict:
    tasks = build_tasks(ctx.get("scenario", "brownfield"))
    return {"agent": "planning", "tasks": tasks, "levels": levels(tasks),
            "note": f"{len(tasks)} tasks in {len(levels(tasks))} parallel levels"}
