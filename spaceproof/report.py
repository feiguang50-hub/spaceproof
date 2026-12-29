"""Local explanations, shared between the terminal and the standalone report."""

from html import escape

from .plan import byte_label, recopy_indices

LABELS = {
    "en": {
        "verified": "All regular files match",
        "different": "Differences found",
        "review": "Review required",
        "incomplete": "Comparison incomplete",
        "matched": "Read and matched",
        "resumed": "Reused matches",
        "missing": "Missing from copy",
        "extra": "Only in copy",
        "truncated": "Shorter copy",
        "larger": "Longer copy",
        "changed": "Content differs",
        "conflict": "Path or identity conflict",
        "unreadable": "Cannot read",
        "unstable": "Changed during check",
        "skipped": "Not checked",
        "source": "Original folder",
        "destination": "Copy folder",
        "same": "Both folders appear to be on the same device. A drive failure could affect both.",
        "cancel": "Stopped early. Counts are partial.",
        "empty": "No regular source files were found. Check the selected folders.",
        "reuse": "Reused matches rely on file metadata. Run without resume for a fresh comparison.",
        "safety": "Keep the originals and an independent backup.",
        "scope": "Permissions, timestamps, extended attributes and alternate data streams are not compared.",
        "table": "Findings",
        "files": "Regular source files",
        "path": "Relative path",
        "why": "Details",
        "clean": "No path differences recorded.",
        "partial": "Comparison incomplete. Run a fresh check before relying on these results.",
        "issue": "Finding",
    },
    "zh": {
        "verified": "普通文件内容一致",
        "different": "发现差异",
        "review": "需要复核",
        "incomplete": "核对未完成",
        "matched": "内容一致",
        "resumed": "沿用记录",
        "missing": "副本缺失",
        "extra": "仅在副本中",
        "truncated": "副本较短",
        "larger": "副本较长",
        "changed": "内容不一致",
        "conflict": "路径或文件冲突",
        "unreadable": "读取失败",
        "unstable": "核对时有变动",
        "skipped": "未核对",
        "source": "原件目录",
        "destination": "副本目录",
        "same": "两个目录可能在同一台设备上，设备故障会影响两份数据。",
        "cancel": "已停止，统计仅含已核对的项目。",
        "empty": "原件目录中没有普通文件，请检查路径。",
        "reuse": "沿用记录只核对了文件属性。要重新读取所有文件，请从头核对。",
        "safety": "请保留原件和独立备份。",
        "scope": "不比对权限、时间戳、扩展属性或备用数据流。",
        "table": "核对明细",
        "files": "原件",
        "path": "相对路径",
        "why": "说明",
        "clean": "未发现路径差异。",
        "partial": "核对未完成。请重新核对。",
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
    unsafe_name=False,
    side=None,
    candidate="",
    candidate_differs=False,
    same_content_at="",
):
    zh = lang == "zh"
    if same_content_at and kind == "missing":
        return (
            f"副本中的 {same_content_at} 与原件逐字节一致。请核对文件名或位置。"
            if zh
            else f"Identical bytes at {same_content_at} in the copy. Check the name and location."
        )
    if same_content_at and kind == "extra":
        return (
            f"与原件中的 {same_content_at} 逐字节一致，路径不同。"
            if zh
            else f"Identical bytes at {same_content_at} in the original, under a different path."
        )
    if kind == "missing" and candidate_differs:
        return (
            f"副本中有写法相近的 {candidate}，但文件内容不同。"
            if zh
            else f"The similarly named {candidate} in the copy has different contents."
        )
    if kind == "missing" and candidate:
        return (
            f"可能仅大小写或字符编码形式不同。请核对 {candidate}，尚未验证内容。"
            if zh
            else f"Possible case or Unicode spelling difference. Inspect {candidate}. Contents unverified."
        )
    if kind == "conflict" and shared:
        return (
            "副本指向原件目录里的某个文件，无法算作独立副本。"
            if zh
            else "This destination shares a file identity with an original. It is not an independent copy."
        )
    text = {
        "missing": (
            "This path is missing from the copy.",
            "副本目录中没有这个路径。",
        ),
        "extra": (
            "This path is missing from the original.",
            "原件目录中没有这个路径。",
        ),
        "conflict": (
            "A folder and a file occupy the same relative path.",
            "同一路径一边是文件，另一边是目录。",
        ),
        "truncated": (
            "The end of the file is missing. Earlier bytes match.",
            "副本缺少末尾的数据，前面的内容一致。",
        ),
        "larger": (
            "The copy has extra bytes at the end.",
            "副本末尾多出数据，前面的内容一致。",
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
            "核对期间文件或目录发生变化，请暂停写入后重试。",
        ),
        "skipped": (
            "Link, special file, offline item, reparse point or another mounted device.",
            "链接、特殊文件、脱机文件、重解析点或挂载的其他设备，未读取。",
        ),
    }[kind][int(zh)]
    if unsafe_name:
        text = (
            "Windows 可能打开另一个同名文件。请检查末尾的点、空格或保留名称。"
            if zh
            else "Windows may open a different file. Check for trailing dots, spaces or reserved names."
        )
    if kind in {"truncated", "larger", "changed"}:
        text += (
            f" 原件 {source_bytes:,} 字节，副本 {destination_bytes:,} 字节。"
            if zh
            else f" Source {source_bytes:,} {'byte' if source_bytes == 1 else 'bytes'}, "
            f"copy {destination_bytes:,} {'byte' if destination_bytes == 1 else 'bytes'}."
        )
    if side:
        text = LABELS[lang][side] + " · " + text
    return text


def finding_label(item, lang):
    if item.get("same_content_at"):
        if item["kind"] == "missing":
            return "副本在其他位置" if lang == "zh" else "Found elsewhere"
        return "与异名原件相同" if lang == "zh" else "Matches original"
    return LABELS[lang][item["kind"]]


def describe(item, lang):
    """Rebuild a finding in the current UI language from its recorded facts."""
    fields = {k: v for k, v in item.items() if k not in {"path", "kind", "detail"}}
    return explain(lang, item["kind"], **fields)


def disk_note(result, lang):
    if result["same_volume"]:
        return LABELS[lang]["same"]
    if "shared_disks" not in result:
        return ""
    disks = result["shared_disks"]
    if disks is None:
        return (
            "无法确认两个目录是否在同一块磁盘上。盘符不同也可能共用磁盘。"
            if lang == "zh"
            else "Windows could not identify both disks. Drive letters can share a disk."
        )
    if not disks:
        return ""
    numbers = ", ".join(str(i) for i in disks)
    if lang == "zh":
        return f"两个分区共用磁盘 {numbers}。这块磁盘故障时，两份数据都可能丢失。"
    label = "disk" if len(disks) == 1 else "disks"
    return (
        f"Both volumes use {label} {numbers}. A disk failure could affect both copies."
    )


def notes(result, lang):
    words = LABELS[lang]
    notes = []
    if result["cancelled"]:
        notes.append(words["cancel"])
    elif not result["source_files"]:
        notes.append(words["empty"])
    if result["counts"]["resumed"]:
        notes.append(words["reuse"])
    if warning := disk_note(result, lang):
        notes.append(warning)
    if result["status"] == "different":
        selected = recopy_indices(result)
        if selected:
            amount = byte_label(
                sum(result["issues"][i]["source_bytes"] for i in selected), lang == "zh"
            )
            n = len(selected)
            notes.append(
                f"补拷清单共 {n:,} 个文件，原件合计 {amount}。请先确认保留哪个版本，再重新核对。"
                if lang == "zh"
                else f"Review {n:,} {'file' if n == 1 else 'files'} for recopy ({amount} in the original). Choose which version to keep before comparing again."
            )
        else:
            notes.append(
                "请核对路径和文件类型，再从头核对。"
                if lang == "zh"
                else "Check names, locations and file types, then compare again."
            )
    notes.extend((words["safety"], words["scope"]))
    return notes


def visible(text):
    """Show unusual filenames without allowing terminal or bidi control sequences."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def error_message(exc, lang):
    text = visible(str(exc))
    if lang != "zh":
        return text
    if isinstance(exc, FileExistsError):
        path = exc.filename or text.partition(": ")[2]
        return f"文件已存在，请另选一个新文件名。\n{visible(str(path))}"
    if isinstance(exc, FileNotFoundError):
        return f"找不到指定的文件或文件夹。\n{visible(str(exc.filename))}"
    if isinstance(exc, PermissionError):
        return f"没有读写权限，请检查文件夹和文件权限。\n{visible(str(exc.filename))}"
    if isinstance(exc, ValueError):
        message, _, path = text.partition(": ")
        reason = {
            "Ambiguous or reserved Windows path": "Windows 路径含保留名称或末尾的点、空格。",
            "Choose separate, non-nested folders.": "请选择两个不同且互不嵌套的文件夹。",
            "Expected a regular directory, not a link or special file": "请选择普通文件夹。",
            "Choose an existing directory outside both trees": "请将文件保存在两个核对目录之外。",
            "Use .txt for the file list.": "清单文件名应以 .txt 结尾。",
            "Invalid file list.": "清单中有无法补拷的项目，请重新核对。",
            "No files to list.": "目前没有可列入清单的文件。",
            "Use .html or .json for the report.": "报告文件名应以 .html 或 .json 结尾。",
            "Choose a separate .jsonl checkpoint file.": "请选择新的 .jsonl 进度文件。",
            "Expected a checkpoint file": "请选择普通进度文件。",
            "Checkpoint does not belong to this pair of folders.": "这份进度与所选文件夹不符。",
            "Malformed checkpoint record.": "进度文件格式有误，请检查是否损坏。",
        }.get(message)
        if reason:
            return reason + ("\n" + path if path else "")
    return text


_STYLE = """
*{box-sizing:border-box}
body{margin:0 auto;padding:28px clamp(16px,4vw,48px);max-width:1090px;color:#171717;
  font:15px/1.5 system-ui,'Microsoft YaHei UI',sans-serif;font-variant-numeric:tabular-nums}
header,section,header b{display:flex;align-items:center;flex-wrap:wrap}
header{justify-content:space-between;border-bottom:2px solid #272727;gap:8px;padding-bottom:14px}
header b{font-size:20px;gap:8px;letter-spacing:-.6px}
time,dt,footer{color:#5a5a5a;font-size:14px}
h1{font-size:clamp(24px,3.1vw,32px);letter-spacing:-.6px;margin:20px 0 12px;line-height:1.25}
dl{display:grid;grid-template-columns:auto 1fr;gap:4px 18px;margin:16px 0}
dd{margin:0}dd,bdi{overflow-wrap:anywhere;white-space:pre-wrap;font:14px/1.5 Consolas,monospace}
section{border-block:1px solid #d2d2d2;padding:12px 0;gap:6px 24px}
section span{color:#494949;font-size:14px}
section strong{font-size:18px;color:#232323;margin-left:6px}
h2{font-size:19px;margin:20px 0 8px}
#recopy{margin:0 6px 0 0;accent-color:#222;vertical-align:middle}
label{font-size:14px;cursor:pointer;vertical-align:middle}
#recopy:checked~table .other{display:none}
h2 .limited{display:none}
#recopy:checked~h2 .limited{display:inline}
#recopy:checked~h2 .all{display:none}
@media screen{#recopy~h2{display:inline-block;margin-right:24px;order:-1}
#recopy,label{position:relative;top:-2px}
main{display:flex;flex-wrap:wrap;align-items:baseline;column-gap:4px}
main>h1,main>section,main>dl,main>table{flex:0 0 100%;min-width:0}
main>h1,main>section,main>dl{order:-2}
#recopy~h2{margin-bottom:8px}
label{margin:0 0 10px}
}
table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:14px}
th,td{padding:10px 12px;text-align:left;overflow-wrap:anywhere;vertical-align:top;border-bottom:1px solid #dedede}
th{background:#f4f4f4;color:#393939;font-weight:600;position:sticky;top:0}
th:first-child{width:30%}th:nth-child(2){width:21%}td:nth-child(2){font-weight:600}
tr{break-inside:avoid}tbody tr:hover{background:#f9f9f9}
footer{margin-top:20px}footer p{margin:5px 0}footer p:first-child{color:#303030;font-weight:600}
@media screen and (max-width:720px){
  header,section{gap:4px 16px}body{padding-top:16px}
  dl{display:block}dd{margin:2px 0 8px}table,tbody,td{display:block}thead{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
  tr{display:flex;flex-direction:column;gap:4px;border-top:1px solid #cfcfcf;padding:11px 0}
  td{border:0;padding:0}td:nth-child(2){order:-1;color:#424242}
}
@media print{
  @page{margin:14mm}
  #recopy,label{display:none}
  body{padding:0;font-size:10pt}th{position:static}td,th{padding:5pt}
  table,bdi,dd,time,footer,section span{font-size:9pt}h1{font-size:17pt}h2{break-after:avoid}
}
"""

_MARK = """<svg width="30" height="30" viewBox="0 0 64 64" aria-hidden="true">
<path d="M3 12Q3 6 10 6H25L33 14H54Q61 14 61 21V49Q61 56 54 56H10Q3 56 3 49Z" fill="#505050"/>
<path d="M5 17H59V49Q59 54 54 54H10Q5 54 5 49Z" fill="#dedede"/>
<rect x="2" y="21" width="60" height="38" rx="7" fill="#232323"/>
<path d="m20 39 8 8 16-17" stroke="white" fill="none" stroke-width="5.5" stroke-linejoin="round" stroke-linecap="round"/>
</svg>"""


def render(result, lang):
    words = LABELS[lang]
    status = result["status"]

    def safe(s):
        return escape(visible(s))

    totals = [(words["files"], result["source_files"])]
    totals.extend(
        (words[k], n) for k, n in result["counts"].items() if n or k == "matched"
    )
    numbers = "".join(
        f"<span>{label}<strong>{value:,}</strong></span>" for label, value in totals
    )
    warnings = "".join(f"<p>{safe(n)}</p>" for n in notes(result, lang))
    selected = set(recopy_indices(result))

    def entry(i, row):
        tag = '<tr class="other">' if selected and i not in selected else "<tr>"
        return (
            f"{tag}<td><bdi>{safe(row['path'])}</bdi></td><td>{finding_label(row, lang)}</td>"
            f"<td>{safe(describe(row, lang))}</td></tr>"
        )

    rows = "".join(entry(i, row) for i, row in enumerate(result["issues"]))
    title = f"{words['table']} ({len(result['issues']):,})"
    header = f"<h2>{title}</h2>"
    if selected and len(selected) < len(result["issues"]):
        prompt = "只看补拷清单" if lang == "zh" else "Show recopy list only"
        subset = "补拷清单" if lang == "zh" else "Recopy list"
        header = (
            f'<input type="checkbox" id="recopy" autocomplete="off"><label for="recopy">{prompt}</label>'
            f'<h2><span class="all">{title}</span><span class="limited">{subset} ({len(selected):,})</span></h2>'
        )
    findings = (
        f"{header}"
        f"<table><thead><tr><th>{words['path']}</th><th>{words['issue']}</th>"
        f"<th>{words['why']}</th></tr></thead><tbody>{rows}</tbody></table>"
        if rows
        else f"<p>{words['partial' if status == 'incomplete' else 'clean']}</p>"
    )
    stamp = safe(result["finished_utc"])
    when = stamp.replace("T", " ").replace("+00:00", " UTC")
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>SpaceProof · {words[status]}</title><style>{_STYLE}</style></head><body>
<header><b>{_MARK}SpaceProof</b><time datetime="{stamp}">{when}</time></header>
<main><h1>{words[status]}</h1>
<dl><dt>{words["source"]}</dt><dd dir="auto">{safe(result["source"])}</dd>
<dt>{words["destination"]}</dt><dd dir="auto">{safe(result["destination"])}</dd></dl>
<section>{numbers}</section>{findings}</main><footer>{warnings}</footer></body></html>"""
