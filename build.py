#!/usr/bin/env python3
"""Build the Hamel field map from the idea catalog.

Usage: build.py --data <catalog dir> [--prose <dir>] [--digests <dir>]

<catalog dir> holds ideas.json and meta.json (built from the channel's captions).
<prose dir> holds one <theme>.html fragment per theme, written by hand; a missing
fragment renders a short placeholder. --digests writes one markdown digest per
theme for whoever writes the prose. Everything else (spine, catalog, timeline,
sources, nav.js page list) is generated here so links are never hand-copied.
"""

import argparse
import hashlib
import html
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
CHANNEL = "https://www.youtube.com/@hamelhusain7140"
NOT_SOLO = {ln.split()[0] for ln in (ROOT / "not_solo.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#")}
ALIASES = {"Brian Bishoff": "Bryan Bischof", "Brian Bischof": "Bryan Bischof"}

# (key, page title, short label, one-line description)
ARCS: list[tuple[str, str, str, list[tuple[str, str, str, str]]]] = [
    ("loop", "The eval loop", "wb", [
        ("error-analysis", "Error analysis: look at your data", "Error analysis",
         "Reading traces, open and axial coding, and turning what you see into a list of failure modes worth measuring."),
        ("traces-tooling", "Traces, logging and annotation tools", "Traces & tooling",
         "What to log, how to view it, and why a custom review app usually beats an off-the-shelf dashboard."),
        ("llm-judges", "LLM judges and graders", "LLM judges",
         "When to use a model as a grader, how to write one narrow judge per failure, and how to check it against human labels."),
        ("synthetic-data", "Synthetic data and test sets", "Synthetic data",
         "Generating test inputs along chosen dimensions, keeping them realistic, and knowing when real traffic is better."),
        ("metrics-benchmarks", "Metrics, benchmarks and choosing a model", "Metrics & benchmarks",
         "Why generic scores mislead, what makes a metric actionable, and how far to trust public leaderboards."),
    ]),
    ("systems", "What you are evaluating", "bb", [
        ("agents", "Evaluating agents and multi-step systems", "Agents",
         "Evaluating tool use, long trajectories and handoffs: where to cut a multi-step run into pieces you can grade."),
        ("retrieval", "Retrieval and RAG", "Retrieval & RAG",
         "Measuring retrieval on its own, BM25 next to vectors, rerankers, long context, and why RAG is not dead."),
        ("building", "Building LLM systems: prompts, fine-tuning, pipelines, cost", "Building systems",
         "Prompting, fine-tuning and when it pays, training infrastructure, inference cost, and shipping pipelines in small steps."),
    ]),
    ("practice", "How the work gets done", "wb", [
        ("dev-workflow", "Developer workflow and AI coding", "Dev workflow",
         "Working with coding agents, notebooks and literate programming, and keeping a human in the loop on code you ship."),
        ("process-org", "Process, product and the org", "Process & org",
         "Who owns evals, the benevolent dictator, getting buy-in, and tying measurement to product decisions."),
        ("career-teaching", "Career, consulting and teaching", "Career & teaching",
         "Consulting as a business, writing in public, and how he teaches the course."),
        ("other", "Odds and ends", "Odds and ends",
         "The few ideas that fit none of the themes above."),
    ]),
]
THEMES = [t for _, _, _, ts in ARCS for t in ts]
THEME_NUM = {t[0]: n + 1 for n, t in enumerate(THEMES)}
THEME_ARC = {t[0]: (a, at, col) for a, at, col, ts in ARCS for t in ts}

SCRIPTS = (
    '<script src="{p}nav.js" defer></script>\n'
    '<script src="https://idvorkin-ai-tools.github.io/assets/annotate.js" defer></script>\n'
    '<script src="https://idvorkin-ai-tools.github.io/assets/analytics.js" defer></script>\n'
)
HEAD = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title}</title>
<meta name="description" content="{desc}" />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap" rel="stylesheet" />
<link rel="stylesheet" href="{p}paper.css" />
{extra}</head>
<body>
<header class="bar"><div class="bar-in">
  <div class="brand"><span class="dot"></span>HAMEL&nbsp;HUSAIN&nbsp;//&nbsp;FIELD&nbsp;MAP</div>
  <a class="front-door" href="https://idvorkin-ai-tools.github.io/">&larr; Front Door</a>
  {back}
</div></header>
<main>
"""
FOOTER = (
    "<footer>An unofficial map of the public videos on Hamel Husain's YouTube channel. "
    "The idea summaries are machine-written paraphrases, not quotes; quotes are short, marked, and linked to the moment in the video. "
    "The talks belong to their speakers. Part of <a href=\"https://idvorkin-ai-tools.github.io/\">idvorkin-ai-tools</a>.</footer>\n"
)


def put(path: Path, text: str) -> None:
    """Write atomically: several writers may rebuild at once."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def esc(s: Any) -> str:
    return html.escape(str(s or ""), quote=True)


def mmss(sec: int) -> str:
    h, r = divmod(int(sec), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def yt(vid: str, t: int = 0) -> str:
    return f"https://youtu.be/{vid}?t={int(t)}" if t else f"https://youtu.be/{vid}"


def anchor(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48].rstrip("-")
    return f"i-{slug}-{hashlib.sha1(title.encode()).hexdigest()[:4]}"


def norm(n: str) -> str:
    return ALIASES.get(n, n)


def speaker_label(o: dict[str, Any], v: dict[str, Any]) -> str:
    """Name a speaker only when the video's own title, description or guest list backs it."""
    s = norm(o.get("speaker") or "")
    guests = [norm(g) for g in v.get("guests") or []]
    if s == "Hamel" and solo(v):
        return "Hamel"
    if s and s not in ("Hamel", "unclear", "audience"):
        text = f"{v.get('title', '')} {v.get('description', '')}"
        if s in guests or re.search(r"\b" + re.escape(s) + r"\b", text):
            return s
    if s == "audience":
        return "an audience question"
    return "on Hamel's channel" + (f", with {', '.join(guests)}" if guests else "")


def solo(v: dict[str, Any]) -> bool:
    """No guests listed, and short enough that nobody else is likely talking.
    Long guest-less uploads are often office hours or course lessons with several speakers."""
    if v.get("guests") or v["id"] in NOT_SOLO:
        return False
    return v.get("kind") == "short" or v.get("seconds", 0) < 1500


def unname(text: str, v: dict[str, Any]) -> str:
    """Paraphrases from multi-speaker videos sometimes name Hamel; the captions can't back that."""
    return text if solo(v) else re.sub(r"\bHamel\b", "the speaker", text)


def vtitle(v: dict[str, Any]) -> str:
    return v.get("title") or v["id"]


def load(data: Path) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    ideas = json.loads((data / "ideas.json").read_text())
    meta = json.loads((data / "meta.json").read_text())
    seen: set[str] = set()
    for i in ideas:
        i["anchor"] = anchor(i["title"] + "|" + i["theme"])
        assert i["anchor"] not in seen, i["title"]
        seen.add(i["anchor"])
        if i["theme"] not in THEME_NUM:
            i["theme"] = "other"
        i["occurrences"].sort(key=lambda o: (o["date"], o["t"]), reverse=True)
        for o in i["occurrences"]:
            assert o["vid"] in meta and o["t"] <= meta[o["vid"]].get("seconds", 0) + 1, o["cid"]
    return ideas, meta


def page_of(i: dict[str, Any], from_root: bool) -> str:
    f = f"{i['theme']}.html#{i['anchor']}"
    return ("themes/" + f) if from_root else f


def family_order(its: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rank: dict[str, int] = {}
    for i in its:
        k = i.get("family") or i["anchor"]
        rank[k] = max(rank.get(k, 0), i["videos"])
    return sorted(its, key=lambda i: (-rank[i.get("family") or i["anchor"]], i.get("family") or i["anchor"], -i["videos"], i["title"]))


def idea_html(i: dict[str, Any], meta: dict[str, dict[str, Any]]) -> str:
    occ = i["occurrences"]
    nv = i["videos"]
    tag = f"<span class='tag rec'>{nv} videos</span>" if nv > 1 else "<span class='tag once'>said once</span>"
    b = i["best"]
    bv = meta[b["vid"]]
    f = i["first"]
    who = sorted({speaker_label(o, meta[o["vid"]]) for o in occ if speaker_label(o, meta[o["vid"]]) and not speaker_label(o, meta[o["vid"]]).startswith("on Hamel")})
    lis = "".join(
        f"<li><span class='d'>{esc(o['date'])}</span> <a href='{yt(o['vid'], o['t'])}' target='_blank' rel='noopener'>{esc(vtitle(meta[o['vid']]))} · {mmss(o['t'])}</a>"
        f" <span class='who'>{esc(speaker_label(o, meta[o['vid']]))}</span><br><span class='st'>{esc(unname(o['statement'], meta[o['vid']]))}</span></li>"
        for o in occ
    )
    return (
        f"<div class='idea' id='{i['anchor']}'>"
        f"<div class='idea-h'><a class='idea-t' href='#{i['anchor']}'>{esc(i['title'])}</a> {tag}</div>"
        f"<p class='syn'>{esc(i['synthesis'] if any(speaker_label(o, meta[o['vid']]) == 'Hamel' for o in occ) else re.sub(r'\bHamel\b', 'the speaker', i['synthesis']))}</p>"
        f"<p class='ex'><span class='lbl'>Example</span>{esc(unname(b.get('support') or b.get('statement') or '', bv))} "
        f"<a href='{yt(b['vid'], b['t'])}' target='_blank' rel='noopener'>{esc(vtitle(bv))} · {mmss(b['t'])}</a></p>"
        f"<p class='im'>First said {esc(f['date'][:7])} in <a href='{yt(f['vid'], f['t'])}' target='_blank' rel='noopener'>{esc(f.get('title') or vtitle(meta[f['vid']]))}</a>"
        + (f" · named speakers: {esc(', '.join(who))}" if who else "")
        + "</p>"
        f"<details class='occ'><summary>Every occurrence ({len(occ)}), newest first</summary><ul>{lis}</ul></details>"
        "</div>"
    )


def catalog_html(its: list[dict[str, Any]], meta: dict[str, dict[str, Any]]) -> str:
    out: list[str] = []
    cur = None
    for i in family_order(its):
        fam = i.get("family")
        if fam and fam != cur:
            out.append(f"<div class='family'>{esc(fam)}</div>")
        cur = fam
        out.append(idea_html(i, meta))
    # Double-quote every attribute so link checkers that expect href="…"/id="…" see them.
    return re.sub(r"(\w+)='([^']*)'", r'\1="\2"', "\n".join(out))


def theme_page(key: str, its: list[dict[str, Any]], meta: dict[str, dict[str, Any]], prose: str) -> str:
    n = THEME_NUM[key]
    title, label, desc = next((t[1], t[2], t[3]) for t in THEMES if t[0] == key)
    arc, arc_title, col = THEME_ARC[key]
    rec = sum(1 for i in its if i["videos"] > 1)
    vids = {o["vid"] for i in its for o in i["occurrences"]}
    nxt = THEMES[n] if n < len(THEMES) else None
    h = [HEAD.format(title=f"{esc(title)} — Hamel Husain, mapped", desc=esc(desc), p="../", extra="",
                     back=f'<a class="back" href="../index.html#{arc}">&larr; the map</a>')]
    h.append(f'  <div class="eyebrow"><span class="box {col} mono">THEME {n:02d} OF {len(THEMES)} · {esc(arc_title.upper())}</span>'
             f'<span class="mono">{len(its)} ideas · {rec} recurring · {len(vids)} videos</span></div>\n')
    h.append(f"  <h1>{esc(title)}</h1>\n  <div class=\"authors\">{esc(desc)}</div>\n")
    h.append(f'  <div class="paperlink" style="border-left-color:var(--{"off" if col == "wb" else "def"})"><span class="lbl">Source</span>'
             f'<a href="{CHANNEL}" target="_blank" rel="noopener">Hamel Husain on YouTube: talks, interviews, live streams and Shorts &#8599;</a></div>\n')
    h.append(prose.strip() + "\n" if prose.strip() else
             "  <div class=\"tldr\"><b>Coming soon —</b> the explainer for this theme is being written. The full catalog is below.</div>\n")
    h.append(f'  <h2 id="catalog">All {len(its)} ideas in this theme</h2>\n'
             '  <p class="catnote">Ordered by how many videos an idea came up in. Each idea has a short synthesis, one concrete example, '
             'where it was first said, and a fold with every video where it came up, newest first, each linked to the moment. '
             'The summaries are machine-written paraphrases of what was said, not quotes. A broad idea that came up in many forms is split into its sub-points, '
             'grouped under the broad idea\'s name in small capitals.</p>\n')
    h.append('  <div class="catalog">\n' + catalog_html(its, meta) + "\n  </div>\n")
    if nxt:
        h.append(f'  <div class="callout">Next: <a class="lnk" href="{nxt[0]}.html">Theme {n + 1:02d} · {esc(nxt[1])}</a> · Back to the <a class="lnk" href="../index.html#{arc}">map</a>.</div>\n')
    else:
        h.append('  <div class="callout">That is the last theme. Back to the <a class="lnk" href="../index.html#themes">map</a>, '
                 'or read the <a class="lnk" href="../index.html#timeline">timeline</a> to see what is new.</div>\n')
    h.append("</main>\n" + FOOTER + SCRIPTS.format(p="../") + "</body>\n</html>\n")
    return "".join(h)


def top_ten(ideas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    top: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i in sorted(ideas, key=lambda i: (-i["videos"], i["title"])):
        fam = i.get("family") or i["anchor"]
        if fam not in seen:
            seen.add(fam)
            top.append(i)
        if len(top) == 10:
            break
    return top


SPINE_STYLE = """<style>
  main{max-width:960px}
  .hero{padding:24px 0 8px}
  .hero h1{font-size:clamp(32px,5.5vw,52px);line-height:1.05;margin:10px 0 14px;letter-spacing:-.01em}
  .hero .sub{font-size:18px;color:var(--ink-dim);max-width:760px;line-height:1.55}
  .facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin:26px 0 8px}
  .fact{border:1px solid var(--line-soft);border-radius:8px;padding:12px 14px}
  .fact .k{font-family:'IBM Plex Mono',monospace;font-size:11px;letter-spacing:.12em;text-transform:uppercase;color:var(--ink-dim)}
  .fact .v{font-size:17px;font-weight:600;margin-top:4px}
  section{padding:48px 0;border-bottom:1px solid var(--line-soft);scroll-margin-top:64px}
  section:last-of-type{border-bottom:none}
  .arc-head{display:flex;align-items:baseline;gap:14px;margin:0 0 6px;flex-wrap:wrap}
  .arc-head .idx{font-family:'IBM Plex Mono',monospace;font-size:12px;letter-spacing:.14em;color:var(--ink-dim)}
  .arc-head h2{margin:0;font-size:26px}
  .arc-sub{color:var(--ink-dim);margin:0 0 22px;max-width:720px}
  .row{display:grid;grid-template-columns:44px 1fr;gap:14px;padding:16px 0;border-top:1px solid var(--line-soft);align-items:start}
  .row:first-of-type{border-top:none}
  .row .num{font-family:'IBM Plex Mono',monospace;font-size:13px;color:var(--ink-dim);padding-top:3px}
  .row .name{font-weight:600;font-size:17px;line-height:1.3}
  .row .name a{color:var(--ink)}
  .row .meta{font-family:'IBM Plex Mono',monospace;font-size:11.5px;color:var(--ink-dim);margin:4px 0 6px}
  .row .desc{color:var(--ink-dim);font-size:14.5px;line-height:1.55}
  .amber .row .name a:hover{color:var(--off)} .cyan .row .name a:hover{color:var(--def)}
  .check{width:16px;height:16px;border:1px solid var(--ink-dim);border-radius:4px;display:inline-block;vertical-align:-3px;margin-right:6px;cursor:pointer;background:transparent}
  .check.on{background:var(--off);border-color:var(--off)}
  .cyan .check.on{background:var(--def);border-color:var(--def)}
  .progress{font-family:'IBM Plex Mono',monospace;font-size:12px;color:var(--ink-dim);margin-top:8px}
  ol.top{padding-left:22px} ol.top li{margin:0 0 14px;color:var(--ink-mid);line-height:1.5}
  ol.top li::before{content:none}
  ol.top b{color:var(--ink)} .m{font-family:'IBM Plex Mono',monospace;font-size:11.5px;color:var(--ink-dim)}
  details.mo{border-top:1px solid var(--line-soft);padding:8px 0}
  details.mo summary{cursor:pointer;font-family:'IBM Plex Mono',monospace;font-size:13.5px;color:var(--ink)}
  details.mo ul{margin:8px 0 4px} details.mo li{font-size:14.5px;margin:3px 0}
  .scroll{overflow-x:auto}
  table.src{border-collapse:collapse;width:100%;font-size:13.5px}
  table.src th,table.src td{border-bottom:1px solid var(--line-soft);padding:6px 8px;text-align:left;vertical-align:top}
  table.src th{font-family:'IBM Plex Mono',monospace;font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--ink-dim)}
  table.src td.n{text-align:right;font-family:'IBM Plex Mono',monospace}
  @media (max-width:560px){.row{grid-template-columns:34px 1fr;gap:10px}}
</style>
"""


def spine(ideas: list[dict[str, Any]], meta: dict[str, dict[str, Any]], by_theme: dict[str, list[dict[str, Any]]]) -> str:
    vids = list(meta.values())
    used = {o["vid"] for i in ideas for o in i["occurrences"]}
    long_ = [v for v in vids if v["id"] in used and v.get("kind") != "short"]
    shorts = [v for v in vids if v["id"] in used and v.get("kind") == "short"]
    dates = sorted(v["date"] for v in vids if v["id"] in used and v.get("date"))
    rec = sum(1 for i in ideas if i["videos"] > 1)
    occ_n = sum(len(i["occurrences"]) for i in ideas)
    per_vid: dict[str, int] = defaultdict(int)
    for i in ideas:
        for v in {o["vid"] for o in i["occurrences"]}:
            per_vid[v] += 1
    h = [HEAD.format(title="Hamel Husain, mapped — the ideas on his channel, by theme",
                     desc=f"An unofficial map of Hamel Husain's YouTube channel: {len(ideas)} distinct ideas on evals and building LLM systems, in {len(THEMES)} themes, each linked to every moment it came up.",
                     p="", extra=SPINE_STYLE, back="")]
    h.append('<div class="hero">\n')
    h.append(f'  <div class="eyebrow"><span class="box wb mono">HAMEL HUSAIN · THE MAP</span><span class="mono">{len(THEMES)} themes · {len(ideas)} ideas · {len(long_) + len(shorts)} videos</span></div>\n')
    h.append("  <h1>Hamel Husain, mapped</h1>\n")
    h.append('  <p class="sub">Hamel Husain teaches people how to evaluate and improve AI products: look at your data, write down how it fails, '
             'and measure those failures. His YouTube channel holds years of talks, course lessons, interviews and Shorts. '
             f'This map pulls the distinct ideas out of {len(long_)} videos and live streams and {len(shorts)} Shorts, merges the ones that repeat, '
             'and sorts them into twelve themes, so you can see what the channel keeps coming back to and jump to the moment it is said.</p>\n')
    h.append('  <div class="tldr"><b>In short —</b> the core of the channel is one loop. Read real traces until you can name the ways your product fails; '
             'count those failures; write a narrow check for each one that matters (code where you can, an LLM judge you have checked against your own labels where you must); '
             'fix, and repeat. Most of the other themes are that loop applied somewhere: to retrieval, to agents, to fine-tuning, to an org that has to own it.</div>\n')
    facts = [
        ("Ideas", f"{len(ideas):,}"), ("Recurring", f"{rec} in 2+ videos"), ("Moments linked", f"{occ_n:,}"),
        ("Videos & streams", str(len(long_))), ("Shorts", str(len(shorts))), ("Span", f"{dates[0][:7]} → {dates[-1][:7]}"),
    ]
    h.append('  <div class="facts">' + "".join(f'<div class="fact"><div class="k">{k}</div><div class="v">{esc(v)}</div></div>' for k, v in facts) + "</div>\n")
    h.append('  <p class="progress" id="progress">Tick a theme when you have read it; this browser remembers.</p>\n</div>\n')

    h.append('<section id="how">\n  <div class="arc-head"><span class="idx">HOW TO READ</span><h2>What this is, and how to read it</h2></div>\n')
    h.append("  <p>Every video's captions were read by a model that wrote down each distinct claim with its timestamp. "
             f"Claims that make the same point across videos were merged into one idea, giving {len(ideas):,} ideas from {occ_n:,} claims. "
             "Each theme page opens with an explainer of how that part of his thinking fits together, then lists every idea in the theme.</p>\n")
    h.append("  <ul>\n"
             "    <li><b>Start with the ten below.</b> They are the ideas that came up in the most videos, one per family, and they are the core of what he teaches.</li>\n"
             "    <li><b>Then open a theme.</b> The eval loop arc is the method; the other two arcs apply it to systems and to the work around it.</li>\n"
             "    <li><b>Each idea</b> has a short synthesis, one concrete example linked to its moment in the video, where it was first said, and a fold with every occurrence, newest first.</li>\n"
             "    <li><b>The timeline</b> groups ideas by the month they were first said, so you can read what is new without rereading the old.</li>\n"
             "  </ul>\n")
    h.append('  <div class="callout">Read with care. The idea summaries are machine-written paraphrases, not quotes: follow the link to hear what was actually said. '
             "Captions carry no speaker labels, so a speaker is named only when the video's title, description or guest list backs it; "
             "otherwise the line says <i>on Hamel's channel</i>. Many videos are interviews and guest lectures, so not every idea here is Hamel's own. "
             "Some near-duplicate ideas survived the merge. This is an unofficial fan map, not affiliated with Hamel Husain or his course.</div>\n</section>\n")

    h.append('<section id="top">\n  <div class="arc-head"><span class="idx">START HERE</span><h2>The ten most-repeated ideas</h2></div>\n  <ol class="top">\n')
    for i in top_ten(ideas):
        first = i["synthesis"].split(". ")[0].rstrip(".")
        h.append(f'    <li><a href="{page_of(i, True)}"><b>{esc(i["title"])}</b></a> <span class="m">· {i["videos"]} videos since {esc(i["first"]["date"][:7])} · {esc(next(t[2] for t in THEMES if t[0] == i["theme"]))}</span><br>{esc(first)}.</li>\n')
    h.append("  </ol>\n</section>\n")

    h.append('<section id="themes">\n  <div class="arc-head"><span class="idx">THEMES</span><h2>Twelve themes, three arcs</h2></div>\n'
             '  <p class="arc-sub">The arcs run from the method itself, to the kinds of system it is applied to, to the work around it.</p>\n</section>\n')
    for arc, arc_title, col, ts in ARCS:
        cls = "amber" if col == "wb" else "cyan"
        h.append(f'<section id="{arc}" class="{cls}">\n  <div class="arc-head"><span class="idx">ARC {[a[0] for a in ARCS].index(arc) + 1}</span><h2>{esc(arc_title)}</h2></div>\n')
        for key, title, _, desc in ts:
            its = by_theme[key]
            r = sum(1 for i in its if i["videos"] > 1)
            nv = len({o["vid"] for i in its for o in i["occurrences"]})
            h.append(f'  <div class="row"><div class="num"><span class="check" data-p="{key}" role="button" tabindex="0" aria-label="Mark read"></span>{THEME_NUM[key]:02d}</div><div>'
                     f'<div class="name"><a href="themes/{key}.html">{esc(title)}</a></div>'
                     f'<div class="meta">{len(its)} ideas · {r} recurring · {nv} videos</div><div class="desc">{esc(desc)}</div></div></div>\n')
        h.append("</section>\n")

    by_month: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for i in ideas:
        by_month[i["first"]["date"][:7] or "undated"].append(i)
    h.append('<section id="timeline">\n  <div class="arc-head"><span class="idx">TIMELINE</span><h2>Ideas by the month first said</h2></div>\n'
             '  <p class="arc-sub">Newest month first. "First said" is the earliest video on the channel where the idea came up, so a month with an old guest lecture uploaded late can look busy.</p>\n')
    for mo in sorted(by_month, reverse=True):
        its = sorted(by_month[mo], key=lambda i: (-i["videos"], i["title"]))
        h.append(f'  <details class="mo"><summary>{esc(mo)} <span class="m">· {len(its)} new ideas</span></summary><ul>\n')
        for i in its:
            h.append(f'    <li><a href="{page_of(i, True)}">{esc(i["title"])}</a> <span class="m">· {esc(next(t[2] for t in THEMES if t[0] == i["theme"]))}'
                     + (f" · recurs in {i['videos']} videos" if i["videos"] > 1 else "") + "</span></li>\n")
        h.append("  </ul></details>\n")
    h.append("</section>\n")

    def row(v: dict[str, Any]) -> str:
        g = ", ".join(dict.fromkeys(norm(x) for x in v.get("guests") or []))
        live = ' <span class="m">live</span>' if v.get("kind") == "stream" else ""
        return (f'<tr><td class="m">{esc(v.get("date"))}</td><td><a href="{yt(v["id"])}" target="_blank" rel="noopener">{esc(vtitle(v))}</a>{live} '
                f'<span class="m">{mmss(v.get("seconds", 0))}</span></td><td>{esc(g)}</td><td class="n">{per_vid.get(v["id"], 0)}</td></tr>\n')

    head = '<div class="scroll"><table class="src"><tr><th>Date</th><th>Video</th><th>Guests</th><th>Ideas</th></tr>\n'
    h.append('<section id="sources">\n  <div class="arc-head"><span class="idx">SOURCES</span><h2>Every video the map draws on</h2></div>\n'
             f'  <p class="arc-sub">Newest first. Guests are as named in the video\'s own title or description. "Ideas" counts the catalog ideas that cite the video. '
             f'All from <a href="{CHANNEL}" target="_blank" rel="noopener">Hamel\'s YouTube channel</a>; uploads with no speech are left out.</p>\n')
    h.append(head + "".join(row(v) for v in sorted(long_, key=lambda v: v.get("date", ""), reverse=True)) + "</table></div>\n")
    h.append(f'  <details class="mo"><summary>Shorts <span class="m">· {len(shorts)}</span></summary>{head}'
             + "".join(row(v) for v in sorted(shorts, key=lambda v: v.get("date", ""), reverse=True)) + "</table></div></details>\n</section>\n")
    h.append('<section id="related">\n  <div class="arc-head"><span class="idx">RELATED</span><h2>Sibling maps</h2></div>\n'
             '  <ul><li><a href="https://idvorkin-ai-tools.github.io/llm-judges-field-map/">LLM Judges, mapped</a>: a mini-course on whether to believe an LLM judge.</li>\n'
             '  <li><a href="https://idvorkin-ai-tools.github.io/">The Front Door</a>: every explainer site in the org.</li></ul>\n</section>\n')
    h.append("</main>\n" + FOOTER)
    h.append("""<script>
(function(){
  var key='hamel-map-read', state={};
  try{state=JSON.parse(localStorage.getItem(key)||'{}')}catch(e){}
  var boxes=document.querySelectorAll('.check');
  function paint(){var n=0;boxes.forEach(function(b){var on=!!state[b.dataset.p];b.classList.toggle('on',on);b.setAttribute('aria-pressed',on);if(on)n++});
    document.getElementById('progress').textContent=n?n+' of '+boxes.length+' themes read.':'Tick a theme when you have read it; this browser remembers.'}
  function flip(b){state[b.dataset.p]=!state[b.dataset.p];try{localStorage.setItem(key,JSON.stringify(state))}catch(e){}paint()}
  boxes.forEach(function(b){b.addEventListener('click',function(){flip(b)});b.addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();flip(b)}})});
  paint();
})();
</script>
""")
    h.append(SCRIPTS.format(p="") + "</body>\n</html>\n")
    return "".join(h)


def nav_js() -> str:
    src = (ROOT / "nav.js").read_text()
    groups = [["Field map", [["index.html", "Home · the map"]]]]
    for _, arc_title, _, ts in ARCS:
        groups.append([arc_title, [[f"themes/{k}.html", f"{THEME_NUM[k]:02d} {lbl}"] for k, _, lbl, _ in ts]])
    new = "var PAGES = " + json.dumps(groups, ensure_ascii=False) + ";"
    return re.sub(r"var PAGES = \[.*?\];", lambda _: new, src, count=1, flags=re.S)


def digest(key: str, its: list[dict[str, Any]], meta: dict[str, dict[str, Any]]) -> str:
    title = next(t[1] for t in THEMES if t[0] == key)
    out = [f"# Digest: theme {THEME_NUM[key]:02d} {title} ({key})\n",
           f"{len(its)} ideas. Anchor = the id on themes/{key}.html; link ideas as `#<anchor>`.\n"]
    cur = None
    for i in family_order(its):
        if i.get("family") and i["family"] != cur:
            out.append(f"\n## family: {i['family']}\n")
        cur = i.get("family")
        b, f = i["best"], i["first"]
        out.append(f"\n### {i['title']}\nanchor: {i['anchor']} · {i['videos']} videos · first said {f['date']} in \"{f.get('title')}\" {yt(f['vid'], f['t'])}\n"
                   f"synthesis: {i['synthesis']}\n"
                   f"example ({speaker_label({'speaker': 'unclear'}, meta[b['vid']])}; video \"{vtitle(meta[b['vid']])}\" {yt(b['vid'], b['t'])}): {b.get('support') or ''}\n")
        for o in i["occurrences"][:3]:
            out.append(f"- {o['date']} {yt(o['vid'], o['t'])} [{speaker_label(o, meta[o['vid']])}] \"{vtitle(meta[o['vid']])}\": {o['statement']}\n")
        if len(i["occurrences"]) > 3:
            out.append(f"- … {len(i['occurrences']) - 3} more occurrences\n")
    vids = sorted({o["vid"] for i in its for o in i["occurrences"]}, key=lambda v: meta[v].get("date", ""), reverse=True)
    out.append("\n# Videos cited in this theme (id · date · kind · guests · title)\n")
    for v in vids:
        m = meta[v]
        g = ", ".join(dict.fromkeys(norm(x) for x in m.get("guests") or [])) or ("none (solo)" if solo(m) else "none listed, but likely several speakers (not solo)")
        out.append(f"- {v} · {m.get('date')} · {m.get('kind')} · guests: {g} · {vtitle(m)}\n")
    return "".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--prose", type=Path)
    ap.add_argument("--digests", type=Path)
    a = ap.parse_args()
    ideas, meta = load(a.data)
    by_theme: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for i in ideas:
        by_theme[i["theme"]].append(i)
    assert sum(len(v) for v in by_theme.values()) == len(ideas)
    (ROOT / "themes").mkdir(exist_ok=True)
    rendered = 0
    for key, *_ in THEMES:
        p = a.prose / f"{key}.html" if a.prose else None
        prose = p.read_text() if p and p.exists() else ""
        doc = theme_page(key, by_theme[key], meta, prose)
        rendered += doc.count('<div class="idea" id=')
        put(ROOT / "themes" / f"{key}.html", doc)
        if a.digests:
            a.digests.mkdir(parents=True, exist_ok=True)
            (a.digests / f"{key}.md").write_text(digest(key, by_theme[key], meta))
    assert rendered == len(ideas), (rendered, len(ideas))
    put(ROOT / "index.html", spine(ideas, meta, by_theme))
    put(ROOT / "nav.js", nav_js())
    print(f"{len(ideas)} ideas, {sum(len(i['occurrences']) for i in ideas)} occurrences, {len(THEMES)} theme pages")


if __name__ == "__main__":
    main()
