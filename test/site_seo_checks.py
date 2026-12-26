#!/usr/bin/env python3
"""Regression checks for search indexing and actual italic markup after a Jekyll build."""

from datetime import date
from html.parser import HTMLParser
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

SITE = Path("_site")
PUBLIC_ROUTES = (
    "/", "/ko/",
    "/publications/", "/ko/publications/",
    "/books/", "/ko/books/", "/ko/books/alchemia/",
    "/media/", "/ko/media/",
    "/media/history-of-science/", "/ko/media/history-of-science/",
    "/teaching/", "/ko/teaching/",
)


class HeadReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = []
        self.links = []
        self.structured = []
        self.ldjson = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            self.meta.append(attrs)
        if tag == "link":
            self.links.append(attrs)
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.ldjson = True

    def handle_endtag(self, tag):
        if tag == "script":
            self.ldjson = False

    def handle_data(self, data):
        if self.ldjson:
            self.structured.append(data)


def fail_unless(condition, message):
    if not condition:
        raise AssertionError(message)


def route_file(route):
    return SITE / route.strip("/") / "index.html"


def parsed(route):
    source = route_file(route)
    fail_unless(source.exists(), f"Missing published route: {route}")
    html = source.read_text(encoding="utf-8")
    reader = HeadReader()
    reader.feed(html)
    return html, reader


for route in PUBLIC_ROUTES:
    html, meta = parsed(route)
    robots = [m.get("content") for m in meta.meta if m.get("name") == "robots"]
    fail_unless(robots == ["index,follow"], f"{route}: not marked index,follow: {robots}")
    descriptions = [m.get("content") for m in meta.meta if m.get("name") == "description"]
    fail_unless(len(descriptions) == 1 and len(descriptions[0]) > 20, f"{route}: description missing")
    expected_canonical = "https://jeongmochoi.github.io" + route
    fail_unless(any(a.get("rel") == "canonical" and a.get("href") == expected_canonical for a in meta.links),
                f"{route}: wrong canonical")
    print(f"PASS public: {route}")

# In every generated page header keep just the <h1>. Metadata descriptions
# still exist in <head> for search indexing and social previews.
for generated_html in SITE.rglob("*.html"):
    page_html = generated_html.read_text(encoding="utf-8")
    headings = re.findall(
        r'<header\s+class="post-header"[^>]*>(.*?)</header>',
        page_html, re.DOTALL | re.IGNORECASE,
    )
    for heading in headings:
        fail_unless("<h1" in heading,
                    f"{generated_html}: expected a visible page title")
        fail_unless("post-description" not in heading and 'class="desc"' not in heading,
                    f"{generated_html}: an unwanted generated subtitle remains")
print("PASS titles-only: no generated subtitle in any page header")

# Every YouTube video must display a valid publication date, not just new uploads.
# Check all YAML video records as well as every rendered card in both languages.
youtube_data = Path("_data/media.yml").read_text(encoding="utf-8")
youtube_section = youtube_data.split("youtube_groups:", 1)[1].split("public_items:", 1)[0]
general_items = re.split(r"(?m)^      - id: ", youtube_section)[1:]
for entry in general_items:
    item_name = entry.split("\n", 1)[0]
    match = re.search(r'date: "([0-9]{4}-[0-9]{2}-[0-9]{2})"', entry)
    fail_unless(match is not None, f"Missing YouTube publication date: {item_name}")
    date.fromisoformat(match.group(1))
for route in ("/media/", "/ko/media/", "/media/history-of-science/", "/ko/media/history-of-science/"):
    html, _ = parsed(route)
    history_archive = "history-of-science" in route
    if history_archive:
        cards = re.findall(r'<article class="media-history-row">(.*?)</article>', html, re.DOTALL)
    else:
        cards = re.findall(r'<article class="media-video-card">(.*?)</article>', html, re.DOTALL)
    date_tag = r'<time datetime="([0-9]{4}-[0-9]{2}-[0-9]{2})">\1</time>'
    fail_unless(bool(cards), f"{route}: no video cards rendered")
    for card in cards:
        match = re.search(date_tag, card)
        fail_unless(match is not None,
                    f"{route}: video card missing visible publication date")
        date.fromisoformat(match.group(1))
        if history_archive:
            date_pos = card.find('class="media-video-date media-history-row-date"')
            title_pos = card.find('class="media-video-title media-history-row-title"')
            fail_unless('class="media-history-row-body"' in card and
                        0 <= date_pos < title_pos,
                        f"{route}: date must be above the title, beside its video thumbnail")
print("PASS date consistency: all media video cards have publication dates")

# The main Media page frames exactly the nine horizontal feature thumbnails,
# not their surrounding cards (the history archive already frames each row).
for media_route in ("/media/", "/ko/media/"):
    media_html, _ = parsed(media_route)
    fail_unless(media_html.count('class="media-feature-visual-link"') == 9,
                f"{media_route}: expected one history, four broadcasts, four public thumbnails")
source_css = Path("assets/css/main.scss").read_text(encoding="utf-8")
feature_css = source_css.split(".media-feature-card {", 1)[1].split("}", 1)[0]
fail_unless("border-top: 1px solid var(--global-divider-color);" in feature_css and
            "border: 1px solid var(--global-divider-color);" not in feature_css,
            "Horizontal feature cards must retain their original separator-only design")
fail_unless(".media-index .media-feature-visual-link {\n  box-sizing: border-box;\n  width: calc(100% + 2px);\n  border: 1px solid var(--global-divider-color);" in source_css,
            "Only horizontal feature thumbnails should have the 1px gray frame")
fail_unless(".media-index .media-feature-visual-link img {\n  aspect-ratio: 16 / 9;\n  height: auto;" in source_css,
            "Framed thumbnails must preserve the original 16:9 visible image")
fail_unless("background-color: rgba(0, 0, 0, 0.015);" in
            source_css.split(".media-index .media-feature-visual-link {", 1)[1].split("}", 1)[0],
            "Thumbnail backdrop must match video card so translucent border looks equally gray")
fail_unless('html[data-theme="dark"] .media-index .media-feature-visual-link {' in source_css,
            "Dark-theme thumbnail border backing must also match video-card background")
fail_unless("border: 1px solid var(--global-divider-color);" in source_css.split(".media-history-row {", 1)[1].split("}", 1)[0],
            "History archive full-row borders must remain unchanged")

# Exact visible section/group order matters. A generic history-of-science
# entry belongs first within the Unrealscience YouTube group, before the
# existing three-column videos. No latest-episode copy on the landing page.
history_ids = ("_WNy7BQ0gIw", "a_lwVYd8BP4", "ld0fBMB_IkM", "75FUhl4lr9A", "b-EpfOwah1k", "Yu9xxVJ9mzQ", "UEbUNupruYk", "HT9hr2nbPd8", "i2FWZdchl9M", "BXV8V1U24uk")
general_ids = ("tq9BirqS12c", "hPnVfGZk86U", "S0iTk9liUKQ", "AwHJryy_0vo",
               "1g6xOq3Hf2M", "AOaoELveR8s", "M7bTESbZi_U", "eg4plhiTFZU", "NKEJEBm4k10",
               "LrOIUwUxQfU", "4B9ke8WJ2s0", "qB2rp8cV6iw", "pINkx2I-bHU", "Ryubz9AwsHc", "2c0y2yyhF8c")
fail_unless(len(general_items) == len(general_ids), "Unexpected number of general YouTube videos")
for media_route, history_route in (
    ("/media/", "/media/history-of-science/"),
    ("/ko/media/", "/ko/media/history-of-science/"),
):
    media_html, _ = parsed(media_route)
    history_html, _ = parsed(history_route)
    ko = media_route.startswith("/ko/")
    section_names = ("YouTube 출연", "방송 및 다큐멘터리", "공개 강연 및 인터뷰") if ko else (
        "YouTube Appearances", "Broadcasts and Documentaries", "Public Talks and Interviews"
    )
    section_headings = re.findall(r'<h2 class="media-section-heading"[^>]*>(.*?)</h2>',
                                  media_html, re.DOTALL)
    fail_unless([name.strip() for name in section_headings] == list(section_names),
                f"{media_route}: wrong section order: {section_headings}")
    channel_pos = media_html.find('class="media-channel-banner"')
    youtube_pos = media_html.find(">" + section_names[0] + "</h2>")
    fail_unless(channel_pos >= 0 and youtube_pos > channel_pos,
                f"{media_route}: own YouTube channel must be at the top")

    group_titles = re.findall(r'<h3 class="media-video-group-title"[^>]*>(.*?)</h3>',
                              media_html, re.DOTALL)
    expected_groups = ("안될과학", "보다", "사이언스프렌즈", "이과학 저과학", "캐내네 스피치 · 혜윰달, 생각을 비추다", "제로에너지바") if ko else (
        "Unrealscience", "BODA", "Science Friends", "Science This, Science That", "KNN Speech · Hyeyumdal: Illuminating Thought", "Zero Energy Bar"
    )
    fail_unless([g.strip() for g in group_titles] == list(expected_groups),
                f"{media_route}: wrong YouTube group order: {group_titles}")
    preview = re.search(
        r'<div\s+class="media-feature-list media-history-feature"[^>]*>(.*?)</article>',
        media_html, re.DOTALL,
    )
    fail_unless(preview is not None, f"{media_route}: missing first history lecture feature")
    feature_html = preview.group(1)
    title = "과학사 시리즈" if ko else "History of Science Series"
    fail_unless(f'href="{history_route}"' in feature_html,
                f"{media_route}: archive link missing from featured lecture")
    fail_unless(f">{title}</a>" in feature_html,
                f"{media_route}: generic history lecture title missing")
    archive_text = "전체 강의 보기" if ko else "View all lectures"
    fail_unless(re.search(r'<a class="media-link-button"[^>]*>\s*' +
                          re.escape(archive_text) + r'\s*</a>', feature_html),
                f"{media_route}: archive link must have no numeric count")
    summary_text = ("안될과학에서 진행하는 과학사 연속 강의입니다." if ko else
                    "A continuing history-of-science lecture series with Unrealscience.")
    fail_unless(summary_text in feature_html and
                "전체 영상은 공개일 순서대로 정리했습니다." not in feature_html and
                "Browse all episodes in their publication order." not in feature_html,
                f"{media_route}: history series description must stay concise")
    fail_unless("최신 공개 영상" not in feature_html and "Latest video" not in feature_html and
                "Watch latest video" not in feature_html and "안될과학 | 과학사 강의" not in feature_html,
                f"{media_route}: latest-episode or redundant series title still visible")
    fail_unless(feature_html.count('class="media-feature-card media-history-feature-card"') == 1,
                f"{media_route}: history should have exactly one broadcast-style feature")
    fail_unless(feature_html.count('class="media-feature-visual-link"') == 1 and
                feature_html.count('class="media-feature-body"') == 1,
                f"{media_route}: missing image-left/detail-right horizontal card")
    fail_unless('class="media-video-card"' not in feature_html,
                f"{media_route}: history must not have a landing-page thumbnail grid")
    fail_unless("watch?v=" + history_ids[0] in feature_html,
                f"{media_route}: fixed representative history cover missing")
    fail_unless(media_html.find(">" + expected_groups[0] + "</h3>") <
                media_html.find('class="media-feature-card media-history-feature-card"') <
                media_html.find('class="media-video-grid"'),
                f"{media_route}: history lecture must precede three-column Unrealscience cards")
    hyeyumdal = media_html.split(">" + expected_groups[4] + "</h3>", 1)[1].split("</section>", 1)[0]
    fail_unless(hyeyumdal.count('href="https://www.youtube.com/watch?v=pINkx2I-bHU"') == 2 and
                'datetime="2026-12-23"' in hyeyumdal and
                ("화학자가 경고하는 절대 같이 쓰면 안되는 청소세제?!" if ko else
                 "A Chemist Warns: Which Cleaning Products Should You Never Mix?!") in hyeyumdal,
                f"{media_route}: check the Hyeyumdal episode links, date and title")
    for video_id in general_ids:
        fail_unless("watch?v=" + video_id in media_html,
                    f"{media_route}: a general YouTube appearance is missing: {video_id}")
    fail_unless(media_html.count('class="media-video-card"') == len(general_ids),
                f"{media_route}: unexpected number of general YouTube cards")
    fail_unless(history_html.count('class="media-history-row"') == len(history_ids),
                f"{history_route}: expected one horizontal card for each history lecture")
    fail_unless('class="media-history-count"' not in history_html and
                "공개된 영상:" not in history_html and
                "Published videos:" not in history_html,
                f"{history_route}: remove the redundant published-video count")
    fail_unless('class="media-history-archive-list"' in history_html and
                history_html.count('class="media-video-card"') == 0,
                f"{history_route}: old three-column video grid still present")
    positions = [history_html.find("watch?v=" + video_id) for video_id in history_ids]
    fail_unless(all(pos >= 0 for pos in positions) and positions == sorted(positions),
                f"{history_route}: history episodes are not in publication order")
korean_history, _ = parsed("/ko/media/history-of-science/")
english_history, _ = parsed("/media/history-of-science/")
fail_unless('<h1 class="post-title">안될과학 과학사 시리즈</h1>' in korean_history,
            "Korean history archive must have the requested title")
fail_unless('<h1 class="post-title">Unrealscience History of Science Series</h1>' in english_history,
            "English science-history page must exist and have its own title")
for lang, markup in (("Korean", korean_history), ("English", english_history)):
    intro_match = re.search(r'<p class="media-history-intro">(.*?)</p>', markup, re.DOTALL)
    fail_unless(intro_match is not None and "<br" not in intro_match.group(1),
                f"{lang}: history introduction must be one sentence without forced breaks")
fail_unless("아래 영상은" not in korean_history and
            "Videos appear in publication order" not in english_history,
            "Remove the redundant second history-introduction sentence")
fail_unless("word-break: keep-all;" in Path("assets/css/main.scss").read_text(encoding="utf-8"),
            "Korean introduction must not break words midway")
expected_history_titles = (
    ("아리스토텔레스의 물리학, 고대 그리스의 과학은 왜 다 틀렸던 것일까?! 우리가 몰랐던 과학사 이야기!",
     "Aristotle's Physics: Why Was Ancient Greek Science So Wrong? The History of Science We Never Knew!"),
    ("피타고라스는 수학자가 아니었다! 피타고라스 어떻게 위대한 수학자로 만들어졌나?",
     "Pythagoras Was Not a Mathematician! How Did He Come to Be Seen as a Great Mathematician?"),
    ("의학의 아버지라는 히포크라테스, 진짜 정체는 무엇일까?",
     "Hippocrates, the So-Called Father of Medicine: Who Was He Really?"),
    ("철학자가 왕이 되려면 수학 10년? 과학사의 두 거장 플라톤과 아리스토텔레스",
     "Ten Years of Mathematics to Become a Philosopher-King? Two Giants in the History of Science: Plato and Aristotle"),
    ("듣다 보면 천동설도 믿게 된다? 세상 모든 것을 설명한 아리스토텔레스의 철학",
     "Could You Be Convinced by Geocentrism? Aristotle's Philosophy That Explained Everything"),
    ("천재 과학자들이 쏟아져 나온 고대 도시에는 특별한 비밀이 있었다",
     "The Ancient City That Produced So Many Brilliant Scientists Had a Special Secret"),
    ("2000년 전, 의학의 상식을 뒤집은 충격적인 실험",
     "A Shocking Experiment That Overturned Medical Knowledge 2,000 Years Ago"),
    ("연금술의 시작은 언제 누구 부터 였을까?",
     "When and with Whom Did Alchemy Begin?"),
    ("사주와 돌림자에 남은 고대 중국의 우주관, 제자백가는 세상을 어떻게 설명했나?",
     "Ancient Chinese Cosmology in Four Pillars Astrology and Generational Names: How Did the Hundred Schools of Thought Explain the World?"),
    ("망원경도 없이 달의 속도 변화까지 알아냈다고?",
     "They Detected Changes in the Moon's Speed Without a Telescope?"),
)
for original_title, translated_title in expected_history_titles:
    fail_unless(original_title in korean_history,
                f"Korean archive is missing original YouTube title: {original_title}")
    fail_unless(translated_title in english_history,
                f"English archive is missing translated YouTube title: {translated_title}")
    fail_unless(original_title not in english_history,
                f"English archive still contains untranslated Korean title: {original_title}")
fail_unless("(부산대 최정모 교수)" not in korean_history and
            "(최정모 교수)" not in korean_history and
            "(Prof. Jeong-Mo Choi, Pusan National University)" not in english_history,
            "Do not show affiliation credits in history video titles")
fail_unless(korean_history.count('<article class="media-history-row">') == len(history_ids) and
            english_history.count('<article class="media-history-row">') == len(history_ids),
            "Each history archive must display one card per listed episode")
print("PASS Media: bilingual history archives, video date before title, clean titles, single-sentence introductions")

# The language switch uses local SVG flag images, not OS-dependent emoji.
# Its destination must continue to target the counterpart of the current page.
flag_files = {
    "ko.svg": "/assets/img/language-flags/ko.svg",
    "en-uk-us.svg": "/assets/img/language-flags/en-uk-us.svg",
}
for name, url in flag_files.items():
    source = SITE / url.lstrip("/")
    fail_unless(source.is_file(), f"Missing local flag image: {url}")
    svg_root = ET.fromstring(source.read_text(encoding="utf-8"))
    fail_unless(svg_root.tag.endswith("svg"), f"Invalid flag SVG: {name}")

mixed_svg = ET.fromstring((SITE / flag_files["en-uk-us.svg"].lstrip("/")).read_text(encoding="utf-8"))
S = "{http://www.w3.org/2000/svg}"
fail_unless(mixed_svg.get("viewBox") == "0 0 60 40" and
            mixed_svg.get("width") == "60" and mixed_svg.get("height") == "40",
            "Both language icons must share the 3:2 display aspect ratio")
usa_half = mixed_svg.find(f".//{S}clipPath[@id='american-half']")
uk_half = mixed_svg.find(f".//{S}clipPath[@id='british-half']")
fail_unless(usa_half is not None and uk_half is not None and
            usa_half[0].get("points") == "0,0 60,0 0,40" and
            uk_half[0].get("points") == "60,0 60,40 0,40",
            "The original diagonal layout must split UK and US into equal-area halves")
canton = mixed_svg.find(f".//{S}rect[@class='us-canton']")
fail_unless(canton is not None and
            float(canton.get("width", 0)) >= 28.5 and
            float(canton.get("height", 0)) >= 19.5,
            "US blue canton must remain large and recognizable")
canton_width, canton_height = float(canton.get("width")), float(canton.get("height"))
fail_unless(canton_width / 60 + canton_height / 40 < 1,
            "US canton corner must lie inside the upper-left diagonal half")
stars = mixed_svg.findall(f".//{S}polygon[@class='us-star']")
fail_unless(len(stars) == 50, f"US flag should include 50 individual stars, got {len(stars)}")
for star in stars:
    vertices = [tuple(map(float, v.split(","))) for v in star.get("points", "").split()]
    fail_unless(len(vertices) == 10, "Each US star should have five outer points")
    fail_unless(all(0 < x < canton_width and 0 < y < canton_height and x / 60 + y / 40 < 1
                    for x, y in vertices),
                "US star is missing or clipped by the blue canton or diagonal")
uk_source = mixed_svg.findall(f".//{S}svg")
fail_unless(len(uk_source) == 1 and
            uk_source[0].get("viewBox") == "0 0 60 30" and
            uk_source[0].get("preserveAspectRatio") == "xMidYMid slice",
            "Union Jack original geometry must stay undistorted")
kr_svg = ET.fromstring((SITE / flag_files["ko.svg"].lstrip("/")).read_text(encoding="utf-8"))
fail_unless(kr_svg.get("viewBox") == "-36 -24 72 48" and
            kr_svg.get("width") == "72" and kr_svg.get("height") == "48",
            "Korean flag must keep its correct 3:2 proportions")
source_css = Path("assets/css/main.scss").read_text(encoding="utf-8")
fail_unless(bool(re.search(r"\.navbar-language-toggle\s+\.jm-language-flag-frame\s*\{[^}]*width:\s*27px;[^}]*height:\s*18px;", source_css)),
            "Both language icons must have identical 27 by 18 wrappers")
flag_ring = source_css.split(".navbar-language-toggle .jm-language-flag-frame::after {", 1)[1].split("}", 1)[0]
fail_unless("inset: 0;" in flag_ring and
            "border: 0;" in flag_ring and
            "border-radius: 2px;" in flag_ring and
            "box-shadow: 0 0 0 3px var(--global-hover-color);" in flag_ring and
            ".navbar-language-toggle > .nav-link:hover .jm-language-flag-frame::after" in source_css and
            ".navbar-language-toggle > .nav-link:focus-visible .jm-language-flag-frame::after" in source_css and
            "top: 1px;" in source_css,
            "Language hover ring must touch the flag edge with a 3px outward rounded shadow")

for route, destination, icon_name in (
    ("/", "/ko/", "ko.svg"),
    ("/ko/", "/", "en-uk-us.svg"),
    ("/publications/", "/ko/publications/", "ko.svg"),
    ("/ko/publications/", "/publications/", "en-uk-us.svg"),
    ("/media/history-of-science/", "/ko/media/history-of-science/", "ko.svg"),
    ("/ko/media/history-of-science/", "/media/history-of-science/", "en-uk-us.svg"),
):
    html, _ = parsed(route)
    switch_match = re.search(
        r'<li\s+class="nav-item navbar-language-toggle"[^>]*>(.*?)</li>',
        html, re.DOTALL,
    )
    fail_unless(switch_match is not None, f"{route}: language switch missing")
    switch = switch_match.group(1)
    fail_unless(f'href="{destination}"' in switch, f"{route}: wrong language destination")
    fail_unless('class="jm-language-flag"' in switch and
                'class="jm-language-flag-frame"' in switch,
                f"{route}: expected separate SVG and rounded border wrapper")
    fail_unless(f'src="{flag_files[icon_name]}"' in switch, f"{route}: wrong flag image")
    expected_tooltip = "Change language to English" if route.startswith("/ko/") else "한국어로 변경"
    fail_unless(f'title="{expected_tooltip}"' in switch,
                f"{route}: destination-language hover tooltip missing")
    fail_unless(f'aria-label="{expected_tooltip}"' in switch,
                f"{route}: destination-language accessible label missing")
    fail_unless('aria-hidden="true"' in switch and 'alt=""' in switch,
                f"{route}: missing accessible decorative SVG attributes")

for route in ("/", "/ko/"):
    html, page = parsed(route)
    fail_unless(bool(re.search(r"<em>summa cum laude</em>", html)), f"{route}: actual italic tag missing")
    for lang, href in (("en", "https://jeongmochoi.github.io/"),
                       ("ko", "https://jeongmochoi.github.io/ko/")):
        fail_unless(any(l.get("rel") == "alternate" and l.get("hreflang") == lang and l.get("href") == href
                        for l in page.links), f"{route}: missing {lang} hreflang")
    fail_unless("Roboto+Flex:" not in html,
                f"{route}: previous separate italic font is still requested")
    profile_nodes = []
    for payload in page.structured:
        try:
            val = json.loads(payload)
        except json.JSONDecodeError:
            continue
        if val.get("@type") == "ProfilePage":
            profile_nodes.append(val)
    fail_unless(len(profile_nodes) == 1, f"{route}: missing or invalid ProfilePage JSON-LD")
    person = profile_nodes[0]["mainEntity"]
    fail_unless(person["name"] == "Jeong-Mo Choi" and person["alternateName"] == "최정모",
                f"{route}: person name metadata mismatches")

css = (SITE / "assets/css/main.css").read_text(encoding="utf-8")
source_css = Path("assets/css/main.scss").read_text(encoding="utf-8")
fail_unless(bool(re.search(r"\.navbar-language-toggle\s+\.jm-language-flag\s*\{[^}]*width:\s*27px;[^}]*height:\s*18px;", source_css)),
            "Both flags must display at exactly 27x18 px")
fail_unless(bool(re.search(r"transform:\s*skewX\(-8deg\)", css)),
            "Actual eight-degree slant must be applied to original Roboto")
fail_unless("Roboto Flex" not in css and "font-weight: 350" not in css,
            "Original typeface and inherited font weight must be preserved")
fail_unless(bool(re.search(r"\.jm-self-author\s*\{[^}]*text-decoration:\s*underline", css)),
            "Author underline must be preserved")

for route in ("/publications/", "/ko/publications/"):
    html, _ = parsed(route)
    author_blocks = re.findall(r'<div class="author">(.*?)</div>', html, re.DOTALL)
    fail_unless(author_blocks, f"{route}: no publication authors found")
    fail_unless(all("<em" not in block.lower() for block in author_blocks),
                f"{route}: italic author names remain")
    self_names = re.findall(r'<span class="jm-self-author">(.*?)</span>', html, re.DOTALL)
    fail_unless(self_names and all("Choi" in text for text in self_names),
                f"{route}: owner name missing from underlined, upright author spans")

sample = route_file("/blog/2015/formatting-and-links/")
if sample.exists():
    _, demo = parsed("/blog/2015/formatting-and-links/")
    fail_unless(any(m.get("name") == "robots" and m.get("content", "").startswith("noindex")
                    for m in demo.meta), "Upstream demo blog must not be indexed")

# Google Search Console ownership verification must be published byte-for-byte.
verification_name = "googlea861a1c63cb92d6d.html"
verification_file = SITE / verification_name
fail_unless(verification_file.is_file(), "Missing Google Search Console verification file")
fail_unless(verification_file.read_text(encoding="utf-8") ==
            f"google-site-verification: {verification_name}",
            "Google Search Console verification challenge was modified during build")

sitemap = SITE / "sitemap.xml"
fail_unless(sitemap.exists(), "jekyll-sitemap not generated")
root = ET.fromstring(sitemap.read_text(encoding="utf-8"))
namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
urls = {loc.text for loc in root.findall(".//sm:loc", namespace)}
for route in PUBLIC_ROUTES:
    fail_unless("https://jeongmochoi.github.io" + route in urls,
                f"Public URL missing from sitemap: {route}")
additional = sorted(urls.difference({"https://jeongmochoi.github.io" + route for route in PUBLIC_ROUTES}))
print("Additional sitemap URLs not in the curated public-page set:")
for url in additional:
    print("  SITEMAP_EXTRA:", url)
fail_unless(not additional, f"Unrelated or generated demo URLs remain in the sitemap: {len(additional)}")
fail_unless("https://jeongmochoi.github.io/media/history-of-science/" in urls,
            "English history archive must be indexed and listed in sitemap")
# PDF privacy/discovery audit: prevent direct crawling and never advertise document URLs.
robots_text = (SITE / "robots.txt").read_text(encoding="utf-8")
fail_unless("User-agent: *" in robots_text, "robots.txt has no global Googlebot rule")
for rule in ("Disallow: /*.pdf", "Disallow: /*.PDF", "Disallow: /assets/pdf/"):
    fail_unless(rule in robots_text, f"PDF crawler policy missing: {rule}")
pdf_urls = [url for url in urls if re.search(r"\.pdf(?:$|[?#])", url, re.IGNORECASE)]
fail_unless(not pdf_urls, f"PDF documents found in the sitemap: {len(pdf_urls)}")
for route in ("/teaching/2020-fall-general-chemistry-2-002/",):
    if route_file(route).exists():
        _, detail = parsed(route)
        directives = [meta.get("content", "") for meta in detail.meta if meta.get("name") == "robots"]
        fail_unless(len(directives) == 1 and "noindex" in directives[0] and "nofollow" in directives[0],
                    f"{route}: course detail must not advertise PDFs to crawlers")
print("PASS PDF policy: robots disallows PDF crawling, sitemap has zero PDFs, course pages nofollow")
# Note: disallow alone cannot guarantee removal of URL-only results on Google.

for route in (
    "/blog/2015/formatting-and-links/",
    "/projects/1_project/",
    "/news/announcement_1/",
    "/books/the_godfather/",
    "/teachings/data-science-fundamentals/",
):
    fail_unless("https://jeongmochoi.github.io" + route not in urls,
                f"Demo URL still advertised in sitemap: {route}")

# Demo content must never be shipped by the Jekyll output, even as noindex.
# Removed demo sources remain recoverable from Git history.
for prefix in ("blog", "projects", "news", "teachings"):
    fail_unless(not (SITE / prefix).exists(),
                f"Upstream al-folio demo folder was published: {prefix}")
for demo in (
    "_pages/dropdown/index.html",
    "cv/index.html",
    "people/index.html",
    "plugins/index.html",
    "repositories/index.html",
    "books/the_godfather/index.html",
    "assets/html/relativity.html",
    "assets/jupyter/blog.ipynb.html",
    "assets/plotly/demo.html",
    "assets/pdf/example_pdf.pdf",
    "assets/rendercv/rendercv_output/Albert_Einstein_CV.pdf",
    "assets/json/resume.json",
):
    fail_unless(not (SITE / demo).exists(),
                f"Unused al-folio demonstration page was published: {demo}")

# Course files and both languages remain publicly usable; no PDF is deleted.
from_course = list(Path("teaching").rglob("*.pdf"))
fail_unless(len(from_course) >= 400, "Unexpected loss of existing teaching PDF source files")
missing_pdfs = [str(p) for p in from_course if not (SITE / p).is_file()]
fail_unless(not missing_pdfs,
            f"Course PDF files missing from built website: {missing_pdfs[:8]}")
for prefix in ("teaching", "ko/teaching"):
    course_pages = list((SITE / prefix).glob("*/index.html"))
    fail_unless(len(course_pages) >= 30,
                f"Unexpectedly missing real course pages under {prefix}: {len(course_pages)}")
print(f"PASS preserved teaching: {len(from_course)} PDFs and bilingual course detail pages")
print("PASS excluded all upstream demo blog, project, news, book and layout routes")

print(f"PASS: {len(PUBLIC_ROUTES)} canonical/indexable public routes, reciprocal home languages, 8-degree oblique emphasis, ProfilePage, PDF-safe sitemap ({len(urls)} URLs)")
