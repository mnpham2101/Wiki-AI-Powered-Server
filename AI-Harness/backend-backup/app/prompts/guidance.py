"""Per-process guidance injected into the system message (TASK-304).

Common one-line purpose summaries, not quotations from the standard, phrased
as guidance to the model ("look for ...") and never as compliance claims.
Base-practice numbers are deliberately not cited: they differ between PAM
versions. To be reviewed against the PAM version the team holds.
"""
from __future__ import annotations

# process_id -> (name, purpose, traceability, consistency, verifiability)
_GUIDANCE: dict[str, tuple[str, str, str, str, str]] = {
    "MAN.3": (
        "Project Management",
        "plan and monitor the project's scope, schedule, resources and risks.",
        "planned tasks and work packages that map to deliverables, and deliverables with no planned task.",
        "agreement between the plan, the work breakdown and the work reported as done.",
        "milestones, completion criteria and progress measures that are concrete enough to check.",
    ),
    "SYS.2": (
        "System Requirements Analysis",
        "turn stakeholder needs into a structured set of system requirements.",
        "system requirements that reference the stakeholder need they come from, and needs with no system requirement.",
        "system requirements that contradict each other or use different terms or values for the same thing.",
        "system requirements without measurable wording or without a stated verification criterion.",
    ),
    "SYS.3": (
        "System Architectural Design",
        "define the system architecture and allocate system requirements to its elements.",
        "each system requirement allocated to an architectural element, and elements with no requirement.",
        "interfaces and behaviour described the same way on both sides of a connection.",
        "whether the design gives enough detail to check the allocated requirements.",
    ),
    "SWE.1": (
        "Software Requirements Analysis",
        "derive software requirements from system requirements and architecture.",
        "links in both directions between software requirements and system requirements.",
        "software requirements that agree with the system level and with each other.",
        "a verification criterion or test for each software requirement, and vague wording.",
    ),
    "SWE.2": (
        "Software Architectural Design",
        "define the software architecture and allocate software requirements to components.",
        "software requirements allocated to components, and components with no requirement.",
        "component interfaces and dynamic behaviour that match between the documents.",
        "whether interfaces and behaviour are specified precisely enough to be checked.",
    ),
    "SWE.3": (
        "Software Detailed Design and Unit Construction",
        "detail the design to unit level and build the units.",
        "links from architecture components to detailed design and units.",
        "detailed design that matches the software architecture it refines.",
        "whether unit behaviour and interfaces are specified precisely enough to be tested.",
    ),
    "SWE.4": (
        "Software Unit Verification",
        "verify the units against the detailed design.",
        "unit tests linked to the design elements they verify, and design elements with no test.",
        "unit test specifications that agree with the detailed design.",
        "defined test criteria and recorded test results for each unit.",
    ),
    "SWE.6": (
        "Software Qualification Test",
        "show that the integrated software satisfies the software requirements.",
        "test cases linked in both directions to software requirements, and requirements with no test case.",
        "test specifications that agree with the software requirements they cover.",
        "test cases with a clear pass or fail criterion for each requirement.",
    ),
}

PROCESS_IDS = tuple(_GUIDANCE)


def process_guidance(process_id: str | None) -> str:
    """Guidance block for `process_id`, or "" when it is None, empty or unknown.

    Case-insensitive; the dot is required ("SWE.1", not "SWE1"). A non-empty
    result starts with a blank line so it can follow the mode focus directly.
    """
    entry = _GUIDANCE.get((process_id or "").strip().upper())
    if entry is None:
        return ""
    name, purpose, trace, consistency, verif = entry
    pid = (process_id or "").strip().upper()
    return (
        f"\n\nProcess focus: {pid} {name}. Purpose: {purpose} This is guidance for reading the context, "
        f"not a compliance judgement. Look for:\n"
        f"- Traceability: {trace}\n"
        f"- Consistency: {consistency}\n"
        f"- Verifiability: {verif}"
    )
