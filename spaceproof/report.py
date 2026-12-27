"""Local explanations, shared between the terminal and the standalone report."""

from html import escape

LABELS = {
    "en": {
        "verified": "All regular file contents matched on a fresh read",
        "different": "Differences found • keep the originals",
        "review": "Review needed • no full-match verdict",
        "incomplete": "Verification incomplete • keep the originals",
        "matched": "Read and matched",
        "resumed": "Reused from checkpoint",
        "missing": "Missing on destination",
        "extra": "Only on destination",
        "truncated": "Shorter copy",
        "larger": "Longer copy",
        "changed": "Content differs",
        "conflict": "Path or identity conflict",
        "unreadable": "Cannot read",
        "unstable": "Changed during check",
        "skipped": "Not checked",
        "source": "Source",
        "destination": "Destination",
        "same": "Both paths report the same device. They may share a failure point.",
        "cancel": "Stopped early. Counts cover only what was seen before stopping.",
        "empty": "No regular source files were found. Check the selected folders.",
        "reuse": "Reused matches rely on file metadata. Run without resume for a fresh comparison.",
        "safety": "This checks visible file data, not a complete backup. Keep another independent copy.",
        "scope": "Permissions, timestamps, extended attributes and alternate data streams are not compared.",
        "table": "Items to investigate",
        "files": "Regular source files",
        "path": "Relative path",
        "why": "What to check",
        "clean": "No path differences recorded.",
        "guidance": "Check the paths and copy missing or damaged items separately. Then run a fresh comparison.",
        "issue": "Finding",
    },
    "zh": {
        "verified": "本次已重新读取全部常规文件，内容一致",
        "different": "发现差异，请保留原件",
        "review": "需要复核，暂不能确认全部一致",
        "incomplete": "核验未完成，请保留原件",
        "matched": "本次读取一致",
        "resumed": "沿用上次记录",
        "missing": "目标缺失",
        "extra": "仅目标存在",
        "truncated": "副本较短",
        "larger": "副本较长",
        "changed": "内容不一致",
        "conflict": "路径或文件冲突",
        "unreadable": "读取失败",
        "unstable": "核验中发生变化",
        "skipped": "未核验",
        "source": "原文件夹",
        "destination": "目标文件夹",
        "same": "系统显示两个路径位于同一设备，设备故障可能影响两份数据。",
        "cancel": "核验已中断，统计仅涵盖中断前已查看的项目。",
        "empty": "未发现常规源文件，请确认是否选对了文件夹。",
        "reuse": "沿用的记录依赖文件属性。要完整复核，请关闭续验后重新运行。",
        "safety": "只核对可见文件的数据内容。完整备份还需要另一份独立副本，请妥善保留原件。",
        "scope": "不比对权限、时间戳、扩展属性或备用数据流。",
        "table": "待核查项目",
        "files": "常规源文件",
        "path": "相对路径",
        "why": "核查说明",
        "clean": "没有记录到路径差异。",
        "guidance": "先核对路径，单独补拷缺失或损坏的文件，再关闭续验并完整核对。",
        "issue": "结果",
    },
}


def explain(
    lang,
    kind,
    *,
    source_bytes=0,
    destination_bytes=0,
    offset=None,
    shared=False,
    side=None,
    candidate="",
):
    zh = lang == "zh"
    if kind == "missing" and candidate:
        return (
            f"可能仅大小写或字符编码形式不同。请核对 {candidate}，尚未验证内容。"
            if zh
            else f"Possible case or Unicode spelling difference. Inspect {candidate}. Contents unverified."
        )
    if kind == "conflict" and shared:
        return (
            "副本指向原文件夹里的某个文件，无法算作独立副本。"
            if zh
            else "This destination shares a file identity with an original. It is not an independent copy."
        )
    text = {
        "missing": (
            "No item at this exact path. Check the destination folder and spelling.",
            "目标中未找到完全一致的路径。请检查目录和文件名。",
        ),
        "extra": (
            "No corresponding source path. May be intentional.",
            "原文件夹中没有此路径。请确认是否为另存的项目。",
        ),
        "conflict": (
            "A folder and a file occupy the same relative path.",
            "同一路径一边是文件，另一边是目录。",
        ),
        "truncated": (
            "The destination matches only a prefix. Check for an interrupted copy.",
            "副本与原件开头一致，但缺少尾部。可能是复制中断。",
        ),
        "larger": (
            "The entire source is a prefix of the destination, which has extra bytes.",
            "副本开头与原件一致，但尾部多出数据。",
        ),
        "changed": (
            f"First different byte at offset {offset:,} (counting from zero)."
            if offset is not None
            else "",
            f"首处差异位于第 {offset + 1:,} 个字节。" if offset is not None else "",
        ),
        "unreadable": (
            "Read failed. Check permissions, connections and availability.",
            "无法读取，请检查权限、连接和文件是否仍在。",
        ),
        "unstable": (
            "Item or folder changed during the check. Pause writes and retry.",
            "核验时内容或目录状态发生变化。请暂停写入后重试。",
        ),
        "skipped": (
            "Link, special file, offline item, reparse point or another mounted device.",
            "链接、特殊文件、脱机文件、重解析点或挂载的其他设备，未读取。",
        ),
    }[kind][int(zh)]
    if kind in {"truncated", "larger", "changed"}:
        text += (
            f" 原件 {source_bytes:,} 字节，副本 {destination_bytes:,} 字节。"
            if zh
            else f" Source {source_bytes:,} bytes, copy {destination_bytes:,} bytes."
        )
    if side:
        text = LABELS[lang][side] + " · " + text
    return text


def notes(result, lang):
    words = LABELS[lang]
    notes = []
    if result["cancelled"]:
        notes.append(words["cancel"])
    elif not result["source_files"]:
        notes.append(words["empty"])
    if result["counts"]["resumed"]:
        notes.append(words["reuse"])
    if result["same_volume"]:
        notes.append(words["same"])
    if result["status"] == "different":
        notes.append(words["guidance"])
    notes.extend((words["safety"], words["scope"]))
    return notes


def visible(text):
    """Show unusual filenames without allowing terminal or bidi control sequences."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def render(result, lang):
    words = LABELS[lang]
    status = result["status"]

    def safe(s):
        return escape(visible(s))

    accent = {
        "verified": "#08604a",
        "review": "#775114",
        "incomplete": "#923923",
        "different": "#923923",
    }[status]
    totals = [(words["files"], result["source_files"])]
    totals.extend(
        (words[k], n)
        for k, n in result["counts"].items()
        if n or k in ("matched", "resumed")
    )
    numbers = "".join(
        f"<div><strong>{value:,}</strong>{label}</div>" for label, value in totals
    )
    warnings = "".join(f"<li>{n}</li>" for n in notes(result, lang))
    rows = "".join(
        f"<tr><td><bdi>{safe(row['path'])}</bdi></td><td>{words[row['kind']]}</td>"
        f"<td>{safe(row['detail'])}</td></tr>"
        for row in result["issues"]
    )
    findings = (
        f"<table><thead><tr><th>{words['path']}</th><th>{words['issue']}</th>"
        f"<th>{words['why']}</th></tr></thead><tbody>{rows}</tbody></table>"
        if rows
        else f"<p>{words['clean']}</p>"
    )
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>SpaceProof · {words[status]}</title><style>
body{{background:#f5f7f7;color:#1a2933;font:16px/1.55 system-ui,sans-serif;margin:auto;max-width:1040px;padding:4vw}}
header{{border-bottom:1px solid #c5d1d4;display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}}
time{{font-size:14px}}h1{{font-size:clamp(24px,4vw,34px);line-height:1.2;color:{accent}}}
section{{display:grid;gap:1px;background:#c5d1d4;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));border:1px solid #c5d1d4}}
section div{{padding:14px;background:white;font-size:14px}}strong{{display:block;font-size:25px}}
h2{{font-size:20px;margin-top:30px}}table{{background:white;border-collapse:collapse;width:100%;font-size:14px}}
td,th{{padding:12px 9px;vertical-align:top;text-align:left;border-bottom:1px solid #cad6d6;overflow-wrap:anywhere}}
th{{background:#153a48;color:white}}td:first-child{{width:35%;font-family:monospace}}td:nth-child(2){{width:18%;font-weight:bold}}
ul{{padding-left:21px}}code,bdi{{overflow-wrap:anywhere;white-space:pre-wrap}}tr{{break-inside:avoid}}
@media print{{body{{padding:0;font-size:12px}}th{{color:#153a48}}}}
</style></head><body><header><b>SpaceProof</b><time>{result["finished_utc"]}</time></header>
<h1>{words[status]}</h1>
<p>{words["source"]} · <code>{safe(result["source"])}</code><br>
{words["destination"]} · <code>{safe(result["destination"])}</code></p>
<section>{numbers}</section><ul>{warnings}</ul><h2>{words["table"]}</h2>{findings}</body></html>"""
