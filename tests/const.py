"""Fake account data shared by the Ecocito tests."""

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME

from custom_components.ha_ecocito.const import CONF_SUBDOMAIN

SUBDOMAIN = "mytown"
PORTAL_URL = f"https://{SUBDOMAIN}.ecocito.com"
LOGIN_URL = f"{PORTAL_URL}/Usager/Profil/Connexion"
USER_INPUT = {
    CONF_SUBDOMAIN: SUBDOMAIN,
    CONF_USERNAME: "user@example.com",
    CONF_PASSWORD: "secret",
}
STATISTICS_PATHS = {
    "collections": "/Usager/Json/ObtenirStatistiqueLeveesMensuel",
    "drop_off_points": "/Usager/Json/ObtenirStatistiqueApportPAVMensuel",
    "recycling_centres": "/Usager/Json/ObtenirStatistiqueApportsMensuel",
}
