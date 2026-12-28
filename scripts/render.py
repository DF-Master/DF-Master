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
    lines = [
        f"{index}. {authors}. {pub['title']}. *{citation}*.",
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


def render_readme(profile: dict) -> str:
    person = profile["person"]
    contact = profile["contact"]
    motto = profile["motto"]
    pubs = "\n\n".join(
        publication_line(pub, i) for i, pub in enumerate(profile["publications"], 1)
    )
    patents = "\n\n".join(
        patent_line(patent, i) for i, patent in enumerate(profile["patents"], 1)
    )
    focus = "\n".join(
        f"- **{item['title']}.** {item['detail']}" for item in profile["research"]["focus"]
    )
    practice = "\n".join(f"- {item}" for item in profile["research"]["practice"])
    education = "\n".join(education_line(item) for item in profile["education"])
    appointments = "\n".join(
        f"- **{item['period']}.** {item['role']}, {item['org']}. {item['detail']}"
        for item in profile["appointments"]
    )
    awards = "\n".join(
        f"- **{item['year']}.** {item['title']}" for item in profile["awards_selected"]
    )
    talks = "\n".join(talk_line(item) for item in profile["talks"][:3])
    quests = "\n".join(
        f"- **{item['title']}.** {item['detail']}" for item in profile["side_quests"]
    )
    grant = profile["grants"][0]
    dissertation = profile["education"][0]["dissertation"]
    return f"""<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/poster-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/poster-light.svg">
  <img alt="{person['name']} — academic poster" src="assets/poster-light.svg" width="100%">
</picture>

# {person['name']}

**{person['title']}** · {person['degree_official']}  
Research focus: {person['research_focus']}  
{person['affiliation']} · {person['location']}

{person['tagline']}

[Academic CV](CV.md) · [Blog]({contact['blog']}) · [ORCID]({contact['orcid_url']}) · [GitHub]({person['github_url']})

Last updated: {profile['last_updated']}

## Contact

| Channel | Detail |
|---|---|
| Email | [{contact['email']}](mailto:{contact['email']}) |
| ORCID | [{contact['orcid']}]({contact['orcid_url']}) |
| Blog | [{contact['blog']}]({contact['blog']}) |
| X (Twitter) | [{contact['x_handle']}]({contact['x_url']}) |
| WeChat | `{contact['wechat']}` |
| QQ | `{contact['qq']}` |
| Affiliation | {person['location']} |

## Research Focus

{profile['research']['headline']}.

{focus}

{profile['research']['notes'][0]} {profile['research']['notes'][1]}

Doctoral dissertation: *{dissertation}*.

**Current grant.** {grant['role']}, {grant['agency']} {grant['number']}: *{grant['title']}* ({grant['period']}; {grant['amount']}; {grant['status']}).

### Laboratory practice

{practice}

## Selected Publications & Preprints

{pubs}

## Patents

{patents}

## Education & Appointments

### Appointments

{appointments}

### Education

{education}

### Selected talks

{talks}

### Selected honors

{awards}

A fuller academic record, including teaching and the complete honor list, is in the [standalone CV](CV.md).

## Beyond the Lab / Side Quests

{quests}

Public tooling note: [{person['github']}/cosplay-agent]({profile['links']['cosplay_agent']}).

> *{motto['text']}*  
> — {motto['source']}

---

This page is generated from [`data/profile.yml`](data/profile.yml) by [`scripts/render.py`](scripts/render.py). See [`UPDATE.md`](UPDATE.md) for the one-command refresh workflow.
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
    return f"""# {person['name']}

{person['title']}  
{person['degree_official']}  
Research focus: {person['research_focus']}  
{person['affiliation']}  
{person['location']}

Email: {contact['email']}  
ORCID: [{contact['orcid']}]({contact['orcid_url']})  
Blog: [{contact['blog']}]({contact['blog']})  
X (Twitter): [{contact['x_handle']}]({contact['x_url']})  
WeChat: {contact['wechat']}  
QQ: {contact['qq']}  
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

{chr(10).join(f"- **{item['title']}.** {item['detail']}" for item in profile['side_quests'])}

*{profile['motto']['text']}* — {profile['motto']['source']}
"""


def poster_svg(profile: dict, theme_name: str) -> str:
    theme = THEMES[theme_name]
    person = profile["person"]
    contact = profile["contact"]
    motto = profile["motto"]
    width, height = 1200, 680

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

    chips = [
        (56, "Photo-cross-linking MS", 214),
        (286, "Alkyl diazirine probes", 214),
        (516, "Phase separation & dynamics", 248),
    ]
    chip_svg = []
    for x, label, w in chips:
        chip_svg.append(
            f'<rect x="{x}" y="418" width="{w}" height="36" rx="18" fill="{theme["chip_bg"]}"/>'
        )
        chip_svg.append(
            t(x + w / 2, 442, label, 14, theme["chip_ink"], sans, "600", "middle")
        )

    degree_line = f"{person['degree_short']}  ·  {person['research_focus']}"

    return f'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title desc">
  <title id="title">{xml(person["name"])} academic poster</title>
  <desc id="desc">{xml(person["title"])} at {xml(person["affiliation"])}. {xml(person["tagline"])}</desc>
  <rect width="{width}" height="{height}" fill="{theme["bg"]}"/>
  <rect x="18" y="18" width="1164" height="644" rx="18" fill="{theme["panel"]}" stroke="{theme["rule"]}" stroke-width="1.5"/>
  <rect x="18" y="18" width="10" height="644" rx="4" fill="{theme["rail"]}"/>

  <g opacity="0.95">
    <circle cx="980" cy="248" r="118" fill="none" stroke="{theme["motif_fade"]}" stroke-width="1.2"/>
    <circle cx="980" cy="248" r="78" fill="none" stroke="{theme["motif"]}" stroke-width="1.4" opacity="0.55"/>
    <polygon points="980,176 1042,212 1042,284 980,320 918,284 918,212" fill="none" stroke="{theme["motif"]}" stroke-width="1.6"/>
    <polygon points="980,206 1016,227 1016,269 980,290 944,269 944,227" fill="none" stroke="{theme["motif_soft"]}" stroke-width="1.4"/>
    <line x1="980" y1="176" x2="980" y2="130" stroke="{theme["motif"]}" stroke-width="1.4"/>
    <line x1="1042" y1="284" x2="1090" y2="312" stroke="{theme["motif"]}" stroke-width="1.4"/>
    <line x1="918" y1="284" x2="870" y2="312" stroke="{theme["motif"]}" stroke-width="1.4"/>
    <circle cx="980" cy="130" r="7" fill="{theme["vermilion"]}"/>
    <circle cx="1090" cy="312" r="6" fill="{theme["motif"]}"/>
    <circle cx="870" cy="312" r="6" fill="{theme["motif"]}"/>
    <circle cx="980" cy="248" r="8" fill="{theme["crimson"]}"/>
    <path d="M944 227 L980 206 L1016 227" fill="none" stroke="{theme["vermilion"]}" stroke-width="2.2"/>
    <text x="968" y="214" fill="{theme["motif"]}" font-family="{sans}" font-size="11" font-weight="700">N</text>
    <text x="1004" y="214" fill="{theme["motif"]}" font-family="{sans}" font-size="11" font-weight="700">N</text>
    <circle cx="812" cy="168" r="3.5" fill="{theme["motif_fade"]}"/>
    <circle cx="836" cy="148" r="3.5" fill="{theme["motif_fade"]}"/>
    <circle cx="860" cy="168" r="3.5" fill="{theme["motif_fade"]}"/>
    <circle cx="836" cy="188" r="3.5" fill="{theme["motif_fade"]}"/>
    <line x1="812" y1="168" x2="836" y2="148" stroke="{theme["motif_fade"]}" stroke-width="1"/>
    <line x1="836" y1="148" x2="860" y2="168" stroke="{theme["motif_fade"]}" stroke-width="1"/>
    <line x1="860" y1="168" x2="836" y2="188" stroke="{theme["motif_fade"]}" stroke-width="1"/>
    <line x1="836" y1="188" x2="812" y2="168" stroke="{theme["motif_fade"]}" stroke-width="1"/>
    <circle cx="1108" cy="188" r="3.5" fill="{theme["motif_fade"]}"/>
    <circle cx="1132" cy="168" r="3.5" fill="{theme["motif_fade"]}"/>
    <circle cx="1156" cy="188" r="3.5" fill="{theme["motif_fade"]}"/>
    <circle cx="1132" cy="208" r="3.5" fill="{theme["motif_fade"]}"/>
    <line x1="1108" y1="188" x2="1132" y2="168" stroke="{theme["motif_fade"]}" stroke-width="1"/>
    <line x1="1132" y1="168" x2="1156" y2="188" stroke="{theme["motif_fade"]}" stroke-width="1"/>
    <line x1="1156" y1="188" x2="1132" y2="208" stroke="{theme["motif_fade"]}" stroke-width="1"/>
    <line x1="1132" y1="208" x2="1108" y2="188" stroke="{theme["motif_fade"]}" stroke-width="1"/>
  </g>

  {t(56, 68, "PEKING UNIVERSITY  ·  ACADEMIC CARD", 13, theme["vermilion"], sans, "700", spacing="1.6")}
  {t(1144, 68, contact["blog"].replace("https://", ""), 13, theme["muted"], sans, "500", "end")}

  {t(56, 148, person["name"], 58, theme["crimson"], serif, "700")}
  {t(56, 188, person["title"], 22, theme["ink"], sans, "600")}
  {t(56, 218, degree_line, 18, theme["muted"], sans, "500")}
  {t(56, 246, person["affiliation"], 16, theme["ink"], sans, "400")}
  {t(56, 270, person["location"], 16, theme["muted"], sans, "400")}

  <line x1="56" y1="298" x2="760" y2="298" stroke="{theme["rule"]}" stroke-width="1.2"/>

  {t(56, 332, "Research", 13, theme["vermilion"], sans, "700", spacing="1.4")}
  {t(56, 362, "Photo-cross-linking chemistry for biomolecular structure,", 18, theme["ink"], serif, "400", italic=True)}
  {t(56, 386, "dynamics, and phase behavior.", 18, theme["ink"], serif, "400", italic=True)}

  {''.join(chip_svg)}

  {t(812, 418, "Selected outputs", 13, theme["vermilion"], sans, "700", spacing="1.2")}
  {t(812, 444, "Nat. Commun. 2026, 17, 6558", 15, theme["ink"], sans, "500")}
  {t(812, 466, "Nat. Commun. 2024, 15, 6060", 15, theme["ink"], sans, "500")}
  {t(812, 488, "CCS Chemistry  ·  under review", 15, theme["ink"], sans, "500")}
  {t(812, 510, "openRxiv / bioRxiv preprint", 14, theme["muted"], sans, "400")}

  <rect x="18" y="548" width="1164" height="114" fill="{theme["footer"]}"/>
  <rect x="18" y="548" width="10" height="114" fill="{theme["rail"]}"/>
  <line x1="28" y1="548" x2="1182" y2="548" stroke="{theme["rule"]}" stroke-width="1.2"/>

  {t(56, 584, contact["email"], 15, theme["ink"], sans, "500")}
  {t(56, 610, "ORCID  " + contact["orcid"], 14, theme["muted"], sans, "400")}
  {t(430, 584, "X  " + contact["x_handle"], 15, theme["ink"], sans, "500")}
  {t(430, 610, "WeChat  " + contact["wechat"] + "   ·   QQ  " + contact["qq"], 14, theme["muted"], sans, "400")}
  {t(1144, 584, motto["text"], 15, theme["crimson"], serif, "400", "end", italic=True)}
  {t(1144, 610, motto["source"], 13, theme["muted"], sans, "400", "end")}
  {t(56, 640, "Updated " + str(profile["last_updated"]), 12, theme["muted"], sans, "400")}
</svg>
'''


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
