"""The plans section must not name an outside payment route.

Both store binaries open https://plvlabs.com.br/termos: the Kiso profile screen
links it as "Termos de uso", and the OrçamentoZap paywall links it as "Termos de
Uso" on the purchase screen. A store build may not offer, link to or mention a
payment outside the store flow, so this page must stay silent about which
processor or which payment method charges a plan.

Tenant and client charges are a different subject and stay allowed. They live in
the product sections and in the privacy policies, not in this section.
"""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Pages a store binary can reach.
GROUP_TERMOS = "termos.html"
PRODUCT_TERMOS = ["kiso/termos.html", "orcamentozap/termos.html"]

BANNED = ["asaas", "pix", "boleto", "cartão", "cartao"]


def plans_section(html: str) -> str:
    start = html.find("Planos e pagamentos")
    if start == -1:
        return ""
    end = html.find("<h2>", start + 1)
    return html[start:] if end == -1 else html[start:end]


class PlanPaymentLeakTest(unittest.TestCase):
    def test_group_plans_section_names_no_outside_payment(self):
        text = plans_section((ROOT / GROUP_TERMOS).read_text(encoding="utf-8"))
        self.assertTrue(text, "the group terms lost its plans section")
        lowered = text.lower()
        for word in BANNED:
            self.assertNotIn(
                word,
                lowered,
                f"{GROUP_TERMOS} names '{word}' in the plans section, "
                "which both store apps open",
            )

    def test_group_plans_section_still_discloses_the_store_channel(self):
        text = plans_section((ROOT / GROUP_TERMOS).read_text(encoding="utf-8"))
        for required in ["App Store", "Google Play", "renovam automaticamente"]:
            self.assertIn(required, text)

    def test_product_terms_pages_name_no_payment(self):
        for page in PRODUCT_TERMOS:
            path = ROOT / page
            if not path.exists():
                continue
            with self.subTest(page=page):
                lowered = path.read_text(encoding="utf-8").lower()
                for word in BANNED:
                    self.assertNotIn(word, lowered, f"{page} names '{word}'")


if __name__ == "__main__":
    unittest.main()
