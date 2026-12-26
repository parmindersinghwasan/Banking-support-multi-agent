"""
Classifier Agent

Input: unstructured user message.
Output: one of "Positive Feedback" | "Negative Feedback" | "Query" | "Unclassified".
"""

import json
from crewai import Agent, Task, Crew, Process

from llm import get_llm
from config import LABEL_POSITIVE, LABEL_NEGATIVE, LABEL_QUERY, VALID_LABELS

LABEL_UNCLASSIFIED = "Unclassified"

_classifier_agent = Agent(
    role="Banking Support Message Classifier",
    goal=(
        "Read an incoming banking customer support message and classify it "
        "precisely as one of: 'Positive Feedback', 'Negative Feedback', or 'Query'."
    ),
    backstory=(
        "You are a senior triage specialist at a digital bank's customer support "
        "desk. You have read thousands of customer messages and can instantly "
        "tell whether someone is thanking the bank, complaining about an unresolved "
        "problem, or asking a factual question (such as a ticket status). You are "
        "terse, accurate, and never add commentary."
    ),
    llm=get_llm(),
    verbose=False,
    allow_delegation=False,
)


def _build_task(message: str) -> Task:
    return Task(
        description=(
            "Classify the following customer message into exactly one category: "
            f"{', '.join(VALID_LABELS)}.\n\n"
            f'Customer message: "{message}"\n\n'
            "Rules:\n"
            "- 'Positive Feedback': thanking the bank, praising service, or satisfaction about a resolved issue.\n"
            "- 'Negative Feedback': complaining about an unresolved or ongoing problem (not just asking status).\n"
            "- 'Query': asking a factual question, most commonly checking a ticket status.\n\n"
            'Respond with ONLY a JSON object of the form {"label": "<one of the three categories>"}. '
            "No other text."
        ),
        expected_output='A JSON object like {"label": "Query"}',
        agent=_classifier_agent,
    )


def classify_message(message: str) -> str:
    """Return a validated label from config.VALID_LABELS, or 'Unclassified' on parse failure."""
    task = _build_task(message)
    crew = Crew(agents=[_classifier_agent], tasks=[task], process=Process.sequential, verbose=False)
    raw_result = str(crew.kickoff())
    return _parse_label(raw_result)


def _parse_label(raw_result: str) -> str:
    text = (raw_result or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()

    try:
        data = json.loads(text)
        label = str(data.get("label", "")).strip()
        if label in VALID_LABELS:
            return label
    except (json.JSONDecodeError, AttributeError, TypeError):
        pass

    matches = [candidate for candidate in VALID_LABELS if candidate.lower() in text.lower()]
    if len(matches) == 1:
        return matches[0]

    return LABEL_UNCLASSIFIED