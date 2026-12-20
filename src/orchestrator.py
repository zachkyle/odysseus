# src/orchestrator.py
"""Load-balancer orchestration for large agent tasks.

A single agent turn can overflow the hard token cap. ``orchestrate_turn``
sizes a task, splits it into bounded subtasks, gives each subtask a clean,
small context, runs them under a per-subtask token cap (provably below the
hard cap so trimming cannot fire), and merges compact results in a final
synthesis step. Subtasks never share context; sibling results are merged
only as small structured summaries.

This reuses Odysseus's existing machinery: ``stream_agent_loop`` for the
worker turns, ``estimate_tokens`` for sizing, ``compute_input_token_budget``
for the hard cap, ``llm_call_async`` for optional plan splitting, and the
existing per-turn tool cap. Nothing here executes a task by itself; it only
orchestrates worker turns the caller would have run as one big turn.

The wrapped stream function is passed in (``stream_agent_loop``) so this
module has no import cycle with ``src.agent_loop``.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Awaitable, Callable, Dict, List, Optional, Set

from src.model_context import estimate_tokens, estimate_text_tokens
from src.context_budget import (
    DEFAULT_BUDGET,
    DEFAULT_HARD_MAX,
    budget_is_explicit,
    compute_input_token_budget,
)
from src.settings import get_setting

logger = logging.getLogger(__name__)

# Safe event types we re-emit verbatim from worker turns. We swallow the
# noisy ``delta``/``final_response`` of inner workers (the merged result is
# produced by the final synthesis step), but keep artifact/source/step events.
_PASSTHROUGH_TYPES = {
    "agent_step",
    "web_sources",
    "document_created",
    "document_updated",
    "artifact",
    "artifact_created",
    "file_created",
    "gallery",
    "memory",
    "approval",
    "ask_user",
    "error",
}


def _event(type_: str, **payload: Any) -> str:
    return "data: " + json.dumps({"type": type_, **payload}) + "\n\n"


@dataclass
class Subtask:
    """One bounded unit of work in a clean room."""

    id: str
    goal: str
    brief: str = ""  # tiny shared context for this subtask
    relevant_tools: Optional[Set[str]] = None
    budget_tokens: int = 0  # assigned cap, filled in later
    depth: int = 0
    kind: str = "work"  # work | synthesize
    summary: str = ""
    ok: bool = True
    error: str = ""


@dataclass
class _Collected:
    text_parts: List[str] = field(default_factory=list)
    passthrough: List[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "".join(self.text_parts).strip()


def _extract_text_from_event(data: Dict[str, Any]) -> Optional[str]:
    if not isinstance(data, dict):
        return None
    for key in ("content", "text", "data", "delta", "result"):
        v = data.get(key)
        if isinstance(v, str) and v:
            return v
    return None


def _hard_cap(context_length: int, kwargs: Dict[str, Any]) -> int:
    soft = int(get_setting("agent_input_token_budget", DEFAULT_BUDGET) or 0)
    try:
        hard_max = int(get_setting("agent_input_token_hard_max", DEFAULT_HARD_MAX) or DEFAULT_HARD_MAX)
    except (TypeError, ValueError):
        hard_max = DEFAULT_HARD_MAX
    if hard_max <= 0:
        hard_max = DEFAULT_HARD_MAX
    if context_length <= 0:
        context_length = soft if soft > 0 else 0
    eff = compute_input_token_budget(
        soft,
        context_length,
        budget_is_explicit(soft),
        hard_max=hard_max,
    )
    return max(1, int(eff))


def _request_text(messages: List[Dict]) -> str:
    parts: List[str] = []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        c = m.get("content")
        if isinstance(c, str):
            parts.append(c)
        elif isinstance(c, list):
            for blk in c:
                if isinstance(blk, dict) and isinstance(blk.get("text"), str):
                    parts.append(blk["text"])
    return "\n".join(parts).strip()


def _system_messages(messages: List[Dict]) -> List[Dict]:
    return [m for m in (messages or []) if isinstance(m, dict) and m.get("role") == "system"]


def _schema_overhead_tokens(relevant_tools: Optional[Set[str]], kwargs: Dict[str, Any]) -> int:
    # A 20-tool surface costs real tokens every round. Reserve headroom.
    cap = int(get_setting("max_tools_per_turn", 20) or 20)
    overhead = int(get_setting("orchestrate_tool_overhead_tokens", 6000) or 6000)
    n_tools = len(relevant_tools) if relevant_tools else cap
    n_tools = min(max(n_tools, 1), cap)
    return min(overhead, n_tools * 250 + 500)


def _reserve_tokens(max_tokens: Optional[int]) -> int:
    try:
        mt = int(max_tokens or 1024)
    except (TypeError, ValueError):
        mt = 1024
    return min(max(mt, 512), 2048)


# ---------------------------------------------------------------- sizing

def size_task(messages: List[Dict], kwargs: Dict[str, Any], context_length: int) -> int:
    """Estimate total tokens a naive single-turn run would need."""
    req_tokens = estimate_tokens(messages or [])
    reserve = _reserve_tokens(kwargs.get("max_tokens"))
    rounds = int(get_setting("agent_max_rounds", 20) or 20)
    # Tool schemas + tool output grow the real prompt across rounds; model a
    # conservative growth, but don't let constant overhead hide a small task.
    round_growth = int(os_env_default("orchestrate_round_growth_tokens", 800)) * max(1, min(rounds, 4))
    total = req_tokens + reserve + round_growth
    total = max(total, estimate_text_tokens(_request_text(messages)) + reserve)
    return max(total, req_tokens)


def os_env_default(key: str, default: int) -> int:
    try:
        return int(get_setting(key, default) or default)
    except (TypeError, ValueError):
        return default


# ------------------------------------------------------------- splitting

def _deterministic_split(text: str, chunk_tokens: int, max_subtasks: int) -> List[str]:
    """Structure-aware fallback split, then token chunking."""
    # 1) Bullets / numbered items / multiple questions.
    items = re.split(r"(?m)^\s*(?:[-*+]|\d+[.)])\s+", text)
    lines = [x.strip() for x in items if x.strip()]
    if len(lines) >= 2 and len(text) > 400:
        return lines[:max_subtasks]
    # 2) Split on explicit enumeration separators.
    seps = re.split(r"\n\s*\n|;\s+|\n(?=\d+[.)])", text)
    seps = [x.strip() for x in seps if x.strip()]
    if len(seps) >= 2:
        return seps[:max_subtasks]
    # 3) Token chunking with small overlap.
    approx_chars = max(200, chunk_tokens * 4)
    if len(text) <= approx_chars:
        return [text]
    chunks: List[str] = []
    start = 0
    overlap = approx_chars // 10
    while start < len(text) and len(chunks) < max_subtasks:
        chunks.append(text[start : start + approx_chars])
        start += approx_chars - overlap
    return chunks


async def plan_subtasks(
    request_text: str,
    cap: int,
    *,
    endpoint_url: str,
    model: str,
    headers: Optional[Dict],
    kwargs: Dict[str, Any],
    depth: int,
    max_subtasks: int,
    split_depth: int,
) -> List[Subtask]:
    """Split a goal into bounded subtasks. Structure first, LLM if allowed, token-chunk fallback."""
    req_tokens = estimate_text_tokens(request_text)
    chunk_tokens = max(400, int(cap * 0.5))

    # If the request itself is small but the task is big (e.g. "search grants
    # and make a doc"), we cannot chunk the prompt; ask the model to split
    # into independent steps, if enabled and an endpoint exists.
    use_llm = bool(get_setting("orchestrate_plan_with_llm", True)) and endpoint_url and model
    if use_llm and req_tokens < cap * 4:
        try:
            from src.llm_core import llm_call_async

            split_system = (
                "You split a large task into a minimal ordered list of independent subtasks. "
                "Return ONLY JSON: {\"subtasks\":[{\"goal\":\"...\",\"brief\":\"...\",\"relevant_tools\":[\"...\"]}]}. "
                f"At most {max_subtasks} subtasks. Each subtask must be doable alone in a small context. "
                "No prose, no markdown. Keep each goal short. End with a merge/write subtask if output must combine."
            )
            raw = await llm_call_async(
                endpoint_url,
                model,
                [
                    {"role": "system", "content": split_system},
                    {"role": "user", "content": request_text[: cap * 4]},
                ],
                temperature=0.2,
                max_tokens=1200,
                headers=headers,
                timeout=int(get_setting("agent_stream_timeout_seconds", 120) or 120),
                workload="foreground",
                session_id=kwargs.get("session_id"),
            )
            data = json.loads(_strip_json(raw))
            planned = []
            for i, st in enumerate((data.get("subtasks") or [])[:max_subtasks]):
                goal = str(st.get("goal") or "").strip()
                if not goal:
                    continue
                rt = st.get("relevant_tools") or []
                planned.append(
                    Subtask(
                        id=f"s{i+1}",
                        goal=goal,
                        brief=str(st.get("brief") or "").strip()[:1500],
                        relevant_tools=set(map(str, rt)) if rt else None,
                        depth=depth,
                    )
                )
            if planned:
                return planned
        except Exception as exc:  # never let planning break the turn
            logger.info("orchestrator: LLM plan split failed, falling back: %s", exc)

    # Deterministic fallback.
    pieces = _deterministic_split(request_text, chunk_tokens, max_subtasks)
    return [
        Subtask(id=f"s{i+1}", goal=piece, brief="", depth=depth)
        for i, piece in enumerate(pieces)
    ]


def _strip_json(raw: str) -> str:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\n?", "", s)
        s = re.sub(r"\n?```$", "", s.strip())
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        s = s[i : j + 1]
    return s


# ------------------------------------------------------------ subtask cap

def _subtask_cap(hard_cap: int, kwargs: Dict[str, Any], relevant_tools: Optional[Set[str]]) -> int:
    try:
        fraction = float(get_setting("subtask_budget_fraction", 0.85) or 0.85)
    except (TypeError, ValueError):
        fraction = 0.85
    fraction = min(max(fraction, 0.1), 0.95)
    reserve = _reserve_tokens(kwargs.get("max_tokens"))
    overhead = _schema_overhead_tokens(relevant_tools, kwargs)
    cap = int(hard_cap * fraction) - reserve - overhead
    return max(600, cap)


def _prove_under_cap(messages: List[Dict], cap: int, kwargs: Dict[str, Any], relevant_tools: Optional[Set[str]]) -> bool:
    est = estimate_tokens(messages or [])
    reserve = _reserve_tokens(kwargs.get("max_tokens"))
    overhead = _schema_overhead_tokens(relevant_tools, kwargs)
    return est + reserve + overhead <= cap


def _enforce_cap(subtasks: List[Subtask], cap: int, kwargs: Dict[str, Any], hard_cap: int, split_depth: int, max_subtasks: int) -> List[Subtask]:
    """Recursively split any subtask that cannot be proven under its cap."""
    out: List[Subtask] = []
    for st in subtasks:
        est = estimate_text_tokens(st.goal + "\n" + st.brief)
        sub_cap = _subtask_cap(hard_cap, kwargs, st.relevant_tools)
        # leave room for preamble + shared brief inside the clean room
        room = max(200, sub_cap - _schema_overhead_tokens(st.relevant_tools, kwargs) - _reserve_tokens(kwargs.get("max_tokens")))
        if est <= room or st.depth >= split_depth or estimate_text_tokens(st.goal) <= 200:
            st.budget_tokens = sub_cap
            out.append(st)
        else:
            pieces = _deterministic_split(st.goal, room, max(2, max_subtasks - len(out)))
            for j, piece in enumerate(pieces[: max(1, max_subtasks - len(out))]):
                out.append(
                    Subtask(
                        id=f"{st.id}.{j+1}",
                        goal=piece,
                        brief=st.brief,
                        relevant_tools=st.relevant_tools,
                        depth=st.depth + 1,
                        budget_tokens=_subtask_cap(hard_cap, kwargs, st.relevant_tools),
                    )
                )
        if len(out) >= max_subtasks:
            break
    return out[:max_subtasks]


def _build_clean_room(system_msgs: List[Dict], shared_brief: str, st: Subtask, cap: int, kwargs: Dict[str, Any]) -> List[Dict]:
    """Fresh minimal context: stable system + small shared brief + one goal. Fits under cap."""
    room = max(200, cap - _schema_overhead_tokens(st.relevant_tools, kwargs) - _reserve_tokens(kwargs.get("max_tokens")))
    msgs: List[Dict] = list(system_msgs)
    preamble = (
        "You are working on ONE subtask of a larger job. Do only this subtask. "
        "Reply with a COMPACT structured summary (key facts, links, short bullets; no long prose). "
        "Do not restate the full plan. Do not start unrelated work."
    )
    brief = (shared_brief or "").strip()[:1200]
    goal = st.goal.strip()
    if st.brief:
        brief = (brief + "\n" + st.brief.strip()).strip()[:1500]
    # Bound goal so preamble + brief + goal + system always fit under room.
    budget_left = room - estimate_tokens(msgs) - estimate_text_tokens(preamble) - estimate_text_tokens(brief)
    if estimate_text_tokens(goal) > max(100, budget_left):
        chars = max(400, max(100, budget_left) * 4)
        goal = goal[:chars]
    msgs.append({"role": "user", "content": preamble + (f"\n\nShared brief:\n{brief}" if brief else "") + f"\n\nSubtask {st.id}: {goal}"})
    return msgs


def _compact_summary(text: str, cap_tokens: int) -> str:
    """Trim a worker result to a small structured summary for the merge step."""
    text = (text or "").strip()
    if not text:
        return ""
    max_chars = max(800, cap_tokens * 4)
    if len(text) > max_chars:
        text = text[:max_chars].rsplit("\n", 1)[0] + "\n…[truncated summary]"
    return text


# ----------------------------------------------------------- sub runner

async def _run_subtask(
    stream_fn: Callable[..., AsyncGenerator[str, None]],
    st: Subtask,
    *,
    endpoint_url: str,
    model: str,
    headers: Optional[Dict],
    system_msgs: List[Dict],
    shared_brief: str,
    base_kwargs: Dict[str, Any],
    max_tokens: int,
    max_rounds: int,
    max_tool_calls: int,
) -> AsyncGenerator[str, None]:
    cap = st.budget_tokens or 600
    messages = _build_clean_room(system_msgs, shared_brief, st, cap, base_kwargs)
    if not _prove_under_cap(messages, cap, base_kwargs, st.relevant_tools):
        # Re-trim goal to guarantee the proof.
        room = max(100, cap - _schema_overhead_tokens(st.relevant_tools, base_kwargs) - _reserve_tokens(base_kwargs.get("max_tokens")) - estimate_tokens(system_msgs) - 50)
        if messages:
            messages[-1]["content"] = messages[-1]["content"][: max(400, room * 4)]

    kwargs = dict(base_kwargs)
    kwargs.pop("messages", None)
    kwargs.pop("headers", None)  # passed explicitly below; avoid duplicate kwarg
    kwargs.pop("history_session", None)  # subtasks must not pollute chat history
    kwargs.pop("_parent_run_id", None)
    kwargs.pop("approved_plan", None)
    kwargs["defer_context_shaping"] = True  # we proved size; skip trim
    kwargs["max_tokens"] = max_tokens
    kwargs["max_rounds"] = max_rounds
    kwargs["max_tool_calls"] = max_tool_calls
    kwargs["context_length"] = kwargs.get("context_length") or 0
    if st.relevant_tools is not None:
        kwargs["relevant_tools"] = set(st.relevant_tools)

    collected = _Collected()
    try:
        async for raw in stream_fn(endpoint_url, model, messages, headers=headers, **kwargs):
            if not raw or not raw.startswith("data: "):
                continue
            payload = raw[6:].strip()
            if payload == "[DONE]":
                continue
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                continue
            typ = data.get("type")
            if typ == "delta" and not data.get("thinking"):
                t = data.get("delta")
                if isinstance(t, str):
                    collected.text_parts.append(t)
            elif typ == "final_response":
                t = _extract_text_from_event(data)
                if t and not collected.text_parts:
                    collected.text_parts.append(t)
            if typ in _PASSTHROUGH_TYPES:
                collected.passthrough.append(raw)
    except Exception as exc:
        st.ok = False
        st.error = str(exc)[:500]
        logger.warning("orchestrator subtask %s failed: %s", st.id, exc)

    for ev in collected.passthrough:
        yield ev
    summary = _compact_summary(collected.text, int(get_setting("orchestrate_summary_token_cap", 800) or 800))
    if not summary and st.error:
        summary = f"(subtask failed: {st.error})"
        st.ok = False
    st.summary = summary


# --------------------------------------------------------------- main API

async def orchestrate_turn(
    stream_fn: Callable[..., AsyncGenerator[str, None]],
    endpoint_url: str,
    model: str,
    messages: List[Dict],
    **kwargs: Any,
) -> AsyncGenerator[str, None]:
    """Load-balancing wrapper around a streaming agent turn.

    If orchestration is disabled or the task is small, stream one normal turn.
    Otherwise size, split, cap, run bounded workers, merge, synthesize.
    """
    if not bool(get_setting("orchestrate_large_tasks", True)):
        async for ev in stream_fn(endpoint_url, model, messages, **kwargs):
            yield ev
        return

    try:
        headers = kwargs.get("headers")
        context_length = int(kwargs.get("context_length") or 0)
        if context_length <= 0:
            try:
                from src.model_context import get_context_length
                context_length = int(get_context_length(endpoint_url, model) or 0)
            except Exception:
                context_length = 0

        hard_cap = _hard_cap(context_length, kwargs)
        task_estimate = size_task(messages, kwargs, context_length)
        threshold = int(get_setting("orchestrate_threshold_tokens", 12000) or 12000)
        reserve = _reserve_tokens(kwargs.get("max_tokens"))

        # Small tasks: normal single turn. Nothing to balance. The task must
        # both be small AND provably fit (request + schemas + reserve) under
        # the hard cap; otherwise orchestrate.
        _overhead = _schema_overhead_tokens(kwargs.get("relevant_tools"), kwargs)
        _fits = (task_estimate + reserve + _overhead) <= hard_cap * 0.9
        if _fits and task_estimate < threshold:
            async for ev in stream_fn(endpoint_url, model, messages, **kwargs):
                yield ev
            return

        # ---- orchestration path ----
        request_text = _request_text(messages)
        system_msgs = _system_messages(messages)
        shared_brief = request_text.strip()[:1500]

        try:
            max_subtasks = int(get_setting("max_subtasks", 8) or 8)
        except (TypeError, ValueError):
            max_subtasks = 8
        try:
            split_depth = int(get_setting("orchestrate_max_split_depth", 2) or 2)
        except (TypeError, ValueError):
            split_depth = 2
        try:
            concurrency = int(get_setting("max_subtask_concurrency", 1) or 1)
        except (TypeError, ValueError):
            concurrency = 1
        concurrency = max(1, concurrency)
        try:
            retries = int(get_setting("subtask_max_retries", 1) or 1)
        except (TypeError, ValueError):
            retries = 1

        subtask_cap0 = _subtask_cap(hard_cap, kwargs, kwargs.get("relevant_tools"))

        yield _event(
            "agent_step",
            round=0,
            phase="orchestrate",
            message=f"Large task detected (~{task_estimate} tokens vs ~{hard_cap} cap). Splitting into bounded subtasks.",
            estimate_tokens=task_estimate,
            hard_cap_tokens=hard_cap,
            subtask_cap_tokens=subtask_cap0,
        )

        subtasks = await plan_subtasks(
            request_text,
            subtask_cap0,
            endpoint_url=endpoint_url,
            model=model,
            headers=headers,
            kwargs=kwargs,
            depth=0,
            max_subtasks=max_subtasks,
            split_depth=split_depth,
        )
        subtasks = _enforce_cap(subtasks, subtask_cap0, kwargs, hard_cap, split_depth, max_subtasks)

        yield _event(
            "agent_step",
            round=0,
            phase="orchestrate",
            message=f"Planned {len(subtasks)} subtask(s).",
            subtasks=[{"id": s.id, "goal": s.goal[:200]} for s in subtasks],
        )

        max_tokens = int(kwargs.get("max_tokens") or 4096)
        sub_max_rounds = int(get_setting("orchestrate_subtask_max_rounds", 8) or 8)
        sub_max_tool_calls = int(get_setting("orchestrate_subtask_max_tool_calls", 8) or 8)

        async def run_with_retries(st: Subtask) -> AsyncGenerator[str, None]:
            attempts = retries + 1
            while attempts > 0:
                st.ok = True
                st.error = ""
                async for ev in _run_subtask(
                    stream_fn,
                    st,
                    endpoint_url=endpoint_url,
                    model=model,
                    headers=headers,
                    system_msgs=system_msgs,
                    shared_brief=shared_brief,
                    base_kwargs=kwargs,
                    max_tokens=max_tokens,
                    max_rounds=sub_max_rounds,
                    max_tool_calls=sub_max_tool_calls,
                ):
                    yield ev
                if st.ok:
                    return
                attempts -= 1
                if attempts > 0:
                    yield _event("agent_step", round=0, phase="orchestrate", message=f"Retrying subtask {st.id}.")

        results: List[Subtask] = []
        # Load balancer: cap concurrency; sequential (1) by default. Sequential
        # keeps context isolation simple and output ordered.
        if concurrency == 1:
            for idx, st in enumerate(subtasks):
                yield _event("agent_step", round=0, phase="orchestrate", message=f"Subtask {idx+1}/{len(subtasks)}: {st.id}")
                async for ev in run_with_retries(st):
                    yield ev
                results.append(st)
        else:
            import asyncio

            async def _collect(st: Subtask, sink: List[str]) -> Subtask:
                async for ev in run_with_retries(st):
                    sink.append(ev)
                return st

            for batch_start in range(0, len(subtasks), concurrency):
                batch = subtasks[batch_start : batch_start + concurrency]
                sinks: List[List[str]] = [[] for _ in batch]
                got = await asyncio.gather(*(_collect(st, s) for st, s in zip(batch, sinks)))
                for sink in sinks:
                    for ev in sink:
                        yield ev
                results.extend(got)

        # ---- merge under cap ----
        summary_cap = int(get_setting("orchestrate_summary_token_cap", 800) or 800)
        merged_blocks = []
        for st in results:
            merged_blocks.append(f"### Subtask {st.id} ({'ok' if st.ok else 'failed'})\nGoal: {st.goal[:300]}\nResult:\n{st.summary}")
        merged_text = "\n\n".join(merged_blocks)

        merge_cap = _subtask_cap(hard_cap, kwargs, kwargs.get("relevant_tools"))
        # If merged summaries alone exceed the cap, compress progressively.
        merge_budget = max(400, merge_cap - estimate_tokens(system_msgs) - _schema_overhead_tokens(kwargs.get("relevant_tools"), kwargs) - _reserve_tokens(kwargs.get("max_tokens")) - estimate_text_tokens(request_text[:2000]) - 300)
        while estimate_text_tokens(merged_text) > merge_budget and summary_cap > 200:
            summary_cap = summary_cap // 2
            merged_blocks = [
                f"### Subtask {st.id} ({'ok' if st.ok else 'failed'})\n{_compact_summary(st.summary, summary_cap)}"
                for st in results
            ]
            merged_text = "\n\n".join(merged_blocks)
        # Hard fallback truncation so the merge can never trim.
        if estimate_text_tokens(merged_text) > merge_budget:
            merged_text = merged_text[: max(2000, merge_budget * 4)]

        ok_count = sum(1 for s in results if s.ok)
        yield _event("agent_step", round=0, phase="orchestrate", message=f"Merging {ok_count}/{len(results)} subtask result(s).")

        synth_user = (
            "You have the original request and compact results from bounded subtasks. "
            "Produce the FINAL answer. If the request needs a document/artifact, write it with the appropriate tool. "
            "Do not redo the subtasks. Be accurate; note any subtask that failed.\n\n"
            f"Original request:\n{request_text[:2000]}\n\nSubtask results:\n{merged_text}"
        )
        synth_messages = list(system_msgs) + [{"role": "user", "content": synth_user}]

        synth_kwargs = dict(kwargs)
        synth_kwargs.pop("messages", None)
        synth_kwargs.pop("headers", None)  # passed explicitly below; avoid duplicate kwarg
        synth_kwargs["defer_context_shaping"] = True
        synth_kwargs["max_tokens"] = max_tokens
        synth_kwargs["max_rounds"] = int(get_setting("orchestrate_merge_max_rounds", 6) or 6)
        synth_kwargs["max_tool_calls"] = int(get_setting("orchestrate_merge_max_tool_calls", 6) or 6)

        async for ev in stream_fn(endpoint_url, model, synth_messages, headers=headers, **synth_kwargs):
            yield ev

    except Exception as exc:
        # Never break the turn: fall back to a single normal stream.
        logger.warning("orchestrator failed, falling back to single turn: %s", exc)
        async for ev in stream_fn(endpoint_url, model, messages, **kwargs):
            yield ev
