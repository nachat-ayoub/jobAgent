"""Offline fit estimate smoke benchmark. Fictional profile and job listings only."""
import json
from pathlib import Path
import sys
from time import perf_counter
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.discovery.rules import relevance_priority  # noqa: E402
from app.matching.rules import evaluate  # noqa: E402

PROFILE = [SimpleNamespace(section=section, value=value, fields={}) for section,value in [
    ("programming","JavaScript"),("programming","TypeScript"),("programming","C++"),
    ("framework","React"),("framework","Next.js"),("skill","REST API"),
    ("skill","PostgreSQL"),("skill","Docker"),("skill","Linux"),
]] + [SimpleNamespace(section="project",value="Fictional API workspace",fields={
    "responsibilities":"Built REST APIs, database migrations and React frontend; deployed Docker services.",
    "technologies":"JavaScript TypeScript React PostgreSQL Docker",
})]
CASES = [
    ("Backend APIs", "Backend Developer Intern","Responsibilities: Build REST APIs and database services. Required: TypeScript and PostgreSQL.",False),
    ("Frontend", "Frontend React Internship","Responsibilities: Develop user interfaces. Required: React and TypeScript.",False),
    ("Role only", "Software engineering internship","Responsibilities: Develop maintainable web APIs and relational databases.",False),
    ("Excerpt", "Backend developer internship","Develop REST APIs.",True),
    ("Title only", "Frontend developer internship","",True),
    ("Transferable", "Frontend Angular internship","Required: Angular. Responsibilities: Develop web user interfaces.",False),
    ("Embedded stretch", "Embedded software internship","Required: C++ and Embedded Linux. Responsibilities: Develop embedded systems.",False),
    ("FPGA stretch", "Hardware verification internship","Required: FPGA, VHDL and RTL. Responsibilities: Hardware verification.",False),
    ("Office unrelated", "Accounting internship","Prepare financial reports and tax filings.",False),
    ("Generic", "Stage PFE","Learn about our departments.",True),
]
def run():
    for name,title,description,snippet in CASES:
        job=SimpleNamespace(title=title,description=description,location="Morocco",
            priority=relevance_priority(title,description),description_is_snippet=snippet,
            eligibility_review=None)
        start=perf_counter()
        result=evaluate(job,PROFILE)
        print(json.dumps({"case":name,"fit":result["fit_estimate"],"confidence":result["fit_confidence"],
            "status":result["fit_status"],"strict":None if snippet else result["score"],
            "elapsed_ms":round((perf_counter()-start)*1000,2)},ensure_ascii=False))
if __name__ == "__main__":
    run()
