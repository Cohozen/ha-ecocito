# Ecocito pour Home Assistant

Intégration personnalisée [Home Assistant](https://www.home-assistant.io/) pour le portail usager [Ecocito](https://www.ecocito.com/), utilisé par de nombreuses collectivités françaises pour la gestion des déchets : levées de bacs, apports en points d'apport volontaire, passages en déchèterie, équipements, factures.

> [!WARNING]
> Projet en début de développement : seules les statistiques de levées et d'apports sont lues pour l'instant. Les équipements et les factures viendront ensuite.

## Installation

### Avec HACS

En attendant l'inclusion dans le catalogue par défaut :

1. Dans HACS, ouvrez le menu ⋮ puis **Dépôts personnalisés**.
2. Ajoutez `https://github.com/Cohozen/ha-ecocito` avec le type **Intégration**.
3. Installez **Ecocito**, puis redémarrez Home Assistant.

### Manuellement

Copiez le dossier `custom_components/ha_ecocito` dans le dossier `custom_components` de votre configuration Home Assistant, puis redémarrez.

## Configuration

**Paramètres → Appareils et services → Ajouter une intégration → Ecocito**, puis renseignez :

| Champ | Description |
| --- | --- |
| Portail | Le sous-domaine de votre collectivité. Pour `https://macommune.ecocito.com`, saisissez `macommune` (l'adresse complète est aussi acceptée). |
| Adresse e-mail | L'identifiant de votre compte usager. |
| Mot de passe | Le mot de passe de votre compte usager. |

Plusieurs comptes peuvent être ajoutés. Si le mot de passe change, Home Assistant propose de le ressaisir sans supprimer l'intégration.

Le domaine de l'intégration est `ha_ecocito`, distinct de celui de l'intégration d'origine (`ecocito`) : les deux peuvent coexister.

## Données

### Capteurs

Chaque compte crée un appareil avec un capteur par type d'événement, compté depuis le 1er janvier :

- levées de bacs, au total et par type de déchet ;
- apports en points d'apport volontaire, au total et par type de déchet ;
- passages en déchèterie.

Trois capteurs donnent aussi la date de la dernière levée, du dernier apport en point d'apport volontaire et du dernier passage en déchèterie.

Les types de déchets sont lus sur le portail de votre collectivité. Seuls ceux qui ont au moins un événement dans l'historique du compte ont un capteur. Les données sont relues toutes les 6 heures.

### Historique

Au démarrage, l'intégration remonte l'historique du compte année par année, jusqu'à la première année sans aucun événement. Chaque mois est enregistré dans les statistiques à long terme de Home Assistant, qui ne sont jamais purgées.

Pour l'afficher, ajoutez une carte **Graphique de statistiques** et choisissez les statistiques « Ecocito … », avec une période **Mois** ou **Année** et le type **Variation**.

Les statistiques sont mensuelles : l'historique ne garde pas la date exacte de chaque levée.

## Confidentialité

L'intégration ne contacte que `https://<portail>.ecocito.com`. Les identifiants sont stockés par Home Assistant dans sa configuration locale et ne sont envoyés à aucun autre service.

Si vous ouvrez un ticket, ne joignez ni identifiants, ni export HAR, ni capture contenant votre adresse ou vos numéros de badge.

## Développement

Les tests tournent dans un conteneur Python 3.14, la version requise par Home Assistant :

```bash
docker run --rm -v "$PWD":/repo -w /repo python:3.14 sh -c "pip install -q -r requirements_test.txt && ruff check . && ruff format --check . && pytest"
```

Les workflows GitHub lancent ces tests, [hassfest](https://developers.home-assistant.io/blog/2020/04/16/hassfest/) et la [validation HACS](https://hacs.xyz/docs/publish/action/) à chaque push.

## Crédits

Ce projet s'inspire de [taptada/ecocito-HA-Integration](https://github.com/taptada/ecocito-HA-Integration), qui a ouvert la voie à l'intégration d'Ecocito dans Home Assistant. Merci à son auteur.

Ecocito est une marque de son éditeur. Ce projet est indépendant et n'est ni affilié ni soutenu par lui.

## Licence

[MIT](LICENSE)
