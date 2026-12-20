"""Check the rendered migration boundaries without network or source mutations.

Usage: .venv/bin/python tools/test_homepage_build.py [site-directory]
"""
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urljoin, urlsplit


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.nodes = []

    def handle_starttag(self, tag, attributes):
        self.nodes.append((tag, dict(attributes)))


root = Path(__file__).resolve().parents[1]
site = (root / (sys.argv[1] if len(sys.argv) > 1 else "site")).resolve()
html = (site / "index.html").read_text()
doc = Document()
doc.feed(html)
ids = [attrs["id"] for tag, attrs in doc.nodes if "id" in attrs]
for identifier in ("about", "news", "education", "experience", "publications", "workshops", "honors"):
    assert ids.count(identifier) == 1, f"Missing/duplicate chapter: {identifier}"
assert html.index('id="about"') < html.index('class="academic-sidebar"'), "About must precede mobile profile"
anchors = {attrs.get("href") for tag, attrs in doc.nodes if tag == "a"}
for target in ("OsdNotes/", "经验分享/"):
    assert "https://edwinjing-blog.com/" + target in anchors, f"Missing blog outbound link {target}"
home_url = "https://edwinjing.github.io/"
friends_url = urljoin(home_url, "HOME/friends/")
follower_links = [attrs["href"] for tag, attrs in doc.nodes if tag == "a" and attrs.get("class") == "follower-link"]
assert [urljoin(home_url, href) for href in follower_links] == [friends_url], follower_links
assert re.search(r'<a\b[^>]*\bhref="assets/cv/chen-jing-cv\.pdf"[^>]*>Resume</a>', html), "Missing Resume link"
assert "path=https%3A%2F%2Fedwinjing-blog.com%2F" in html, "Shared visitor key changed"
canonical = [attrs["href"] for tag, attrs in doc.nodes if tag == "link" and attrs.get("rel") == "canonical"]
assert canonical == [home_url], canonical
assert not re.search(r'<meta[^>]+content="[^"]*(?:noindex|nosnippet)', html, re.I)
assert 'name="description"' in html
for schema in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
    graph = json.loads(schema)["@graph"]
    assert all(item["@id"].startswith("https://edwinjing.github.io/") for item in graph)
assert "https://edwinjing.github.io/sitemap.xml" in (site / "robots.txt").read_text()
assert "https://edwinjing-blog.com/" not in (site / "sitemap.xml").read_text()
for path in ("CNAME", "BingSiteAuth.xml", "HOME/Archive", "OsdNotes", "经验分享", "blog", "research", "search", "javascripts/search-loader.js"):
    assert not (site / path).exists(), f"Unexpected published blog/search content: {path}"
assert "search-loader.js" not in html and "search-exact-worker" not in html
for tag, attrs in doc.nodes:
    urls = []
    if tag in ("img", "script", "source") and attrs.get("src"):
        urls.append(attrs["src"])
    if attrs.get("srcset") and not attrs["srcset"].startswith("data:"):
        urls.extend(entry.strip().split()[0] for entry in attrs["srcset"].split(","))
    if tag == "link" and attrs.get("href"):
        urls.append(attrs["href"])
    if tag == "a" and attrs.get("href", "").startswith("assets/"):
        urls.append(attrs["href"])
    for url in urls:
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc or not parsed.path:
            continue
        asset = site / unquote(parsed.path).lstrip("/")
        assert asset.exists(), f"Missing local resource: {url}"

friends_html = (site / "HOME/friends/index.html").read_text()
friends = Document()
friends.feed(friends_html)
for name, document in (("Overview", doc), ("Friends", friends)):
    footers = [attrs for tag, attrs in document.nodes if tag == "footer"]
    assert len(footers) == 1 and "visitor-meta-footer" in footers[0].get("class", "").split(), name
    assert footers[0].get("data-deployment-repository") == "edwinjing/edwinjing.github.io", name
    assert footers[0].get("data-deployment-workflow") == "deploy.yml", name
    assert sum("data-visitor-deployment-time" in attrs for _, attrs in document.nodes) == 1, name
    assert sum("data-visitor-badge" in attrs for _, attrs in document.nodes) == (name == "Overview"), name
assert [attrs["href"] for tag, attrs in friends.nodes if tag == "link" and attrs.get("rel") == "canonical"] == [friends_url]
assert '<main class="academic-content academic-content--subpage">' in friends_html
assert all(
    "hidden" in attrs for _, attrs in friends.nodes if attrs.get("data-md-type") == "toc"
), "Friends shows a table of contents"
assert "https://edwinjing-blog.com/HOME/friends/" not in html + friends_html
cards = [attrs["href"] for tag, attrs in friends.nodes if tag == "a" and "friend-card" in attrs.get("class", "").split()]
assert cards == ["https://thezsc.com/", "https://horacech.github.io/", "https://1scq.github.io/"], cards
assert "https://thezsc.com/avatar.jpg" in friends_html
for profile in (html, friends_html):
    assert f'data-friend-count-static="true">{len(cards)}</span>' in profile, "Friends count differs from the rendered cards"
for text in ('id="link-exchange"', 'id="link-format"', 'Link Notes', 'Please contact me through the social links on the left.'):
    assert text in friends_html, f"Missing Friends content: {text}"
example = re.search(r'<p class="friend-link-format">(.*?)</p>', friends_html, re.S)
assert example and re.split(r"<br\s*/?>\s*", example[1]) == [
    "name: Your website name",
    "url: https://your-website.example",
    "avatar: Avatar URL",
    "desc: One-line introduction",
], "Link format should be a four-line paragraph"
assert friends_html.count('class="friend-card__surface"') == len(cards), "Every Friends link needs a glass surface"
chapters = [attrs for tag, attrs in friends.nodes if tag == "a" and "data-academic-section" in attrs]
assert len(chapters) == 7 and all(
    urljoin(friends_url, attrs["href"]) == home_url + "#" + attrs["data-academic-section"] and "aria-current" not in attrs
    for attrs in chapters
), chapters
portrait = next(attrs["src"] for tag, attrs in friends.nodes if tag == "img" and "avatar-edwin" in attrs.get("src", ""))
resume = next(attrs["href"] for tag, attrs in friends.nodes if tag == "a" and attrs.get("class") == "btn-github-action")
avatars = re.findall(r"url\('([^']*assets/images/friends/[^']+)'\)", friends_html)
assert {Path(url).name for url in avatars} == {"horace-chan-light.jpg", "horace-chan-dark.jpg", "chengqi-shi.jpg"}
for url in (portrait, resume, *avatars):
    resolved = urljoin(friends_url, url)
    assert resolved.startswith(home_url + "assets/") and (site / urlsplit(resolved).path.lstrip("/")).is_file(), url

print("PASS: Overview and Friends content, section targets, links, SEO, assets and publication scope")
