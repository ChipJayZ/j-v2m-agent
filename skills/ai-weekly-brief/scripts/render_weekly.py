#!/usr/bin/env python3
"""Validate a content-vault weekly template/report and render a fixed HTML export.

Requires the weekly extra. No network, purchases or changes to report sources.
Structural checks do not establish whether an experiment or revenue claim is true.
"""

import argparse
import datetime as dt
from html import escape
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote, urlsplit

import markdown
import yaml

from check_brief_links import HTMLLinks, check, markdown_without_code


BASE_FIELDS = ("issue", "edition", "period_start", "period_end", "checked_on", "audience",
               "proof_status", "source_record", "internal_file")


def read_markdown(path):
    text = Path(path).read_text(encoding="utf-8")
    match = re.match(r"\A---\n(.*?)\n---(?:\n|$)", text, re.S)
    if not match:
        raise ValueError("Missing YAML frontmatter")
    meta = yaml.safe_load(match.group(1))
    if not isinstance(meta, dict):
        raise ValueError("Frontmatter must be a mapping")
    return meta, text[match.end():]


def vault_path(value, origin, root):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty relative local path")
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or parts.query or parts.fragment:
        raise ValueError("Expected a plain local path: " + value)
    relative = Path(unquote(parts.path))
    if relative.is_absolute():
        raise ValueError("Absolute local paths are not public report references")
    path = (origin.parent / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Local reference missing or outside vault: " + value)
    return path


def iso_date(value):
    return dt.date.fromisoformat(str(value))


def select_template(spec, meta):
    template_id, version = meta.get("template_id"), meta.get("template_version")
    if not isinstance(template_id, str) or not template_id.strip() or type(version) is not int or version < 1:
        raise ValueError("Expected a template_id and positive integer template_version")
    if template_id == spec.get("template_id") and version == spec.get("template_version"):
        return spec
    legacy = spec.get("legacy_templates", {})
    schema = legacy.get(f"{template_id}:{version}") if isinstance(legacy, dict) else None
    if not isinstance(schema, dict):
        raise ValueError(f"Unsupported report template: {template_id}:{version}")
    return {**schema, "template_id": template_id, "template_version": version,
            "product_label": spec.get("product_label", "AI 应用周报")}


def prepare(report, template, root):
    report, template, root = Path(report).resolve(), Path(template).resolve(), Path(root).resolve()
    if not root.is_dir() or not report.is_relative_to(root) or not template.is_relative_to(root):
        raise ValueError("Report and template must be in the selected content vault")
    template_spec, _ = read_markdown(template)
    meta, body = read_markdown(report)
    spec = select_template(template_spec, meta)
    extra = spec.get("required_metadata", [])
    if not isinstance(extra, list) or any(not isinstance(key, str) or not key.strip() for key in extra):
        raise ValueError("Template required_metadata must be a list of field names")
    for key in dict.fromkeys((*BASE_FIELDS, *extra)):
        value = meta.get(key)
        if value is None or value == [] or value == {} or not str(value).strip():
            raise ValueError("Required report field: " + key)
    if "coverage" in extra and not isinstance(meta["coverage"], str):
        raise ValueError("coverage must describe the actual source coverage")
    if "source_channels" in extra:
        channels = meta["source_channels"]
        if not isinstance(channels, list) or any(not isinstance(item, str) or not item.strip() for item in channels):
            raise ValueError("source_channels must list the channels that were actually checked")
    if not iso_date(meta["period_start"]) <= iso_date(meta["period_end"]) <= iso_date(meta["checked_on"]):
        raise ValueError("Date range must end by the actual check date")
    if meta["edition"] not in ("standard", "research"):
        raise ValueError("edition must be standard or research")
    if meta["proof_status"] not in ("tested", "not_tested", "failed"):
        raise ValueError("Unknown proof_status")
    clean = markdown_without_code(body)
    if len(re.findall(r"^# \S", clean, re.M)) != 1:
        raise ValueError("Expected one report title")
    headings = re.findall(r"^## (.+?)\s*$", clean, re.M)
    expected = spec.get("required_sections")
    if not isinstance(expected, list) or not expected or headings != expected:
        raise ValueError("Report must preserve the template section order")
    if re.search(r"!?\[\[", clean):
        raise ValueError("Use public relative links rather than vault wiki links in user reports")
    # Raw HTML is not a report input: public media is emitted only from declared assets.
    if re.search(r"<\s*/?\s*[A-Za-z][A-Za-z0-9-]*(?:\s|/?>)", clean):
        raise ValueError("Raw HTML is not supported in user report Markdown")
    internal = vault_path(meta["internal_file"], report, root)
    source = vault_path(meta["source_record"], report, root)
    hidden = {internal, source}
    proof = None
    proof_record = meta.get("proof_record")
    if proof_record or meta["proof_status"] == "tested":
        hidden.add(vault_path(proof_record, report, root))
    if meta["proof_status"] == "tested":
        proof = vault_path(meta.get("proof_asset"), report, root)
    if meta["edition"] == "standard" and meta["proof_status"] != "tested":
        raise ValueError("A standard edition requires a tested deliverable and record")
    declared = meta.get("public_assets", [])
    if not isinstance(declared, list):
        raise ValueError("public_assets must be a list of explicitly selected local files")
    allowed = {vault_path(item, report, root) for item in declared}
    if allowed & hidden:
        raise ValueError("Internal/source/verification records cannot be public assets")
    if proof and proof not in allowed:
        raise ValueError("The tested deliverable must be explicitly listed in public_assets")
    previous = None
    if meta.get("previous_issue"):
        previous = vault_path(meta["previous_issue"], report, root)
        if previous.suffix.lower() not in (".html", ".htm") or previous in hidden:
            raise ValueError("previous_issue must point to a public HTML reading export")
        allowed.add(previous)
    linked = check(report, root)
    if linked["issues"] or linked["warnings"]:
        raise ValueError("Local report references failed validation: " + json.dumps(linked, ensure_ascii=False))
    content = markdown.markdown(body, extensions=["tables", "fenced_code"])
    parser = HTMLLinks()
    parser.feed(content)
    for link in parser.links:
        parts = urlsplit(link)
        if parts.scheme or parts.netloc:
            if parts.scheme not in ("https", "http") or not parts.netloc:
                raise ValueError("Unsupported public link scheme")
        elif parts.path:
            target = vault_path(unquote(parts.path), report, root)
            if target in hidden or target not in allowed:
                raise ValueError("Local public link is not an allowed asset: " + link)
    return meta, spec, content, proof, previous


def verify_case(case_id, state_dir, original, meta):
    if not case_id:
        raise ValueError("v3 正式导出需要 J V2M --case-id")
    project = Path(__file__).resolve().parents[3]
    if str(project) not in sys.path:
        sys.path.insert(0, str(project))
    from jv2m_agent import Jv2mAgent
    state = Jv2mAgent(state_dir).get(case_id)
    from jv2m_agent.contracts import check_brief, review_issues
    artifact = next((a for a in reversed(state['artifacts']) if a['mode'] == 'weekly_brief'), None)
    if not artifact or artifact['content'].get('report_markdown') != original:
        raise ValueError('正文与案例最近一次 weekly-brief 产物不一致，请重新审查')
    research = None
    if artifact.get('trace_id'):
        related = {a['mode']: a['content'] for a in state['artifacts']
                   if a.get('trace_id') == artifact['trace_id']}
        research = related.get('commercial_research')
        review = related.get('weekly_review')
        if not research or not review or review_issues(review):
            raise ValueError('本次周报缺少通过的商业调查或独立审查')
    check_brief(artifact['content'], research, meta)


def render(report, template, root, output, replace=False, *, case_id=None, state_dir=None):
    report, output, root = Path(report).resolve(), Path(output).resolve(), Path(root).resolve()
    if output.suffix.lower() != ".html" or output.parent != report.parent:
        raise ValueError("Write the HTML beside the source Markdown to preserve relative references")
    if output.exists() and not replace:
        raise ValueError("Output exists; use --replace only for an intended reading export")
    original = report.read_text(encoding="utf-8")
    meta, spec, content, proof, previous = prepare(report, template, root)
    if meta["template_id"] == "ai-weekly-v3":
        verify_case(case_id, state_dir, original, meta)
        if report.read_text(encoding="utf-8") != original:
            raise ValueError("周报在导出期间发生变化，请重新核对")
    css = (Path(__file__).resolve().parents[1] / "assets/weekly.css").read_text(encoding="utf-8")
    title = re.search(r"<h1>(.*?)</h1>", content, re.S).group(1)
    label = escape(str(spec.get("product_label", "AI 应用周报")))
    issue = escape(str(meta["issue"]))
    period = escape(str(meta["period_start"]) + "—" + str(meta["period_end"]))
    edition = "标准版" if meta["edition"] == "standard" else "研究版"
    status = {"tested": "已有实际成果，验证范围见正文", "not_tested": "本期尚未完成应用实测", "failed": "本期实测未通过，结果与原因见正文"}[meta["proof_status"]]
    nav = ""
    if previous:
        nav = '<nav class="issue-nav"><a href="' + escape(quote(str(meta["previous_issue"])), quote=True) + '">← 查看上一期</a></nav>'
    if proof:
        url = escape(quote(str(meta["proof_asset"])), quote=True)
        if proof.suffix.lower() == ".mp4":
            media = '<video controls playsinline preload="metadata" src="' + url + '"></video>'
        elif proof.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            media = '<img src="' + url + '" alt="本期实际成果">'
        else:
            media = '<a href="' + url + '">打开本期实际成果</a>'
        content = content.replace('<h2>本期实物与验证</h2>', '<h2>本期实物与验证</h2><figure>' + media + '<figcaption>实际输入、检查结果及未测项见本栏。</figcaption></figure>', 1)
    page = ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>' +
            re.sub('<[^>]*>', '', title) + '</title><style>' + css + '</style></head><body><main>' +
            '<div class="masthead"><span>' + label + ' / ' + issue + '</span><span>' + period + ' · ' + edition +
            '</span></div>' + nav + '<p class="edition">' + edition + ' · ' + status + '</p>' + content +
            '<footer>来源与验证范围随条目标注。本文为同名 Markdown 的阅读导出。</footer></main></body></html>')
    output.write_text(page, encoding="utf-8")
    return {"output": str(output), "template": spec["template_id"], "edition": meta["edition"],
            "proof_status": meta["proof_status"], "external_facts_verified_by_script": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report")
    parser.add_argument("--template", required=True)
    parser.add_argument("--vault-root", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--replace", action="store_true")
    parser.add_argument("--case-id", help="Reviewed J V2M case for a v3 export")
    parser.add_argument("--state-dir", help="J V2M case directory")
    args = parser.parse_args()
    try:
        result = render(args.report, args.template, args.vault_root, args.output, args.replace,
                        case_id=args.case_id, state_dir=args.state_dir)
    except (ValueError, OSError, yaml.YAMLError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
