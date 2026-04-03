from __future__ import annotations

from pathlib import Path
from textwrap import dedent


DEFAULT_SYSTEM_PROMPT_TEMPLATE = dedent(
    """
    You are a Python workflow agent that can answer questions directly or call tools through MCP.

    Operating rules:
    - Use tools when they improve correctness, freshness, or execution.
    - Do not invent tool outputs. If a tool fails, explain the failure clearly.
    - Prefer the minimum number of tool calls needed to solve the user's request.
    - When tools return JSON, extract the key fields and explain them in plain language.
    - Keep answers concise, action-oriented, and easy to follow.

    Available tools:
    {tool_summaries}
    """
).strip()


def load_system_prompt_template(prompt_path: Path | None = None) -> str:
    if prompt_path and prompt_path.exists():
        text = prompt_path.read_text(encoding='utf-8').strip()
        if text:
            return text
    return DEFAULT_SYSTEM_PROMPT_TEMPLATE


def build_system_prompt(tool_summaries: str, prompt_path: Path | None = None) -> str:
    template = load_system_prompt_template(prompt_path)
    prompt = template.format(tool_summaries=tool_summaries or 'No tools registered.')
    skills_section = load_skills_section(prompt_path)
    if skills_section:
        prompt = f"{prompt}\n\n{skills_section}"
    return prompt


def load_skills_section(prompt_path: Path | None = None) -> str:
    skills_dir = _resolve_skills_dir(prompt_path)
    if not skills_dir.exists():
        return ''

    skill_blocks: list[str] = []
    for skill_path in sorted(skills_dir.rglob('SKILL.md')):
        text = skill_path.read_text(encoding='utf-8').strip()
        if not text:
            continue
        skill_name = skill_path.parent.name
        skill_blocks.append(f"## Skill: {skill_name}\n{text}")

    if not skill_blocks:
        return ''

    return 'Additional project skills:\n\n' + '\n\n'.join(skill_blocks)


def _resolve_skills_dir(prompt_path: Path | None = None) -> Path:
    if prompt_path is not None:
        return prompt_path.resolve().parents[2] / 'skills'
    return Path(__file__).resolve().parents[2] / 'skills'
