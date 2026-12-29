"""Fake account and portal data shared by the Ecocito tests."""

from decimal import Decimal

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

from custom_components.ha_ecocito.const import CONF_SUBDOMAIN
from custom_components.ha_ecocito.invoice import Invoice

SUBDOMAIN = "mytown"
PORTAL_URL = f"https://{SUBDOMAIN}.ecocito.com"
LOGIN_URL = f"{PORTAL_URL}/Usager/Profil/Connexion"
INVOICES_URL = f"{PORTAL_URL}/Usager/Facture/RenderPartialViewFacture"
MATERIALS_URL = f"{PORTAL_URL}/Usager/Collecte"
USER_INPUT = {
    CONF_SUBDOMAIN: SUBDOMAIN,
    CONF_USERNAME: "user@example.com",
    CONF_PASSWORD: "secret",
}
STATISTICS_PATHS = {
    "/Usager/Json/ObtenirStatistiqueLeveesMensuel": "collections",
    "/Usager/Json/ObtenirStatistiqueApportPAVMensuel": "drop_off_points",
    "/Usager/Json/ObtenirStatistiqueApportsMensuel": "recycling_centres",
}
MATERIALS_PAGE = """
<label class="sr-only" for="Filtres_IdMatiere">Mati&#232;re</label>
<select class="form-control" id="Filtres_IdMatiere" name="Filtres.IdMatiere">
<option value="-1">Tous les types de d&#233;chets</option>
<option value="28">Ordures m&#233;nag&#232;res</option>
<option value="29">Collecte s&#233;lective</option>
<option value="74">BIG BAG AMIANTE</option>
</select>
"""
MATERIALS = {28: "Ordures ménagères", 29: "Collecte sélective", 74: "BIG BAG AMIANTE"}
# The tests run on 15 June 2026. Missing entries have no events; 2024 is
# empty, so the history stops there.
PORTAL_COUNTS = {
    ("collections", 2026, -1): [2, 2, 2, 2, 2, 0, 0, 0, 0, 0, 0, 0],
    ("collections", 2026, 28): [1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0],
    ("collections", 2026, 29): [1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0],
    ("collections", 2025, -1): [2] * 12,
    ("collections", 2025, 28): [1] * 12,
    ("collections", 2025, 29): [1] * 12,
    ("drop_off_points", 2025, -1): [0, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 0],
    ("drop_off_points", 2025, 29): [0, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 0],
    ("recycling_centres", 2026, -1): [0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    ("recycling_centres", 2023, -1): [5] * 12,
}
# Newest row of each event list, in the portal's local time.
EVENT_GRID_PATHS = {
    "/Usager/Collecte/GetCollecte": "collections",
    "/Usager/Collecte/GetApportPAV": "drop_off_points",
    "/Usager/Apport/GetApport": "recycling_centres",
}
# Personal fields of the event rows, all invented.
PRIVATE_ROW_FIELDS = {
    "ID_TIERS": 987654,
    "NUMERO_BADGE": "BADGE-0042",
    "LATITUDE": 12.345678,
    "LONGITUDE": 98.765432,
    "LIBELLE_INSTALLATION": "Example centre, 1 example street",
    "ID_UTILISATEUR_CREATION": "example-operator",
}
VISIT_QUANTITIES = {"QUANTITE_NETTE": 1.0, "MontantDetailTtc": "0,00 €"}
LAST_EVENTS = {
    "collections": "2026-06-12T05:42:10",
    "recycling_centres": "2026-02-07T10:15:00.25",
}
# Invoices by portal type and billed year, newest first, all invented. Nothing
# is billed yet for 2026.
PORTAL_INVOICES = {
    (2, 2025): [
        Invoice(Decimal("1234.56"), "2025 - 2nd semestre"),
        Invoice(Decimal("80.05"), "2025 - 1er semestre"),
    ],
    (2, 2024): [Invoice(Decimal("70.10"), "2024 - Année")],
}
INVOICE_NUMBER = "2025000000042"
INVOICE_ID = "87654321"


def invoice_page(invoice_type: int, invoices: list[Invoice]) -> str:
    """Return an invoice list like the portal's."""
    if not invoices:
        return (
            f'<div id="divAucunElement{invoice_type}" class="aucunElement">Aucune '
            "facture actuellement disponible pour cette ann&#233;e</div>"
        )
    articles = "".join(
        f"""
    <article class="UCEtiquette mt-3 px-0" id="facture{invoice_type}_{INVOICE_ID}"
        aria-label="Facture N&#176;{INVOICE_NUMBER}, Montant {invoice.amount}">
        <span id="titre">Facture N&#176;{INVOICE_NUMBER}</span>
        <span id="sous-titre-1" class=" d-block ">{_french(invoice.amount)} TTC</span>
        <span id="sous-titre-2" class=" d-block ">{invoice.period}</span>
        <span id="sous-titre-2-valeur-optionnelle" class=" d-none  "></span>
        <span id="sous-titre-3" class=" d-none " style=""></span>
        <a href="/Usager/Facture/TelechargerFacture?idFacture={INVOICE_ID}">PDF</a>
    </article>"""
        for invoice in invoices
    )
    return f'<div id="divFacture{invoice_type}">{articles}</div>'


def _french(amount: Decimal) -> str:
    return f"{amount:,.2f}€".replace(",", "&#160;").replace(".", ",")
