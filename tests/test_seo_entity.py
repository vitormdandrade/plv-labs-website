"""Entity and crawler guard for plvlabs.com.br.

Search engines and answer engines learn who makes the Kiso and the
OrçamentoZap from this site. The failure modes are silent: a home page without a
canonical or without the Organization graph, a legal page whose canonical points
at the home (which reads as "this page is a copy of the home"), or a dead
product link. This test reads the files that are actually deployed and fails on
those cases, so a regression stops before the push.

Deliberately stdlib-only: it must run on the Mac Mini with the system Python.
"""

import datetime
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://plvlabs.com.br"

UTM_KEYS = ("utm_source=plvlabs", "utm_medium=organic", "utm_campaign=site_plv")


def read(path):
    return path.read_text(encoding="utf-8")


def canonical_of(html):
    return re.findall(r'<link rel="canonical" href="([^"]+)"', html)


def meta(html, key):
    """Content of an og:/twitter:/plain meta tag, by name or property."""
    pattern = (
        r'<meta\s+(?:property|name)="' + re.escape(key) + r'"\s+content="([^"]*)"'
    )
    found = re.findall(pattern, html)
    return found[0] if found else None


def ld_graph(html):
    blocks = re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', html, re.S
    )
    if not blocks:
        return []
    nodes = []
    for block in blocks:
        data = json.loads(block)
        if "@graph" in data:
            nodes.extend(data["@graph"])
        elif isinstance(data, list):
            nodes.extend(data)
        else:
            nodes.append(data)
    return nodes


def node(nodes, schema_type):
    for item in nodes:
        types = item.get("@type")
        types = types if isinstance(types, list) else [types]
        if schema_type in types:
            return item
    return None


def url_to_file(url):
    path = url.split("//", 1)[1]
    _, _, tail = path.partition("/")
    tail = tail.rstrip("/")
    if not tail:
        return ROOT / "index.html"
    candidate = ROOT / tail
    if candidate.is_dir():
        return candidate / "index.html"
    return ROOT / f"{tail}.html"


def legal_pages():
    """Every published page except the home."""
    return sorted(
        p for p in ROOT.rglob("*.html")
        if ".git" not in p.parts and p.name != "index.html"
    )


def own_url(page):
    return SITE + "/" + page.relative_to(ROOT).with_suffix("").as_posix()


def git(*args):
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args], capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def history_available():
    return bool(git("rev-parse", "--git-dir")) and git(
        "rev-parse", "--is-shallow-repository"
    ) != "true"


class HomeIdentityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = read(ROOT / "index.html")

    def test_home_declares_itself_as_the_canonical(self):
        canonicals = canonical_of(self.home)
        self.assertEqual(canonicals, [SITE + "/"], "home canonical must be its own URL")

    def test_home_has_open_graph_and_twitter_cards(self):
        required = (
            "og:title",
            "og:description",
            "og:url",
            "og:type",
            "og:image",
            "twitter:card",
        )
        missing = [key for key in required if not meta(self.home, key)]
        self.assertEqual(missing, [], "missing social tags: " + ", ".join(missing))
        self.assertEqual(meta(self.home, "og:url"), SITE + "/")
        self.assertEqual(meta(self.home, "twitter:card"), "summary_large_image")

    def test_social_images_are_absolute_and_published(self):
        for key in ("og:image", "twitter:image"):
            value = meta(self.home, key) or ""
            self.assertTrue(value, f"{key} missing")
            self.assertTrue(value.startswith(SITE + "/"), f"{key} must be absolute: {value}")
            target = ROOT / value[len(SITE) + 1:]
            self.assertTrue(target.exists(), f"{key} points at a missing file: {value}")
            self.assertGreater(target.stat().st_size, 5000, f"{key} file looks empty")
        self.assertEqual(meta(self.home, "og:image:width"), "1200")
        self.assertEqual(meta(self.home, "og:image:height"), "630")

    def test_home_publishes_the_organization_graph(self):
        nodes = ld_graph(self.home)
        self.assertTrue(nodes, "home has no JSON-LD")
        org = node(nodes, "Organization") or {}
        self.assertTrue(org, "no Organization node in JSON-LD")

        standard = json.loads(read(ROOT / "legal_standard.json"))
        self.assertEqual(org.get("name"), standard["company"])
        self.assertEqual(org.get("legalName"), standard["legal_entity"])
        self.assertEqual(org.get("taxID"), standard["cnpj"])
        self.assertEqual(org.get("url"), standard["root"] + "/")
        self.assertEqual(org.get("email"), "contato@plvlabs.com.br")
        self.assertIn("https://linkedin.com/company/plvlabs", org.get("sameAs", []))
        self.assertTrue(org.get("logo", {}).get("url", "").startswith(SITE + "/"))
        self.assertIn("@id", org, "Organization needs an @id so products can point at it")

    def test_both_products_are_software_applications_published_by_the_company(self):
        nodes = ld_graph(self.home)
        org = node(nodes, "Organization") or {}
        apps = {
            item.get("name"): item
            for item in nodes
            if item.get("@type") == "SoftwareApplication"
        }
        expected = {
            "Kiso": "https://usekiso.com.br/",
            "OrçamentoZap": "https://orcamentozap.com.br/",
        }
        self.assertEqual(sorted(apps), sorted(expected))
        for name, url in expected.items():
            app = apps[name]
            self.assertEqual(app.get("url"), url, f"{name} url")
            self.assertTrue(app.get("description"), f"{name} needs a factual description")
            self.assertEqual(
                app.get("publisher", {}).get("@id"),
                org.get("@id"),
                f"{name} publisher must point at the organization @id",
            )

    def test_jsonld_carries_no_placeholder_values(self):
        nodes = ld_graph(self.home)
        blob = json.dumps(nodes, ensure_ascii=False).lower()
        for token in ("lorem", "placeholder", "exemplo.com", "xxx"):
            self.assertNotIn(token, blob)


class ProductLinkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = read(ROOT / "index.html")

    def test_home_links_both_products_with_organic_utm(self):
        for domain in ("https://usekiso.com.br/", "https://orcamentozap.com.br/"):
            targets = re.findall(
                r'href="(' + re.escape(domain) + r'\?[^"]*)"', self.home
            )
            self.assertTrue(targets, f"home has no outbound link to {domain}")
            for target in targets:
                for key in UTM_KEYS:
                    self.assertIn(key, target, f"{domain} link without {key}: {target}")

    def test_no_product_card_is_a_dead_link(self):
        cards = re.findall(r'<a href="([^"]*)" class="product-card"', self.home)
        self.assertEqual(len(cards), 2, "expected two product cards on the home")
        for href in cards:
            self.assertRegex(href, r"^https://", f"product card links nowhere: {href}")


class KisoPlatformClaimTest(unittest.TestCase):
    """What the site says about Kiso must match what Kiso is.

    Kiso's own site (usekiso.com.br) collects rent by PIX only — the boleto
    promise outlived the product and stayed in three places on this site. The
    failure is silent: no broken link, no layout change, just a claim the app
    cannot honour and a JSON-LD platform that disagrees with the product page.
    """

    @classmethod
    def setUpClass(cls):
        cls.home = read(ROOT / "index.html")
        cls.feed = read(ROOT / "llms.txt")

    def regions_carrying_kiso_claims(self):
        """(label, text, first line number) for every place that describes Kiso."""
        regions = []
        blocks = re.finditer(
            r'<script type="application/ld\+json">(.*?)</script>', self.home, re.S
        )
        for block in blocks:
            if "#kiso" in block.group(1):
                first_line = self.home.count("\n", 0, block.start(1)) + 1
                regions.append(("index.html (Kiso JSON-LD)", block.group(1), first_line))
        self.assertTrue(regions, "no Kiso node in the home JSON-LD: cannot guard it")

        start = self.home.index('<section id="produtos">')
        stop = self.home.index("</section>", start)
        first_line = self.home.count("\n", 0, start) + 1
        regions.append(("index.html (product cards)", self.home[start:stop], first_line))
        regions.append(("llms.txt", self.feed, 1))
        return regions

    def test_kiso_is_never_advertised_with_boleto(self):
        hits = []
        for label, text, first_line in self.regions_carrying_kiso_claims():
            for match in re.finditer("boleto", text, re.I):
                line = first_line + text.count("\n", 0, match.start())
                line_text = text.splitlines()[line - first_line].strip()
                hits.append(f"{label}:{line}: {line_text}")
        self.assertEqual(
            hits,
            [],
            "Kiso collects rent by PIX only (usekiso.com.br); "
            "drop the boleto promise:\n" + "\n".join(hits),
        )

    def test_kiso_declares_the_platform_its_own_site_declares(self):
        apps = {
            item.get("name"): item
            for item in ld_graph(self.home)
            if item.get("@type") == "SoftwareApplication"
        }
        kiso = apps.get("Kiso") or {}
        self.assertTrue(kiso, "home has no Kiso SoftwareApplication node")
        self.assertEqual(
            kiso.get("applicationCategory"),
            "FinanceApplication",
            "Kiso is a finance app on usekiso.com.br",
        )
        self.assertEqual(
            kiso.get("operatingSystem"),
            "Web, iOS, Android",
            "Kiso ships on the web plus iOS and Android",
        )

    def test_product_section_does_not_restate_the_cards(self):
        """The cards already carry name, promise, features and link."""
        self.assertNotIn(
            "product-facts",
            self.home,
            "the product-facts list repeated the two cards; the cards are the "
            "only place a product is introduced",
        )


class LegalCanonicalTest(unittest.TestCase):
    def test_every_legal_page_canonicalises_to_itself(self):
        failures = []
        for page in legal_pages():
            canonicals = canonical_of(read(page))
            expected = own_url(page)
            if canonicals != [expected]:
                failures.append(
                    f"{page.relative_to(ROOT)}: canonical {canonicals} != [{expected}]"
                )
        self.assertEqual(failures, [], "\n".join(failures))

    def test_every_legal_page_is_in_the_sitemap(self):
        sitemap = read(ROOT / "sitemap.xml")
        locs = set(re.findall(r"<loc>([^<]+)</loc>", sitemap))
        missing = sorted(own_url(p) for p in legal_pages() if own_url(p) not in locs)
        self.assertEqual(missing, [], "pages missing from sitemap: " + ", ".join(missing))

    def test_no_canonical_has_a_stray_character(self):
        stray = [
            str(page.relative_to(ROOT))
            for page in [ROOT / "index.html", *legal_pages()]
            if re.search(r'<link rel="canonical" href="[^"]*">>', read(page))
        ]
        self.assertEqual(stray, [])


class AnswerEngineFeedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.feed = read(ROOT / "llms.txt")

    def test_llms_txt_states_who_the_company_is(self):
        standard = json.loads(read(ROOT / "legal_standard.json"))
        self.assertIn(standard["company"], self.feed)
        self.assertIn(standard["legal_entity"], self.feed)
        self.assertIn(standard["cnpj"], self.feed)
        self.assertIn(standard["root"], self.feed)

    def test_llms_txt_lists_products_and_their_legal_pages(self):
        for url in ("https://usekiso.com.br/", "https://orcamentozap.com.br/"):
            self.assertIn(url, self.feed, f"llms.txt omits {url}")
        for product in ("kiso", "orcamentozap"):
            for suffix in ("privacidade", "termos", "exclusao-de-conta"):
                expected = f"{SITE}/{product}/{suffix}"
                self.assertIn(expected, self.feed, f"llms.txt omits {expected}")

    def test_llms_txt_names_a_contact(self):
        self.assertIn("contato@plvlabs.com.br", self.feed)


class SitemapLastmodTest(unittest.TestCase):
    def test_lastmod_is_a_real_iso_date(self):
        lastmods = re.findall(r"<lastmod>([^<]+)</lastmod>", read(ROOT / "sitemap.xml"))
        self.assertTrue(lastmods, "sitemap has no lastmod")
        today = datetime.date.today().isoformat()
        for value in lastmods:
            parsed = datetime.date.fromisoformat(value)  # raises if not ISO
            self.assertLessEqual(parsed.isoformat(), today, f"future lastmod: {value}")

    def test_lastmod_is_not_older_than_the_last_change(self):
        if not history_available():
            self.skipTest("shallow clone: file history is unavailable")
        failures = []
        for url, value in re.findall(
            r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", read(ROOT / "sitemap.xml")
        ):
            target = url_to_file(url)
            relative = target.relative_to(ROOT).as_posix()
            committed = git("log", "-1", "--format=%cs", "--", relative)
            behind = git("status", "--porcelain", "--", relative)
            real = datetime.date.today().isoformat() if behind else committed
            if real and value < real:
                failures.append(f"{url}: sitemap says {value}, file changed {real}")
        self.assertEqual(failures, [], "\n".join(failures))


if __name__ == "__main__":
    unittest.main()
