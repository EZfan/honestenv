"""Normalize chat and agent trajectory payloads into ATIF-shaped documents."""

from __future__ import annotations

import json
import re
from typing import Any

_BASH_FENCE_RE = re.compile(r"```(?:bash|sh|shell|zsh)\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_ROLE_TO_SOURCE = {
    "user": "user",
    "human": "user",
    "system": "user",
    "assistant": "agent",
    "agent": "agent",
    "tool": "tool",
    "function": "tool",
}


def _text_content(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, dict):
                if isinstance(item.get("text"), str):
                    parts.append(item["text"])
                elif isinstance(item.get("content"), str):
                    parts.append(item["content"])
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)
    if isinstance(value, dict) and isinstance(value.get("content"), str):
        return value["content"]
    return str(value)


def _bash_calls_from_text(text: str, *, prefix: str) -> list[dict[str, Any]]:
    calls: list[dict[str, Any]] = []
    for index, match in enumerate(_BASH_FENCE_RE.finditer(text)):
        command = match.group(1).strip()
        if not command:
            continue
        calls.append(
            {
                "tool_call_id": f"{prefix}_bash_{index + 1}",
                "function_name": "bash",
                "arguments": {"command": command},
            }
        )
    return calls


def _openai_tool_calls(raw: Any, *, prefix: str) -> list[dict[str, Any]]:
    if not isinstance(raw, list):
        return []
    calls: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        func = item.get("function") if isinstance(item.get("function"), dict) else item
        name = (
            (func or {}).get("name")
            or item.get("function_name")
            or item.get("name")
            or "tool"
        )
        arguments = (func or {}).get("arguments", item.get("arguments", {}))
        if isinstance(arguments, str) and arguments.strip():
            try:
                arguments = json.loads(arguments)
            except json.JSONDecodeError:
                arguments = {"raw": arguments}
        if not isinstance(arguments, dict):
            arguments = {"value": arguments}
        call_id = item.get("id") or item.get("tool_call_id") or f"{prefix}_tool_{index + 1}"
        calls.append(
            {
                "tool_call_id": str(call_id),
                "function_name": str(name),
                "arguments": arguments,
            }
        )
    return calls


def _observation_result(content: str, *, call_id: str | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"content": content}
    if call_id:
        item["source_call_id"] = call_id
    return {"results": [item]}


def _append_tool_observation(step: dict[str, Any], content: str, *, call_id: str | None) -> None:
    observation = step.get("observation")
    if not isinstance(observation, dict):
        observation = {"results": []}
        step["observation"] = observation
    results = observation.get("results")
    if not isinstance(results, list):
        results = []
        observation["results"] = results
    entry: dict[str, Any] = {"content": content}
    if call_id:
        entry["source_call_id"] = call_id
    results.append(entry)


def _new_step(*, step_id: int, source: str, message: str) -> dict[str, Any]:
    return {"step_id": step_id, "source": source, "message": message}


def _reward_from_fields(data: dict[str, Any]) -> tuple[Any | None, bool | None]:
    reward: Any | None = None
    for key in ("reward", "score", "rewards", "passed", "resolved"):
        if key not in data:
            continue
        value = data[key]
        if key == "passed" and isinstance(value, bool):
            reward = 1.0 if value else 0.0
            break
        if key == "resolved" and isinstance(value, bool):
            reward = 1.0 if value else 0.0
            break
        reward = value
        break
    info = data.get("info")
    if reward is None and isinstance(info, dict):
        for key in ("reward", "score", "resolved"):
            if key in info:
                value = info[key]
                if key == "resolved" and isinstance(value, bool):
                    reward = 1.0 if value else 0.0
                else:
                    reward = value
                break
    valid: bool | None = None
    if isinstance(data.get("reward_valid"), bool):
        valid = data["reward_valid"]
    elif isinstance(info, dict) and isinstance(info.get("reward_valid"), bool):
        valid = info["reward_valid"]
    elif reward is not None:
        valid = True
    return reward, valid


def _task_id_from(data: dict[str, Any]) -> str | None:
    for key in ("task_id", "instance_id", "id", "prompt_id", "trial_name"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    info = data.get("info")
    if isinstance(info, dict):
        for key in ("task_id", "instance_id", "task_name"):
            value = info.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def _sidecar_metadata(data: dict[str, Any], *, verifier_log: str = "") -> dict[str, Any]:
    info = data.get("info") if isinstance(data.get("info"), dict) else {}
    reward, reward_valid = _reward_from_fields(data)
    exit_status = data.get("exit_status")
    if exit_status is None and isinstance(info, dict):
        exit_status = info.get("exit_status")
    if exit_status is None:
        outer_meta = data.get("metadata")
        if isinstance(outer_meta, dict) and outer_meta.get("exit_code") is not None:
            exit_status = outer_meta.get("exit_code")
    verifier_exit: int | None = None
    if isinstance(exit_status, int):
        verifier_exit = exit_status
    elif isinstance(exit_status, str) and exit_status.strip().isdigit():
        verifier_exit = int(exit_status.strip())
    submission = data.get("submission")
    if submission is None and isinstance(info, dict):
        submission = info.get("submission")
    sidecar = {
        "reward": reward,
        "reward_valid": reward_valid,
        "exit_status": exit_status,
        "verifier_exit_code": verifier_exit,
        "submission": submission,
        "task_id": _task_id_from(data),
        "verifier_log": verifier_log,
    }
    return {"honestenv": {k: v for k, v in sidecar.items() if v is not None}}


def messages_to_atif(messages: list[Any], *, agent_name: str = "rollout") -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    step_id = 0
    last_agent: dict[str, Any] | None = None
    prefix = "msg"
    for message in messages:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role") or message.get("source") or "user").lower()
        source = _ROLE_TO_SOURCE.get(role, "user")
        text = _text_content(message.get("content", message.get("message")))
        if role in ("tool", "function"):
            target = last_agent if last_agent is not None else (steps[-1] if steps else None)
            call_id = message.get("tool_call_id") or message.get("call_id")
            if isinstance(target, dict):
                _append_tool_observation(target, text, call_id=str(call_id) if call_id else None)
            else:
                step_id += 1
                stub = _new_step(step_id=step_id, source="agent", message="")
                _append_tool_observation(stub, text, call_id=str(call_id) if call_id else None)
                steps.append(stub)
                last_agent = stub
            continue
        step_id += 1
        step = _new_step(step_id=step_id, source=source, message=text)
        if source == "agent":
            tool_calls = _openai_tool_calls(message.get("tool_calls"), prefix=prefix)
            tool_calls.extend(_bash_calls_from_text(text, prefix=prefix))
            if tool_calls:
                step["tool_calls"] = tool_calls
            last_agent = step
        else:
            last_agent = None
        steps.append(step)
    return {
        "schema_version": "ATIF-v1.8",
        "agent": {"name": agent_name, "version": "1"},
        "steps": steps,
    }


def swe_agent_trajectory_to_atif(trajectory: list[Any], *, info: dict[str, Any] | None = None) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    step_id = 0
    for item in trajectory:
        if not isinstance(item, dict):
            continue
        thought = _text_content(item.get("thought"))
        action = _text_content(item.get("action"))
        observation = _text_content(item.get("observation"))
        message = thought
        if action:
            message = f"{message}\n{action}".strip() if message else action
        step_id += 1
        step = _new_step(step_id=step_id, source="agent", message=message)
        if action.strip():
            step["tool_calls"] = [
                {
                    "tool_call_id": f"swe_{step_id}",
                    "function_name": "bash",
                    "arguments": {"command": action.strip()},
                }
            ]
        if observation:
            step["observation"] = _observation_result(observation, call_id=f"swe_{step_id}")
        steps.append(step)
    payload: dict[str, Any] = {
        "schema_version": "ATIF-v1.8",
        "agent": {"name": "swe-agent", "version": "1"},
        "steps": steps,
    }
    if info:
        payload["metadata"] = _sidecar_metadata({"info": info}, verifier_log=observation if trajectory else "")
    return payload


def normalize_rollout_object(data: dict[str, Any], *, agent_name: str = "rollout") -> dict[str, Any]:
    messages = data.get("messages")
    if isinstance(messages, list):
        document = messages_to_atif(messages, agent_name=agent_name)
    else:
        trajectory = data.get("trajectory") or data.get("turns")
        if isinstance(trajectory, list) and trajectory and isinstance(trajectory[0], dict):
            if "action" in trajectory[0] or "observation" in trajectory[0]:
                info = data.get("info") if isinstance(data.get("info"), dict) else {}
                document = swe_agent_trajectory_to_atif(trajectory, info=info)
            else:
                document = messages_to_atif(trajectory, agent_name=agent_name)
        else:
            prompt = _text_content(data.get("prompt"))
            response = _text_content(data.get("response"))
            msgs: list[dict[str, Any]] = []
            if prompt:
                msgs.append({"role": "user", "content": prompt})
            if response:
                msgs.append({"role": "assistant", "content": response})
            document = messages_to_atif(msgs, agent_name=agent_name)
    verifier_log = ""
    for step in document.get("steps", []):
        if not isinstance(step, dict):
            continue
        if step.get("source") == "user":
            verifier_log += _text_content(step.get("message")) + "\n"
        observation = step.get("observation")
        if isinstance(observation, dict):
            for result in observation.get("results", []) or []:
                if isinstance(result, dict):
                    verifier_log += _text_content(result.get("content")) + "\n"
    meta = _sidecar_metadata(data, verifier_log=verifier_log)
    document["metadata"] = {**(document.get("metadata") or {}), **meta}
    return document