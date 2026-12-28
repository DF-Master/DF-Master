#!/usr/bin/env python3
"""Render README.md and CV.md from data/profile.yml.

The generator uses only the Python standard library. Re-running it is
idempotent: the same profile data always produces the same Markdown files.

Usage:
    python3 scripts/render.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import quote

LATIN_PHRASES = ("in situ", "in vivo", "in vitro", "et al.", "E. coli")

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "profile.yml"
README_PATH = ROOT / "README.md"
CV_PATH = ROOT / "CV.md"

FORBIDDEN_SNIPPETS = (
    "18858189621",
    "1998",
    "278/300,000",
    "Gaokao",
    "pku-ccme-alumni-association",
    "沈杨翊",
    "accepted",
    "Published in CCS",
    "<svg",
    "<picture",
    "Every channel above",
    "Facts live in",
)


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


def italicize_latin(text: str) -> str:
    for phrase in LATIN_PHRASES:
        text = re.sub(rf"(?<!\*){re.escape(phrase)}(?!\*)", f"*{phrase}*", text)
    return text


def format_citation(pub: dict) -> str:
    venue = pub["venue"]
    citation = pub.get("citation") or venue
    if citation.startswith(venue):
        rest = citation[len(venue):].lstrip(" ,")
        return f"*{venue}*" + (f", {rest}" if rest else "")
    return italicize_latin(citation)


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


def publication_link(pub: dict) -> str:
    return pub.get("url") or (pub.get("preprint") or {}).get("url") or ""


def publication_line(pub: dict, index: int) -> str:
    authors = author_markdown(pub["authors"])
    link = publication_link(pub)
    title = f"[{pub['title']}]({link})" if link else pub["title"]
    lines = [
        f"{index}. {authors}. {title}. {format_citation(pub)}.",
        f"   **{pub['status_label']}.** {pub['role']}." if pub.get("role") else f"   **{pub['status_label']}.**",
    ]
    if pub.get("date") and pub.get("status") == "published":
        lines.append(f"   Published {pub['date']}.")
    if pub.get("highlight"):
        lines.append(f"   {italicize_latin(pub['highlight'])}")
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


def shields_text(text: str) -> str:
    return quote(text.replace("-", "--").replace("_", "__"), safe="")


def badge_src(label: str, color: str, logo: str = "", message: str = "") -> str:
    logo_query = f"&logo={quote(logo)}&logoColor=white" if logo else ""
    if message:
        path = f"{shields_text(label)}-{shields_text(message)}-{color}"
    else:
        path = f"{shields_text(label)}-{color}"
    return f"https://img.shields.io/badge/{path}?style=flat-square{logo_query}"


def badge(label: str, color: str, href: str, logo: str = "", message: str = "") -> str:
    return f'<a href="{href}"><img alt="{label}" src="{badge_src(label, color, logo, message)}" /></a>'


def contact_badges(profile: dict) -> str:
    contact = profile["contact"]
    badges = [
        badge("Full CV", "e5554e", "CV.md", "readthedocs"),
        badge("Blog", "2B2D42", contact["blog"], "rss"),
        badge("ORCID", "2B2D42", contact["orcid_url"], "orcid"),
        badge("X", "2B2D42", contact["x_url"], "x"),
        badge("WeChat", "2B2D42", contact["wechat_qr_url"], "wechat"),
        badge("QQ", "2B2D42", contact["qq_qr_url"], "qq"),
        f'<img alt="Email" src="{badge_src("Email", "2B2D42", "gmail", contact["email"])}" />',
    ]
    return "\n".join(badges)


def render_readme(profile: dict) -> str:
    person = profile["person"]
    motto = profile["motto"]
    pubs = {pub["id"]: pub for pub in profile["publications"]}
    ccs = pubs["ccs-2026"]
    nc2026 = pubs["natcomm-2026"]
    nc2024 = pubs["natcomm-2024"]
    utility = next(p for p in profile["patents"] if p["status"] == "granted")
    invention = next(p for p in profile["patents"] if p["status"] == "pending")
    images = profile["images"]
    links = profile["links"]
    contact = profile["contact"]
    return f"""<img align="left" src="{images['portrait']}" width="150" alt="{person['name']}" />

<h3>{person['name']} &nbsp;<sub>{person['title']} · Peking University · <a href="{links['tanglab']}">Tang Lab</a></sub></h3>
<p><strong>Biophysical Chemistry</strong> · <strong>Biomedical Engineering</strong></p>
<p>
{contact_badges(profile)}
</p>
<p><sub><em>"{motto['text']}." — Yan Shu, Huan Xi Sha</em></sub></p>

<br clear="left" />

## Research & Highlights

**Photo-Cross-Linking Chemistry** for biomolecular *structure*, *dynamics*, and *phase behavior*.

| Work | Detail |
|---|---|
| *Nature Communications* (2026 · **FIRST AUTHOR**) | sFFP + Dual-End Cleavable Photocrosslinker BDG ([DOI]({nc2026['url']})) |
| *Nature Communications* (2024 · **FIRST AUTHOR**) | Alkyl Diazirine Photolysis via Diazo Intermediates ([DOI]({nc2024['url']})) |
| *CCS Chemistry* (**UNDER REVIEW**) | Gas-Phase Cascade Rearrangement Self-Reporting XL-MS ([bioRxiv]({ccs['preprint']['url']})) |
| Patents & Honors | Granted Patent `{utility['number']}` · Invention Application `{invention['number']}` · National Scholarship · CChO National Gold Medalist |

## Beyond the Lab

| Area | Links |
|---|---|
| 🛠️ **Lab Hardware & Ops** | Automated Photoreaction Setups · [Tang Lab]({links['tanglab']}) · [Server Notes]({links['server_notes']}) |
| 🤖 **AI Agents & Bots** | [cosplay-agent]({links['cosplay_agent']}) · [Bot Build Log]({links['bot_log']}) |
| 🎲 **TRPG & Homebrew** | [Foundry VTT]({links['fvtt']}) GM Since 2019 · [Pathfinder 2e Converters]({links['trpg']}) |
| 🚴 **Off-Duty** | [Cycling]({links['cycling']}) · [Strategy Games]({links['games']}) · [Photography]({links['photography']}) · [Blog]({contact['blog']}) |

<table border="0" width="100%">
  <tr>
    <td align="center" width="50%">
      <a href="{links['cncp_2026']}"><img src="{images['talk']}" width="100%" alt="CNCP-2026 Oral Talk" /></a>
      <br /><sub><a href="{links['cncp_2026']}">CNCP-2026 Oral Talk, ICT CAS</a></sub>
    </td>
    <td align="center" width="50%">
      <a href="{links['cycling']}"><img src="{images['cycling']}" width="100%" alt="Cycling to the Great Wall" /></a>
      <br /><sub><a href="{links['cycling']}">Cycling to the Great Wall</a></sub>
    </td>
  </tr>
</table>
"""


def person_blog_label(profile: dict) -> str:
    return profile["contact"]["blog"].replace("https://", "")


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
            f"- **{item['period']}.** {item['role']}, {item['agency']}, "
            f"NSFC Grant {item['number']}. "
            f"*{item['title']}*. {item['amount']}. Status: {item['status']}."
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
    practice = "\n".join(f"- {italicize_latin(item)}" for item in profile["research"]["practice"])
    return f"""[← Back to Overview](README.md)

# {person['name']}

{person['title']}  
{person['degree_official']}  
Research focus: {person['research_focus']}  
{person['affiliation']}  
{person['location']}

Email: `{contact['email']}`  
ORCID: [{contact['orcid']}]({contact['orcid_url']})  
Blog: [{contact['blog']}]({contact['blog']})  
X: [{contact['x_handle']}]({contact['x_url']})  
WeChat: [{contact['wechat']}]({contact['wechat_qr_url']})  
QQ: [{contact['qq']}]({contact['qq_qr_url']})  
GitHub: [{person['github_url']}]({person['github_url']})

## Appointments

{appointments}

## Education

{education}

## Research Funding

{grants}

## Publications & Preprints

{pubs}

## Patents

{patents}

## Selected Presentations

{talks}

## Teaching

{teaching}

## Honors & Awards

{awards}

## Laboratory Instrumentation & Technical Skills

{practice}

## Beyond the Lab

- **Laboratory instrumentation and Tanglab operations.** Supports lab instruments and operations, and has built automated photoreaction hardware. [Tang Lab]({profile['links']['tanglab']}) · [server notes]({profile['links']['server_notes']}).
- **AI agentic workflows and indie tooling.** Builds AI, Feishu, and WeChat bots and agentic tools, including [{person['github']}/cosplay-agent]({profile['links']['cosplay_agent']}) and a [bot build log]({profile['links']['bot_log']}).
- **Pathfinder 2e, TRPG worldbuilding, and Foundry VTT.** [Foundry VTT]({profile['links']['fvtt']}) game master since 2019. [TRPG notes]({profile['links']['trpg']}).
- **Strategy games, cycling, and photography.** [Cycling]({profile['links']['cycling']}), [strategy games]({profile['links']['games']}), and [photography]({profile['links']['photography']}).
- **Visual design and illustration.** Keeps a working interest in visual design, illustration, and personal-site craft on the [blog]({contact['blog']}).

*{profile['motto']['text']}* — Yan Shu, *Huan Xi Sha*
"""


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
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return
    path.write_text(content, encoding="utf-8")


def validate(profile: dict, readme: str, cv: str) -> None:
    assert_clean(readme, "README.md")
    assert_clean(cv, "CV.md")

    hero = readme.split('<br clear="left" />', 1)[0]
    if "<table" in hero.lower():
        raise SystemExit("README hero must stay table-free")
    motto_line = f'<sub><em>"{profile["motto"]["text"]}." — Yan Shu, Huan Xi Sha</em></sub>'
    if motto_line not in hero:
        raise SystemExit("README hero must include the motto under the badge row")
    if readme.count(profile["motto"]["text"]) != 1:
        raise SystemExit("README must show the motto only once")
    if "mailto:" in readme or "mailto:" in cv:
        raise SystemExit("Email must not use a mailto link")
    email_badge = "https://img.shields.io/badge/Email-jiangyida%40pku.edu.cn-2B2D42?style=flat-square&logo=gmail&logoColor=white"
    if email_badge not in readme:
        raise SystemExit("README must show the email address on a non-mailto badge")
    if f'<a href="mailto:' in readme:
        raise SystemExit("README email badge must not be wrapped in a mailto link")
    if f"`{profile['contact']['email']}`" not in cv:
        raise SystemExit("CV must show the email address in plain text")
    if "UNDER REVIEW" not in readme or "UNDER REVIEW" not in cv:
        raise SystemExit("CCS Chemistry must stay UNDER REVIEW")
    if "PATENT PENDING" in readme:
        raise SystemExit("README Patents & Honors row must not use the PATENT PENDING tag")
    if "Invention Application `202510759188.6`" not in readme:
        raise SystemExit("README must list invention application 202510759188.6")
    if "PATENT PENDING" not in cv:
        raise SystemExit("CV must keep patent 202510759188.6 as PATENT PENDING")
    if "[Full CV →](CV.md)" in readme:
        raise SystemExit("README must not repeat the Full CV link below the hero")
    if "Under Substantive Examination" not in cv:
        raise SystemExit("CV must keep patent 202510759188.6 Under Substantive Examination")
    if "<strong>Biophysical Chemistry</strong> · <strong>Biomedical Engineering</strong>" not in readme:
        raise SystemExit("README hero must show the discipline keywords")
    if "**Photo-Cross-Linking Chemistry** for biomolecular *structure*, *dynamics*, and *phase behavior*." not in readme:
        raise SystemExit("README research lead-in must use the styled chemistry line")
    if "photocleavable" in readme or "photocleavable" in cv:
        raise SystemExit("Use photo-cleavable rather than photocleavable")
    if "*in situ*" not in cv:
        raise SystemExit("CV must italicize in situ")
    if "*Nature Communications*" not in cv or "*CCS Chemistry*" not in cv:
        raise SystemExit("CV must italicize journal names")
    if "25 min" in readme.lower() or "25-minute" in readme.lower():
        raise SystemExit("CNCP-2026 must not include talk duration")
    for key in ("portrait", "talk", "cycling"):
        image_path = ROOT / profile["images"][key]
        if not image_path.is_file():
            raise SystemExit(f"Missing image: {image_path}")


def main() -> int:
    check_only = "--check" in sys.argv[1:]
    profile = load_profile()
    readme = render_readme(profile)
    cv = render_cv(profile)
    validate(profile, readme, cv)

    if check_only:
        mismatches = []
        if not README_PATH.exists() or README_PATH.read_text(encoding="utf-8") != readme:
            mismatches.append("README.md")
        if not CV_PATH.exists() or CV_PATH.read_text(encoding="utf-8") != cv:
            mismatches.append("CV.md")
        if mismatches:
            raise SystemExit("Generated output is stale: " + ", ".join(mismatches))
        print("Check passed: README.md and CV.md match data/profile.yml")
        return 0

    write_if_changed(README_PATH, readme)
    write_if_changed(CV_PATH, cv)
    print("Rendered README.md and CV.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
