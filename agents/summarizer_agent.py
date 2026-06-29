"""Summarizer agent: asks a local Ollama model for a plain-English PR summary."""
import os

from langchain_core.prompts import ChatPromptTemplate
from langchain_ollama import ChatOllama

from memory.state import PRReviewState

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are a senior engineer summarizing a GitHub pull request diff for a "
            "teammate who has not seen it yet. Be concise and concrete.",
        ),
        (
            "human",
            "Here is the unified diff for PR #{pr_number} in {repo}:\n\n"
            "```diff\n{diff}\n```\n\n"
            "Respond in exactly this structure:\n"
            "**What changed:** <1-3 sentences>\n"
            "**Why it matters:** <1-2 sentences>\n"
            "**What to focus on:** <1-3 bullet points for the reviewer>",
        ),
    ]
)


def _get_llm() -> ChatOllama:
    return ChatOllama(
        model=os.environ.get("OLLAMA_MODEL", "llama3.1:8b"),
        base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0.2,
    )


def run_summarizer_agent(state: PRReviewState) -> dict:
    diff = state.get("diff", "")
    # Keep the prompt within a reasonable context window for local models.
    truncated_diff = diff[:12000]

    chain = PROMPT | _get_llm()
    response = chain.invoke(
        {"pr_number": state["pr_number"], "repo": state["repo"], "diff": truncated_diff}
    )
    return {"summary": response.content}
