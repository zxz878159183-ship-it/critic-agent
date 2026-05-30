import json
from typing import Any, Dict, List

from pydantic import ValidationError

from contract import DecisionContract
from llm import chat_json, verify
from prompts import SYSTEM_PROMPT


def _schema_instruction() -> str:
    schema = DecisionContract.model_json_schema()
    return (
        "请根据用户问题输出一个严格符合以下 JSON Schema 的 JSON 对象。"
        "字段名必须保持英文，不要输出 schema 本身。\n"
        f"{json.dumps(schema, ensure_ascii=False)}"
    )


def _parse_contract(raw_content: str) -> DecisionContract:
    try:
        data: Dict[str, Any] = json.loads(raw_content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"模型返回的内容不是合法 JSON: {exc}") from exc

    return DecisionContract.model_validate(data)


def _build_user_content(question: str, feedback: str | None = None) -> str:
    parts = [question, _schema_instruction()]
    if feedback:
        parts.append(
            "质量审查员指出以下不达标项。请把这些反馈落实到修正版 JSON 中，"
            "仍然只输出合法 JSON 对象，不要解释。\n"
            f"{feedback}"
        )
    return "\n\n".join(parts)


def _messages(question: str, feedback: str | None = None) -> List[Dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": _build_user_content(question, feedback)},
    ]


def _generate_once(question: str, feedback: str | None = None) -> DecisionContract:
    raw_content = chat_json(_messages(question, feedback))
    return _parse_contract(raw_content)


def generate(question: str) -> DecisionContract:
    generation_calls = 0

    try:
        contract = _generate_once(question)
        generation_calls += 1
    except (ValueError, ValidationError) as exc:
        generation_calls += 1
        contract = _generate_once(
            question,
            (
                "上一次输出没有通过 DecisionContract 校验。"
                "请修正字段、类型和必填项。\n\n"
                f"校验错误：\n{exc}"
            ),
        )
        generation_calls += 1

    feedback = verify(contract.model_dump_json(ensure_ascii=False))
    print(f"[verify] {feedback}")
    if feedback == "PASS":
        return contract

    if generation_calls >= 2:
        return contract

    return _generate_once(question, feedback)
