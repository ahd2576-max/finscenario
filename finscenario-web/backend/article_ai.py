import json
import re
import unicodedata
from difflib import SequenceMatcher


SUGGESTION_FIELDS = {
    "follow_up_questions": {"type": "array", "items": {"type": "string"}},
    "keywords": {"type": "array", "items": {"type": "string"}},
}
ANSWER_PREFIX = re.compile(r'^\s*(?:```(?:json)?\s*)?\{\s*"answer"\s*:\s*', re.IGNORECASE)


def response_format(with_answer):
    properties = ({"answer": {"type": "string"}, **SUGGESTION_FIELDS} if with_answer else SUGGESTION_FIELDS)
    return {"format": {"type": "json_schema", "name": "article_chat" if with_answer else "article_starters",
                       "strict": True, "schema": {"type": "object", "properties": properties,
                                                  "required": list(properties), "additionalProperties": False}}}


def output_text(result):
    return "\n".join(
        part.get("text") or part.get("refusal", "") for item in result["output"] if item["type"] == "message"
        for part in item["content"] if part["type"] in {"output_text", "refusal"}
    ).strip()


def question_key(value):
    return "".join(char for char in unicodedata.normalize("NFKC", value).casefold() if char.isalnum())


def suggestions(parsed, asked=()):
    if not isinstance(parsed, dict):
        return {}
    for field in SUGGESTION_FIELDS:
        limit = 180 if field == "follow_up_questions" else 60
        values = parsed.get(field)
        if not isinstance(values, list) or any(
            not isinstance(item, str) or not item.strip() or len(item.strip()) > limit for item in values
        ):
            return {}
    questions = []
    seen = [question_key(item) for item in asked]
    for question in parsed["follow_up_questions"]:
        key = question_key(question)
        if not key or any(previous and SequenceMatcher(None, previous, key).ratio() >= .84 for previous in seen):
            continue
        seen.append(key)
        questions.append(question.strip())
    keywords = {}
    for keyword in parsed["keywords"]:
        key = question_key(keyword)
        if key:
            keywords.setdefault(key, keyword.strip())
    return {"follow_up_questions": questions[:3], "keywords": list(keywords.values())[:3]}


def parse_chat(raw, asked):
    try:
        parsed = json.loads(raw)
    except ValueError:
        prefix = ANSWER_PREFIX.match(raw)
        if prefix:
            try:
                answer, _ = json.JSONDecoder().raw_decode(raw, prefix.end())
                if isinstance(answer, str) and answer.strip():
                    return {"answer": answer.strip()[:6000]}
            except ValueError:
                pass
        return {"answer": raw[:6000]}
    if not isinstance(parsed, dict) or not isinstance(parsed.get("answer"), str) or not parsed["answer"].strip():
        return {"answer": raw[:6000]}
    return {"answer": parsed["answer"].strip()[:6000], **suggestions(parsed, asked)}
