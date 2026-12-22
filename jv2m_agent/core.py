"""The deterministic J V2M case agent.

The runtime records decisions and evidence; a host model can add richer prose
around these records without changing the state or upgrading evidence levels.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
import uuid
import warnings


EVIDENCE_RANK = {"C0": 0, "C1": 1, "C2": 2, "C3": 3}
VALID_SIGNALS = {
    "task_confirmed",
    "sample_received",
    "trial_used",
    "continued_use",
    "quote_requested",
    "payment",
    "no_need",
    "existing_solution",
    "praise",
    "download",
    "rejected",
}
APPROVALS = {"external_contact", "publish", "spend_money", "persistent_data_write"}


class Jv2mError(ValueError):
    """Raised for invalid case input or an invalid state transition."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _slug(value: str) -> str:
    words = re.findall(r"[a-z0-9]+", value.lower())
    return "-".join(words)[:36] or "case"


def _atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".jv2m-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _clean_text(value: object, field: str, *, required: bool = False) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise Jv2mError(f"{field} must be a string")
    value = value.strip()
    if required and not value:
        raise Jv2mError(f"{field} is required")
    if len(value) > 4000:
        raise Jv2mError(f"{field} is too long")
    return value


def _clean_list(value: object, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise Jv2mError(f"{field} must be an array of strings")
    if len(value) > 30:
        raise Jv2mError(f"{field} has too many items")
    return [item.strip() for item in value if item.strip()]


def _case_input(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise Jv2mError("case input must be a JSON object")
    result = {
        "idea": _clean_text(raw.get("idea"), "idea", required=True),
        "actor": _clean_text(raw.get("actor"), "actor"),
        "situation": _clean_text(raw.get("situation"), "situation"),
        "task": _clean_text(raw.get("task"), "task", required=True),
        "current_solution": _clean_text(raw.get("current_solution"), "current_solution"),
        "cost": _clean_text(raw.get("cost"), "cost"),
        "desired_result": _clean_text(raw.get("desired_result"), "desired_result"),
        "payer": _clean_text(raw.get("payer"), "payer"),
        "participant_route": _clean_text(raw.get("participant_route"), "participant_route"),
        "participant_source": _clean_text(raw.get("participant_source"), "participant_source"),
        "sample_description": _clean_text(raw.get("sample_description"), "sample_description"),
        "constraints": _clean_list(raw.get("constraints"), "constraints"),
    }
    sample_available = raw.get("sample_available", False)
    if not isinstance(sample_available, bool):
        raise Jv2mError("sample_available must be boolean")
    result["sample_available"] = sample_available
    result["source"] = _clean_text(raw.get("source"), "source")
    return result


def _signal_level(signal: str, *, verified: bool = False, evidence_ref: str = "") -> str:
    if signal == "payment" and verified and evidence_ref:
        return "C3"
    if signal == "payment":
        return "C1"
    if signal in {"trial_used", "continued_use", "quote_requested"}:
        return "C2"
    if signal in {"task_confirmed", "sample_received", "no_need", "existing_solution", "rejected"}:
        return "C1"
    return "C0"


class Jv2mAgent:
    """Run J V2M cases without a model provider or network side effects."""

    def __init__(self, state_dir: str | Path | None = None):
        configured = state_dir or os.environ.get("JV2M_STATE_DIR")
        self.state_dir = Path(configured or Path.home() / ".j-v2m" / "cases").expanduser().resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def _path(self, case_id: str) -> Path:
        if not isinstance(case_id, str) or not re.fullmatch(r"jv2m-[a-z0-9-]{3,80}", case_id):
            raise Jv2mError("invalid case_id")
        return self.state_dir / f"{case_id}.json"

    def get(self, case_id: str) -> dict:
        path = self._path(case_id)
        if not path.exists():
            raise Jv2mError(f"case not found: {case_id}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _save(self, state: dict) -> dict:
        path = self._path(state['case_id'])
        lock = path.with_suffix('.lock')
        try:
            lock.touch(exist_ok=False)
        except FileExistsError as error:
            raise Jv2mError('case is being saved, reload before retrying') from error
        try:
            if path.exists() and self.get(state['case_id'])['revision'] != state['revision']:
                raise Jv2mError('case changed during execution, reload before retrying')
            state['updated_at'] = _now()
            state['revision'] += 1
            _atomic_write(path, state)
        finally:
            lock.unlink()
        if state.get('traces') and (self.state_dir / 'traces.html').exists():
            from .dashboard import dashboard
            try:
                dashboard(self)
            except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
                warnings.warn(f'Case saved, trace dashboard refresh failed: {error}', RuntimeWarning)
        return deepcopy(state)

    def init(self, raw: dict) -> dict:
        case = _case_input(raw)
        case_id = f"jv2m-{_slug(case['idea'])}-{uuid.uuid4().hex[:8]}"
        state = {
            "schema_version": 1,
            "agent": "j-v2m",
            "case_id": case_id,
            "status": "diagnose_ready",
            "created_at": _now(),
            "updated_at": _now(),
            "revision": 0,
            "case": case,
            "artifacts": [],
            "signals": [],
            "events": [{"at": _now(), "type": "case_created"}],
            "approvals": [],
        }
        return self._save(state)

    def _artifact(self, state: dict, mode: str, content: dict) -> None:
        state["artifacts"].append({"mode": mode, "created_at": _now(), "content": content})

    def _latest(self, state: dict, mode: str) -> dict | None:
        for artifact in reversed(state["artifacts"]):
            if artifact["mode"] == mode:
                return artifact["content"]
        return None

    def run(self, case_id: str) -> dict:
        state = self.get(case_id)
        if state["status"] in {"awaiting_feedback", "feedback_recorded", "feedback_reviewed", "decided"}:
            return state
        diagnosis = self._diagnose(state["case"])
        self._artifact(state, "diagnose", diagnosis)
        self._artifact(state, "discover", diagnosis["discovery"])
        if diagnosis["blockers"]:
            state["status"] = "needs_input"
            state["events"].append({"at": _now(), "type": "diagnosis_blocked", "fields": diagnosis["blockers"]})
            return self._save(state)

        landing = self._land(state["case"], diagnosis)
        self._artifact(state, "land", landing)
        pilot = self._pilot(state["case"], diagnosis, landing)
        self._artifact(state, "pilot", pilot)
        state["status"] = "awaiting_feedback"
        state["events"].append({"at": _now(), "type": "pilot_ready"})
        return self._save(state)

    def execute_skill(self, case_id: str, step_id: str, adapter, *, sources=None, max_repairs=2) -> dict:
        """Validate and atomically commit one invocation, retaining rejected attempts in its trace."""
        from .execution import Execution
        from .contracts import InvalidOutput

        state = self.get(case_id)
        if type(max_repairs) is not int or not 0 <= max_repairs <= 2:
            raise Jv2mError('max_repairs must be 0, 1 or 2')
        if sources is not None and (not isinstance(sources, list) or
                                    not all(isinstance(item, dict) for item in sources)):
            raise Jv2mError('sources must be a list of snapshots')
        execution = Execution(state, adapter, max_repairs, sources)
        step = execution.coordinator.skills.registry.step(step_id)
        if state['status'] != step.from_status:
            raise Jv2mError(f"workflow step {step_id} requires {step.from_status}, got {state['status']}")
        trace = execution.trace
        state.setdefault('traces', []).append(trace)
        try:
            execution.run(step_id)
        except Exception as error:
            state['events'].append(dict(at=_now(), type='skill_failed', step=step_id,
                                        trace_id=trace['trace_id'], error=str(error)))
            self._save(state)
            if isinstance(error, InvalidOutput):
                raise Jv2mError(f"{step_id} validation failed: {error}") from error
            raise
        for completed, node, output in execution.pending:
            node.pop('output')
            node['artifact_index'] = len(state['artifacts'])
            state['artifacts'].append(dict(mode=completed.artifact, created_at=node['ended_at'],
                                           content=output, trace_id=trace['trace_id'], span_id=node['span_id']))
            state['events'].append(dict(at=node['ended_at'], type='skill_executed', step=completed.step_id,
                                        agent=node['agent'], skill=node['skill'], trace_id=trace['trace_id'],
                                        span_id=node['span_id'], duration_ms=node['duration_ms']))
        state['status'] = step.next_status
        return self._save(state)

    def update_case(self, case_id: str, raw: dict) -> dict:
        """Merge additional case facts and reopen a blocked diagnosis."""
        if not isinstance(raw, dict):
            raise Jv2mError("case update must be a JSON object")
        state = self.get(case_id)
        if state["status"] not in {"needs_input", "diagnose_ready"}:
            raise Jv2mError("case can only be updated before the pilot starts")
        merged = {**state["case"], **raw}
        state["case"] = _case_input(merged)
        state["status"] = "diagnose_ready"
        state["events"].append({"at": _now(), "type": "case_updated"})
        return self._save(state)

    def approve(self, case_id: str, kind: str) -> dict:
        if kind not in APPROVALS:
            raise Jv2mError(f"unknown approval: {kind}")
        state = self.get(case_id)
        if kind not in state["approvals"]:
            state["approvals"].append(kind)
        state["events"].append({"at": _now(), "type": "approval_recorded", "approval": kind})
        return self._save(state)

    def _diagnose(self, case: dict) -> dict:
        missing = []
        for field in ("actor", "situation", "current_solution", "desired_result"):
            if not case[field]:
                missing.append(field)
        task_statement = (
            f"当我处于「{case['situation'] or '一个需要完成任务的情境'}」，"
            f"我想让「{case['actor'] or '使用者'}」推进「{case['task']}」，"
            f"以便得到「{case['desired_result'] or '一个可检查的结果'}」。"
        )
        unknowns = ["真实发生频率", "替代方案是否已足够好", "是否愿意试用或报价"]
        if not case["payer"]:
            unknowns.append("付款人是否与使用者、受益者相同")
        if not case["participant_route"]:
            unknowns.append("如何找到首位真实参与者")
        if not case["sample_available"]:
            unknowns.append("是否能取得一份获授权的真实或脱敏样例")
        discovery = self._discover(case)
        return {
            "task_statement": task_statement,
            "actor": case["actor"] or "待确认的使用者",
            "situation": case["situation"] or "待确认的发生情境",
            "task": case["task"],
            "current_solution": case["current_solution"] or "待确认的现有替代",
            "cost": case["cost"] or "待确认的时间、返工或机会成本",
            "desired_result": case["desired_result"] or "待确认的结果",
            "payer": case["payer"] or "使用者、受益者与付款人尚未分开确认",
            "hypothesis": f"如果「{case['actor'] or '目标使用者'}」反复遇到「{case['task']}」，他们可能愿意先试一个更小的交付。",
            "blockers": missing,
            "evidence_level": "C1" if not missing else "C0",
            "unknowns": unknowns,
            "discovery": discovery,
        }

    def _discover(self, case: dict) -> dict:
        actor = case["actor"] or "最近做过这项工作的人"
        situation = case["situation"] or "最近一次实际发生这项任务的情境"
        task = case["task"]
        route = case["participant_route"] or "尚未指定；优先从已有关系或可公开观察到该任务的专业社区开始"
        return {
            "target_profile": f"{actor}，并且最近在「{situation}」中实际做过「{task}」",
            "why_this_person": "先找刚做过这项任务的人，而不是泛泛寻找对 AI 感兴趣的人；这样才能问到真实做法、替代方案和验收标准。",
            "participant_route": route,
            "reach_paths": [
                {
                    "route": "已有关系或转介绍",
                    "action": "列出认识的目标角色，请对方只介绍一位最近做过该任务的人。",
                    "priority": "优先",
                },
                {
                    "route": "公开讨论中的任务线索",
                    "action": "用任务词搜索专业社区、公开问答或行业群的公开内容，只邀请愿意分享该任务的人交流。",
                    "priority": "其次",
                },
                {
                    "route": "合作方或服务提供者",
                    "action": "找已经接触这类任务的顾问、代理或工具服务者，请其转介一个经授权的访谈对象。",
                    "priority": "备选",
                },
            ],
            "interview_questions": [
                f"请你回忆最近一次做「{task}」：当时发生了什么？",
                "你现在具体怎么完成它？中间要交接或返工几次？",
                "哪一步最容易出错、拖延，或者需要重复解释？",
                "如果这一步没有完成，谁会承担时间、风险或机会成本？",
                "什么结果才算真正能用？你会怎样检查？",
                "如果先试一个小版本，你愿意提供哪份脱敏样例？",
            ],
            "first_invitation": (
                f"你好，我正在验证一个很小的工作流：帮助「{actor}」在「{situation}」里更快完成「{task}」。"
                "我不推销工具，想先了解你最近一次的真实做法和验收标准。"
                "如果你愿意，聊 15 分钟即可；不需要提供敏感资料，也不会未经同意发布或联系别人。"
            ),
            "contact_log": ["来源路径", "是否同意交流", "最近一次任务摘要", "是否愿意提供脱敏样例", "下一步"],
            "approval_boundary": "这里只生成寻找路径和邀请草稿；联系、收集材料、发布内容都需要当事人明确同意。",
        }

    def _land(self, case: dict, diagnosis: dict) -> dict:
        return {
            "job_to_change": diagnosis["task"],
            "input": case["sample_description"] or "由使用者提供一份脱敏的真实任务样例",
            "ai_action": "整理任务目标，生成一版针对单一用途的处理草稿或工作流",
            "deliverable": case["desired_result"] or "一份可检查的单任务结果",
            "human_checks": [
                "事实和关键字段是否来自输入材料",
                "结果是否满足使用场景和规格",
                "是否仍需人工补材料、修正或确认",
            ],
            "failure_handling": "缺少关键资料时停在待补输入；事实不确定时标记待核对，不让模型补写。",
            "limits": [
                "一次样品只证明这次输入能走通，不证明通用适配",
                "节省时间不自动等于增加收入",
                "生成结果不能替代人工验收",
            ],
            "technical_status": "T1: 工作流设计；本轮尚未替真实用户执行",
        }

    def _pilot(self, case: dict, diagnosis: dict, landing: dict) -> dict:
        participant_route = case["participant_route"] or "按 discovery 中的优先路径找到一位愿意交流的真实参与者"
        return {
            "scope": "只完成一个人、一个情境、一个任务、一个结果",
            "participant": diagnosis["actor"],
            "participant_route": participant_route,
            "participant_source": case["participant_source"] or "尚未记录；不要在此处填写个人联系方式",
            "sample": landing["input"],
            "sample_ready": case["sample_available"],
            "action": "拿一份有授权的真实或脱敏样例跑一次，交付一版结果，再请使用者指出哪里可用、哪里不合格。",
            "acceptance": [
                f"使用者能指出结果是否完成「{landing['deliverable']}」",
                "关键事实与输入材料一致",
                "已记录人工修改、失败点和下一步问题",
            ],
            "feedback_to_collect": ["是否实际使用", "是否继续求助", "是否请求报价", "是否付款"],
            "stop_rules": [
                "没有真实任务或样例，不扩大开发",
                "试用后不使用，先检查任务紧迫性和结果价值",
                "连续反馈指向已有更好替代，记录并缩小或停止",
            ],
            "evidence_level": "C1",
            "approval_required": ["使用第三方材料前取得授权", "联系或试用前取得当事人同意"],
            "outreach_draft": diagnosis["discovery"]["first_invitation"],
        }

    def add_feedback(self, case_id: str, raw: dict) -> dict:
        if not isinstance(raw, dict):
            raise Jv2mError("feedback must be a JSON object")
        state = self.get(case_id)
        if state["status"] not in {"awaiting_feedback", "feedback_recorded", "feedback_reviewed", "decided"}:
            raise Jv2mError("feedback can only be recorded after the pilot starts")
        signal = _clean_text(raw.get("signal"), "signal", required=True)
        if signal not in VALID_SIGNALS:
            raise Jv2mError(f"unknown signal: {signal}")
        observed = _clean_text(raw.get("observed"), "observed", required=True)
        source = _clean_text(raw.get("source"), "source") or "user_report"
        verified = raw.get("verified", False)
        if not isinstance(verified, bool):
            raise Jv2mError("verified must be boolean")
        evidence_ref = _clean_text(raw.get("evidence_ref"), "evidence_ref")
        if signal == "payment" and verified and not evidence_ref:
            raise Jv2mError("verified payment requires evidence_ref")
        if len(observed) > 2000:
            raise Jv2mError("observed is too long")
        if "decision" in state:
            state.pop("decision", None)
            state["events"].append({"at": _now(), "type": "decision_reopened"})
        event = {
            "at": _clean_text(raw.get("at"), "at") or _now(),
            "signal": signal,
            "observed": observed,
            "source": source,
            "verified": verified,
            "evidence_ref": evidence_ref,
            "level": _signal_level(signal, verified=verified, evidence_ref=evidence_ref),
        }
        state["signals"].append(event)
        state["events"].append({"at": _now(), "type": "feedback_recorded", "signal": signal})
        state["status"] = "feedback_recorded"
        return self._save(state)

    def decide(self, case_id: str) -> dict:
        state = self.get(case_id)
        if state["status"] == "decided":
            return state
        if state["status"] not in {"awaiting_feedback", "feedback_recorded", "feedback_reviewed"}:
            raise Jv2mError("decision requires a completed diagnosis and pilot")
        if not state["signals"]:
            diagnosis = self._latest(state, "diagnose") or {}
            state["status"] = "awaiting_feedback"
            state["decision"] = {
                "recommendation": "collect_feedback",
                "reason": "还没有真实试用或交易信号；先按试点计划收集一条可核对反馈。",
                "evidence_level": diagnosis.get("evidence_level", "C0"),
            }
            return self._save(state)
        highest = max(state["signals"], key=lambda item: EVIDENCE_RANK[item["level"]])
        signals = {item["signal"] for item in state["signals"]}
        verified_payment = any(item["signal"] == "payment" and item["level"] == "C3" for item in state["signals"])
        reported_payment = "payment" in signals
        if verified_payment:
            recommendation = "continue_and_define_scope"
            reason = "已有付款信号；下一步是核对交付范围、成本、验收和是否可复用，不把一次交易扩成普遍需求。"
        elif reported_payment:
            recommendation = "verify_payment_or_collect_stronger_evidence"
            reason = "记录了付款说法，但没有经过输入者核验的凭证引用；先核验，再把它当作 C3 交易证据。"
        elif {"no_need", "rejected"} & signals and not ({"trial_used", "continued_use", "quote_requested"} & signals):
            recommendation = "narrow_or_stop"
            reason = "当前反馈没有显示试用或商业推进，先记录不适配条件，缩小对象或停止。"
        elif {"trial_used", "continued_use", "quote_requested"} & signals:
            recommendation = "continue_with_next_pilot"
            reason = "已有试用或报价信号；继续做同类任务的第二次验证，补齐质量、成本和复用边界。"
        else:
            recommendation = "collect_stronger_evidence"
            reason = "已有任务或样例信号，但还不足以判断持续使用或付费；继续收集行为证据。"
        state["decision"] = {
            "recommendation": recommendation,
            "reason": reason,
            "highest_signal": highest,
            "evidence_level": highest["level"],
            "not_proven": ["市场规模", "持续付费", "通用交付能力"],
        }
        state["status"] = "decided"
        state["events"].append({"at": _now(), "type": "decision_recorded", "recommendation": recommendation})
        return self._save(state)

    def report(self, case_id: str) -> dict:
        state = self.get(case_id)
        diagnosis = self._latest(state, "diagnose")
        discovery = self._latest(state, "discover")
        landing = self._latest(state, "land")
        pilot = self._latest(state, "pilot")
        weekly_brief = self._latest(state, "weekly_brief")
        feedback_review = self._latest(state, "feedback_review")
        signal_level = max((item["level"] for item in state["signals"]), key=EVIDENCE_RANK.get, default="C0")
        diagnosis_level = str((diagnosis or {}).get('evidence_level', 'C0')).split(' ', 1)[0]
        if diagnosis_level not in EVIDENCE_RANK:
            diagnosis_level = 'C0'
        highest = max((signal_level, diagnosis_level), key=EVIDENCE_RANK.get)
        return {
            "agent": "J V2M",
            "case_id": state["case_id"],
            "status": state["status"],
            "evidence_level": state.get("decision", {}).get("evidence_level", highest),
            "case": state["case"],
            "diagnosis": diagnosis,
            "discovery": discovery,
            "landing": landing,
            "pilot": pilot,
            "weekly_brief": weekly_brief,
            "feedback_review": feedback_review,
            "signals": state["signals"],
            "decision": state.get("decision"),
            "disclaimer": "本报告记录验证状态，不承诺收入、成交或市场需求。",
        }

    def export_markdown(self, case_id: str) -> str:
        report = self.report(case_id)
        case = report["case"]
        lines = [
            f"# J V2M｜{report['case_id']}",
            "",
            f"状态：`{report['status']}`　证据等级：`{report['evidence_level']}`",
            "",
            "> 本报告记录验证状态，不承诺收入、成交或市场需求。",
            "",
            "## 任务",
            f"- 想法：{case['idea']}",
            f"- 使用者：{case['actor'] or '待确认'}",
            f"- 情境：{case['situation'] or '待确认'}",
            f"- 任务：{case['task']}",
            f"- 当前做法：{case['current_solution'] or '待确认'}",
            f"- 期望结果：{case['desired_result'] or '待确认'}",
            "",
            "## 商业诊断",
        ]
        diagnosis = report["diagnosis"]
        if diagnosis:
            lines.extend([
                f"- 任务陈述：{diagnosis.get('task_statement', '待补充')}",
                f"- 需求假设：{diagnosis.get('hypothesis', '待补充')}",
                f"- 付款人：{diagnosis.get('payer', '待确认')}",
                f"- 未知项：{'；'.join(diagnosis.get('unknowns', [])) or '待补充'}",
            ])
        if report["discovery"]:
            discovery = report["discovery"]
            lines.extend([
                "",
                "## 找需求与建联",
                f"- 目标参与者：{discovery.get('target_profile', '待补充')}",
                f"- 选择理由：{discovery.get('why_this_person', '待补充')}",
                f"- 参与者路径：{discovery.get('participant_route', '待补充')}",
                "- 可进入路径：" + "；".join(
                    f"{item['priority']}：{item['route']}（{item['action']}）"
                    for item in discovery.get("reach_paths", [])
                ),
                "- 访谈问题：" + "；".join(discovery.get("interview_questions", [])),
                f"- 首条邀请草稿：{discovery.get('first_invitation', '待补充')}",
                f"- 边界：{discovery.get('approval_boundary', '待补充')}",
            ])
        if report["landing"]:
            landing = report["landing"]
            lines.extend(["", "## AI 落地", f"- 输入：{landing.get('input', '待补充')}",
                          f"- AI 动作：{landing.get('ai_action', '待补充')}",
                          f"- 交付物：{landing.get('deliverable', '待补充')}",
                          "- 人工检查：" + "；".join(landing.get("human_checks", []))])
        if report["pilot"]:
            pilot = report["pilot"]
            lines.extend(["", "## 试点", f"- 范围：{pilot.get('scope', '待补充')}",
                          f"- 动作：{pilot.get('action', '待补充')}",
                          "- 验收：" + "；".join(pilot.get("acceptance", [])),
                          "- 停止：" + "；".join(pilot.get("stop_rules", []))])
        if report["weekly_brief"]:
            weekly_brief = report["weekly_brief"]
            lines.extend(["", "## AI 应用周报",
                          f"- 模板：{weekly_brief.get('template_id', 'ai-weekly-v3')}",
                          f"- 版本：{weekly_brief.get('edition', 'research')}",
                          f"- 判断：{weekly_brief.get('judgment', '待补充')}",
                          f"- 来源缺口：{';'.join(weekly_brief.get('source_gaps', [])) or '无'}"])
        lines.extend(["", "## 反馈"])
        if report["signals"]:
            for signal in report["signals"]:
                verification = ""
                if signal["signal"] == "payment":
                    verification = "；已核验" if signal["level"] == "C3" else "；未核验"
                lines.append(f"- `{signal['level']}` `{signal['signal']}`：{signal['observed']}（来源：{signal['source']}{verification}）")
        else:
            lines.append("- 尚无真实反馈。")
        if report["decision"]:
            lines.extend(["", "## 下一步", f"- 建议：`{report['decision']['recommendation']}`",
                          f"- 原因：{report['decision']['reason']}"])
        return "\n".join(lines) + "\n"
