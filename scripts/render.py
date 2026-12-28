#!/usr/bin/env python3
"""Render the academic poster, README, and CV from data/profile.yml.

The generator uses only the Python standard library. Re-running it is
idempotent: the same profile data always produces the same README.md,
CV.md, and SVG posters.

Usage:
    python3 scripts/render.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "profile.yml"
README_PATH = ROOT / "README.md"
CV_PATH = ROOT / "CV.md"
POSTER_LIGHT = ROOT / "assets" / "poster-light.svg"
POSTER_DARK = ROOT / "assets" / "poster-dark.svg"

FORBIDDEN_SNIPPETS = (
    "18858189621",
    "1998",
    "278/300,000",
    "Gaokao",
    "pku-ccme-alumni-association",
    "沈杨翊",
    "accepted",
    "Published in CCS",
)

THEMES = {
    "light": {
        "bg": "#f6efe4",
        "panel": "#fffaf3",
        "ink": "#2a211c",
        "muted": "#6d5c52",
        "crimson": "#8b1e24",
        "vermilion": "#e5554e",
        "rule": "#d8c7b2",
        "rail": "#8b1e24",
        "chip_bg": "#f3e2d4",
        "chip_ink": "#8b1e24",
        "motif": "#8b1e24",
        "motif_soft": "#e5554e",
        "motif_fade": "#d9c4ae",
        "footer": "#efe4d4",
    },
    "dark": {
        "bg": "#14110f",
        "panel": "#1c1815",
        "ink": "#f4eadc",
        "muted": "#c9b7a6",
        "crimson": "#f0b2a8",
        "vermilion": "#e5554e",
        "rule": "#3d332c",
        "rail": "#8b1e24",
        "chip_bg": "#2a211c",
        "chip_ink": "#f0b2a8",
        "motif": "#e8a399",
        "motif_soft": "#e5554e",
        "motif_fade": "#4a3b34",
        "footer": "#1a1613",
    },
}


def parse_scalar(raw: str):
    text = raw.strip()
    if text in {"", "null", "~"}:
        return None
    if text in {"true", "True"}:
        return True
    if text in {"false", "False"}:
        return False
    if text == "[]":
        return []
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [parse_scalar(part) for part in split_flow(inner)]
    if (text.startswith('"') and text.endswith('"')) or (
        text.startswith("'") and text.endswith("'")
    ):
        return text[1:-1]
    if text.isdigit() or (text.startswith("-") and text[1:].isdigit()):
        return int(text)
    return text


def split_flow(inner: str) -> list[str]:
    parts = []
    buf = []
    quote = None
    for char in inner:
        if quote:
            buf.append(char)
            if char == quote:
                quote = None
            continue
        if char in {'"', "'"}:
            quote = char
            buf.append(char)
            continue
        if char == ",":
            parts.append("".join(buf).strip())
            buf = []
            continue
        buf.append(char)
    if buf:
        parts.append("".join(buf).strip())
    return parts


def load_yaml(path: Path) -> dict:
    """Parse the restricted YAML subset used by data/profile.yml."""
    rows: list[tuple[int, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        rows.append((indent, raw.strip()))

    def parse_block(index: int, indent: int):
        if index >= len(rows):
            return None, index
        current_indent, content = rows[index]
        if current_indent < indent:
            return None, index
        if content.startswith("- "):
            return parse_list(index, current_indent)
        return parse_map(index, current_indent)

    def parse_map(index: int, indent: int):
        mapping: dict = {}
        while index < len(rows):
            current_indent, content = rows[index]
            if current_indent < indent:
                break
            if current_indent > indent:
                raise ValueError(f"Unexpected indent in map: {content}")
            if content.startswith("- "):
                break
            if ":" not in content:
                raise ValueError(f"Expected key: {content}")
            key, rest = content.split(":", 1)
            key = key.strip()
            rest = rest.strip()
            index += 1
            if rest:
                mapping[key] = parse_scalar(rest)
                continue
            if index >= len(rows) or rows[index][0] <= indent:
                mapping[key] = None
                continue
            value, index = parse_block(index, rows[index][0])
            mapping[key] = value
        return mapping, index

    def parse_list(index: int, indent: int):
        items = []
        while index < len(rows):
            current_indent, content = rows[index]
            if current_indent < indent:
                break
            if current_indent != indent or not content.startswith("- "):
                break
            rest = content[2:].strip()
            index += 1
            if rest and ":" in rest and not rest.startswith(("'", '"', "[")):
                key, value = rest.split(":", 1)
                item = {key.strip(): parse_scalar(value.strip()) if value.strip() else None}
                if index < len(rows) and rows[index][0] > indent:
                    nested, index = parse_map(index, rows[index][0])
                    if item[key.strip()] is None and key.strip() in nested:
                        item.update(nested)
                    else:
                        item.update(nested)
                items.append(item)
                continue
            if rest:
                items.append(parse_scalar(rest))
                continue
            value, index = parse_block(index, rows[index][0] if index < len(rows) else indent)
            items.append(value)
        return items, index

    data, next_index = parse_block(0, rows[0][0])
    if next_index != len(rows):
        raise ValueError("YAML parser did not consume the whole profile file")
    if not isinstance(data, dict):
        raise ValueError("profile.yml must contain a mapping")
    return data


def load_profile() -> dict:
    return load_yaml(DATA_PATH)


def xml(text: object) -> str:
    return escape(str(text), {'"': "&quot;", "'": "&apos;"})


def author_markdown(authors: list[dict]) -> str:
    parts = []
    for author in authors:
        name = author["name"]
        marks = author.get("marks") or []
        label = f"**{name}**" if name == "Yida Jiang" else name
        suffixes = []
        if "co-first" in marks:
            suffixes.append("‡")
        if "co-corresponding" in marks:
            suffixes.append("\\*")
        if suffixes:
            label = f"{label}{''.join(suffixes)}"
        parts.append(label)
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return ", ".join(parts[:-1]) + ", and " + parts[-1]


def publication_line(pub: dict, index: int) -> str:
    authors = author_markdown(pub["authors"])
    citation = pub.get("citation") or f"{pub['venue']} ({pub['year']})"
    link = pub.get("url") or (pub.get("preprint") or {}).get("url")
    title = f"[{pub['title']}]({link})" if link else pub["title"]
    lines = [
        f"{index}. {authors}. {title}. *{citation}*.",
        f"   **{pub['status_label']}.** {pub['role']}." if pub.get("role") else f"   **{pub['status_label']}.**",
    ]
    if pub.get("date") and pub.get("status") == "published":
        lines.append(f"   Published {pub['date']}.")
    if pub.get("highlight"):
        lines.append(f"   {pub['highlight']}")
    if pub.get("doi"):
        lines.append(f"   DOI: [{pub['doi']}]({pub['url']})")
    preprint = pub.get("preprint")
    if preprint:
        lines.append(
            f"   Preprint: {preprint['server']}, "
            f"DOI [{preprint['doi']}]({preprint['url']}) ({preprint['date']})."
        )
        lines.append(
            "   ‡ Co-first author. \\* Co-corresponding authors: Yida Jiang and Chun Tang."
        )
    return "\n".join(lines)


def patent_line(patent: dict, index: int) -> str:
    inventors = ", ".join(patent["inventors"])
    lines = [
        f"{index}. {patent['title']}. {patent['kind']}, {patent['number']}.",
        f"   Inventors: {inventors}.",
        f"   **{patent['status_label']}.**",
    ]
    if patent.get("applicant"):
        lines.append(f"   Applicant: {patent['applicant']}.")
    if patent.get("grant_date"):
        lines.append(f"   Grant date: {patent['grant_date']}.")
    if patent.get("application_number"):
        lines.append(
            f"   Related application number listed on the 2025 one-page CV: "
            f"{patent['application_number']}."
        )
    if patent.get("note"):
        lines.append(f"   {patent['note']}")
    return "\n".join(lines)


def education_line(item: dict) -> str:
    line = f"- **{item['period']}.** {item['degree']}, {item['org']}. {item['detail']}"
    if item.get("dissertation"):
        line += f' Dissertation: "{item["dissertation"]}."'
    return line


def talk_line(item: dict) -> str:
    kind = item.get("kind")
    prefix = f"**{item['period']}.** " if item.get("period") else ""
    label = f"{kind}: " if kind else ""
    return f"- {prefix}{label}{item['title']}. {item['event']}."


def quick_links(profile: dict) -> str:
    contact = profile["contact"]
    return (
        f"[Full Academic CV](CV.md) · "
        f"[Blog]({contact['blog']}) · "
        f"[ORCID]({contact['orcid_url']}) · "
        f"[Email](mailto:{contact['email']}) · "
        f"[X ({contact['x_handle']})]({contact['x_url']}) · "
        f"WeChat: [{contact['wechat']}]({contact['wechat_qr_url']}) · "
        f"QQ: [{contact['qq']}]({contact['qq_qr_url']})"
    )


def render_readme(profile: dict) -> str:
    person = profile["person"]
    motto = profile["motto"]
    grant = profile["grants"][0]
    pubs = {pub["id"]: pub for pub in profile["publications"]}
    ccs = pubs["ccs-2026"]
    nc2026 = pubs["natcomm-2026"]
    nc2024 = pubs["natcomm-2024"]
    utility = next(p for p in profile["patents"] if p["status"] == "granted")
    invention = next(p for p in profile["patents"] if p["status"] == "pending")
    return f"""<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/poster-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/poster-light.svg">
  <img alt="{person['name']} — academic header" src="assets/poster-light.svg" width="100%">
</picture>

# {person['name']}

**{person['title']}** · Peking University

{quick_links(profile)}

## About / Research

Boya Postdoctoral Fellow at the College of Chemistry and Molecular Engineering, Peking University. Ph.D. in Physical Chemistry (Biophysical Chemistry; advisor Prof. Chun Tang).
Research: photo-cross-linking MS, alkyl diazirine probes, and biomolecular phase separation and dynamics. PI of [NSFC Grant {grant['number']}](CV.md).

## Selected Highlights

- [*CCS Chemistry*]({ccs['preprint']['url']}) (Submitted / Under Review) — [{ccs['title']}]({ccs['preprint']['url']}). [bioRxiv / openRxiv Preprint]({ccs['preprint']['url']})
- [*Nature Communications* 17, 6558 (2026)]({nc2026['url']}) — [{nc2026['title']}]({nc2026['url']})
- [*Nature Communications* 15, 6060 (2024)]({nc2024['url']}) — [{nc2024['title']}]({nc2024['url']})
- Patents: Granted Utility Model (`{utility['number']}`) · Invention Patent Pending (`{invention['number']}`)
- → Full publication list, patents, education, talks, and honors: **[Read Full Academic CV](CV.md)**

## Beyond the Lab

- Automated lab hardware and Tanglab instrumentation, plus indie tools such as [{person['github']}/cosplay-agent]({profile['links']['cosplay_agent']}).
- Pathfinder 2e worldbuilding and Foundry VTT game mastering; notes and side projects live on the [blog]({profile['contact']['blog']}).
- Strategy games, cycling, and photography, with a lasting interest in visual design and illustration.

> *{motto['text']}*  
> — {motto['source']}

Generated from [`data/profile.yml`](data/profile.yml). Refresh with `python3 scripts/render.py`. See [`UPDATE.md`](UPDATE.md).
"""


def render_cv(profile: dict) -> str:
    person = profile["person"]
    contact = profile["contact"]
    pubs = "\n\n".join(
        publication_line(pub, i) for i, pub in enumerate(profile["publications"], 1)
    )
    patents = "\n\n".join(
        patent_line(patent, i) for i, patent in enumerate(profile["patents"], 1)
    )
    appointments = "\n".join(
        f"- **{item['period']}.** {item['role']}, {item['org']}. {item['detail'].rstrip('.')}."
        for item in profile["appointments"]
    )
    education = "\n".join(education_line(item) for item in profile["education"])
    grants = "\n".join(
        (
            f"- **{item['period']}.** {item['role']}, {item['agency']} "
            f"{item['number']}. *{item['title']}*. {item['amount']}. Status: {item['status']}."
        )
        for item in profile["grants"]
    )
    talks = "\n".join(talk_line(item) for item in profile["talks"])
    awards = "\n".join(
        f"- **{item['year']}.** {item['title']}" for item in profile["awards_full"]
    )
    teaching = "\n".join(
        f"- **{item['period']}.** {item['course']}. {item['detail']}."
        for item in profile["teaching"]
    )
    focus = "\n".join(
        f"- **{item['title']}.** {item['detail']}" for item in profile["research"]["focus"]
    )
    practice = "\n".join(f"- {item}" for item in profile["research"]["practice"])
    return f"""[← Back to Profile Overview](README.md)

# {person['name']}

{person['title']}  
{person['degree_official']}  
Research focus: {person['research_focus']}  
{person['affiliation']}  
{person['location']}

Email: [{contact['email']}](mailto:{contact['email']})  
ORCID: [{contact['orcid']}]({contact['orcid_url']})  
Blog: [{contact['blog']}]({contact['blog']})  
X (Twitter): [{contact['x_handle']}]({contact['x_url']})  
WeChat: [{contact['wechat']}]({contact['wechat_qr_url']})  
QQ: [{contact['qq']}]({contact['qq_qr_url']})  
GitHub: [{person['github_url']}]({person['github_url']})

Last updated: {profile['last_updated']}

## Research Summary

{person['summary']}

{focus}

### Laboratory practice

{practice}

## Appointments

{appointments}

## Education

{education}

## Research Funding

{grants}

## Publications and Preprints

{pubs}

## Patents

{patents}

## Academic Talks and Posters

{talks}

## Teaching

{teaching}

## Honors and Awards

{awards}

## Beyond the Lab

- **Laboratory instrumentation and Tanglab operations.** Supports lab instruments and operations, and has built automated photoreaction hardware with microcontroller control, 3D-printed parts, custom light sources, and remote imaging.
- **AI agentic workflows and indie tooling.** Builds AI, Feishu, and WeChat bots and agentic tools, including [{profile['person']['github']}/cosplay-agent]({profile['links']['cosplay_agent']}).
- **Pathfinder 2e, TRPG worldbuilding, and Foundry VTT.** Hosts a Foundry VTT server, has been a Foundry VTT game master since 2019, and plays Pathfinder 2e. Notes live on the [blog]({profile['contact']['blog']}).
- **Strategy games, cycling, and photography.** Enjoys strategy games, cycling, and photography outside the laboratory.
- **Visual design and illustration.** Keeps a working interest in visual design, illustration, and personal-site craft.

*{profile['motto']['text']}* — {profile['motto']['source']}

[← Back to Profile Overview](README.md)
"""


def poster_svg(profile: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    person = profile["person"]
    motto = profile["motto"]
    width, height = 1200, 280

    def t(x, y, text, size, fill, family, weight="400", anchor="start", italic=False, spacing=None):
        style = [
            f'x="{x}"',
            f'y="{y}"',
            f'fill="{fill}"',
            f'font-size="{size}"',
            f'font-family="{family}"',
            f'font-weight="{weight}"',
            f'text-anchor="{anchor}"',
        ]
        if italic:
            style.append('font-style="italic"')
        if spacing is not None:
            style.append(f'letter-spacing="{spacing}"')
        return f'<text {" ".join(style)}>{xml(text)}</text>'

    serif = "Noto Serif, Liberation Serif, Times New Roman, Times, serif"
    sans = "Inter, Noto Sans, Liberation Sans, Arial, Helvetica, sans-serif"

    sticks = [
        (868, 28), (886, 48), (904, 22), (922, 70), (940, 36),
        (958, 58), (976, 18), (994, 44), (1012, 76), (1030, 26),
        (1048, 54), (1066, 32), (1084, 66), (1102, 24), (1120, 40),
    ]
    stick_svg = []
    baseline = 222
    for x, h in sticks:
        stick_svg.append(
            f'<line x1="{x}" y1="{baseline}" x2="{x}" y2="{baseline - h}" '
            f'stroke="{theme["motif"]}" stroke-width="3" stroke-linecap="round"/>'
        )

    svg = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">{xml(person["name"])} academic header</title>
  <desc id="desc">{xml(person["title"])} at Peking University. Physical Chemistry, biophysical chemistry, photo-cross-linking mass spectrometry.</desc>
  <rect width="{width}" height="{height}" fill="{theme["bg"]}"/>
  <rect x="16" y="16" width="1168" height="248" rx="16" fill="{theme["panel"]}" stroke="{theme["rule"]}" stroke-width="1.5"/>
  <rect x="16" y="16" width="10" height="248" rx="4" fill="{theme["rail"]}"/>

  {t(52, 52, "PEKING UNIVERSITY", 12, theme["vermilion"], sans, "700", spacing="1.8")}
  {t(52, 112, person["name"], 46, theme["crimson"], serif, "700")}
  {t(52, 148, person["title"] + "  ·  Peking University", 18, theme["ink"], sans, "600")}
  {t(52, 176, "Physical Chemistry (Biophysical Chemistry)  ·  Photo-Cross-Linking MS", 15, theme["muted"], sans, "500")}
  {t(52, 226, motto["text"], 15, theme["crimson"], serif, "400", italic=True)}
  {t(52, 248, motto["source"], 12, theme["muted"], sans, "400")}

  <g>
    <path d="M848 78 C 878 42, 908 114, 938 78 S 998 42, 1028 78 S 1088 114, 1118 78" fill="none" stroke="{theme["vermilion"]}" stroke-width="2.2"/>
    <path d="M848 92 C 878 62, 908 122, 938 92 S 998 62, 1028 92 S 1088 122, 1118 92" fill="none" stroke="{theme["motif_fade"]}" stroke-width="1.4"/>
    <circle cx="848" cy="78" r="5" fill="{theme["vermilion"]}"/>
    <line x1="848" y1="222" x2="1140" y2="222" stroke="{theme["rule"]}" stroke-width="1.4"/>
    {''.join(stick_svg)}
    {t(1140, 244, "m/z", 12, theme["muted"], sans, "600", "end")}
  </g>
</svg>
"""
    return svg



def assert_clean(text: str, label: str) -> None:
    lowered = text.lower()
    for snippet in FORBIDDEN_SNIPPETS:
        if snippet.lower() == "accepted":
            if "accepted" in lowered:
                raise SystemExit(f"{label} must not mark manuscripts as accepted")
            continue
        if snippet.lower() in lowered:
            raise SystemExit(f"{label} contains forbidden snippet: {snippet}")
    for char in text:
        if "\u4e00" <= char <= "\u9fff":
            raise SystemExit(f"{label} contains a Chinese character: {char}")


def write_if_changed(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.write_text(content, encoding="utf-8")


def main() -> int:
    profile = load_profile()
    readme = render_readme(profile)
    cv = render_cv(profile)
    light = poster_svg(profile, "light")
    dark = poster_svg(profile, "dark")

    assert_clean(readme, "README.md")
    assert_clean(cv, "CV.md")
    assert_clean(light, "poster-light.svg")
    assert_clean(dark, "poster-dark.svg")

    write_if_changed(README_PATH, readme)
    write_if_changed(CV_PATH, cv)
    write_if_changed(POSTER_LIGHT, light)
    write_if_changed(POSTER_DARK, dark)
    print("Rendered README.md, CV.md, assets/poster-light.svg, assets/poster-dark.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
