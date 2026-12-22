"""Offline lexical baseline on synthetic matching cases."""
import json
import re

CASES = (
    (["Keep a Python verification suite", "French C1", "Docker deployment"],
     ["Implemented Python unit tests"], [0]),
    (["Assurer la traçabilité Jira", "Développer des applications IA générative", "Permis B"],
     ["Intégré Gemini API pour une application IA générative"], [1]),
    (["Automate intake and status tracking", "Train an LLM", "Perform payroll"],
     ["Implemented queueing and automate status tracking"], [0]),
    (["Valider des composants FPGA", "Programmer en C", "Maîtriser VHDL", "Rédiger un plan de test"],
     ["Programmer en C dans un projet de systèmes"], [1]),
)


def lexical_baseline(criteria, evidence):
    def tokens(value):
        return set(re.findall(r"\w{3,}", value.casefold())) - {"and", "the", "une", "des", "les", "dans", "pour"}

    evidence_terms = tokens(" ".join(evidence))
    overlap = [len(tokens(criterion) & evidence_terms) for criterion in criteria]
    best = max(overlap, default=0)
    return [index for index, score in enumerate(overlap) if score == best and score > 0]


if __name__ == "__main__":
    for index, (criteria, evidence, expected) in enumerate(CASES, 1):
        result = lexical_baseline(criteria, evidence)
        print(json.dumps(dict(case=index, expected=expected, lexical_baseline=result, exact=result == expected)))
