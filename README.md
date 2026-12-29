# Ecocito pour Home Assistant

Intégration personnalisée [Home Assistant](https://www.home-assistant.io/) pour le portail usager [Ecocito](https://www.ecocito.com/), utilisé par de nombreuses collectivités françaises pour la gestion des déchets : levées de bacs, apports en points d'apport volontaire, passages en déchèterie, équipements, factures.

> [!WARNING]
> Projet en début de développement : les statistiques de levées et d'apports et les factures sont lues. Les équipements ne le sont pas encore.

## Installation

### Avec HACS

[![Ouvrir le dépôt Ecocito dans HACS sur votre Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Cohozen&repository=ha-ecocito&category=integration)

1. Cliquez sur le bouton ci-dessus, ou recherchez **Ecocito** dans HACS.
2. Téléchargez l'intégration, puis redémarrez Home Assistant.

### Manuellement

Copiez le dossier `custom_components/ha_ecocito` dans le dossier `custom_components` de votre configuration Home Assistant, puis redémarrez.

## Configuration

[![Ajouter l'intégration Ecocito à votre Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ha_ecocito)

Cliquez sur le bouton ci-dessus, ou allez dans **Paramètres → Appareils et services → Ajouter une intégration → Ecocito**, puis renseignez :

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

Le capteur **Dernière facture** donne le montant en euros de la dernière facture de collecte des déchets, avec la période facturée en attribut. Un second capteur donne la dernière facture de déchèterie, si le compte en a au moins une.

Les types de déchets sont lus sur le portail de votre collectivité. Seuls ceux qui ont au moins un événement dans l'historique du compte ont un capteur. Les données sont relues toutes les 6 heures.

### Historique

Au démarrage, l'intégration remonte l'historique du compte année par année, jusqu'à la première année sans aucun événement. Chaque mois est enregistré dans les statistiques à long terme de Home Assistant, qui ne sont jamais purgées.

Pour l'afficher, ajoutez une carte **Graphique de statistiques** et choisissez les statistiques « Ecocito … », avec une période **Mois** ou **Année** et le type **Variation**.

Les statistiques sont mensuelles : l'historique ne garde pas la date exacte de chaque levée.

### Factures

Le total facturé de chaque année est enregistré dans les statistiques à long terme, en euros, à la date du 1er janvier : une statistique pour la collecte des déchets, une autre pour la déchèterie si le compte a au moins une facture de ce type. Pour l'afficher, ajoutez une carte **Graphique de statistiques** avec la statistique « Ecocito … collection invoices », la période **Année** et le type **Variation**.

- L'année est celle de la période facturée, pas celle de l'émission. Une période est souvent facturée l'année suivante : le total d'une année peut rester incomplet, ou à 0 €, jusqu'au début de la suivante.
- La remontée s'arrête à la première année sans facture qui précède les événements du compte.
- Le portail n'indique pas si une facture est payée : le capteur ne donne pas un montant à payer.
- Les numéros de facture ne sont ni lus ni enregistrés, et les PDF ne sont pas téléchargés.
- Si la page des factures est absente ou illisible sur votre portail, seuls les capteurs de factures deviennent indisponibles. La raison est écrite dans les journaux.

### Poids et coût

Le poids et le coût des passages en déchèterie n'ont pas de capteur. Sur le portail testé, le poids vaut toujours 1 tonne et le coût toujours 0 €, quel que soit le passage. Si votre portail affiche de vraies valeurs, ouvrez un ticket avec un export de diagnostics.

### Diagnostics

**Paramètres → Appareils et services → Ecocito**, puis **Télécharger les diagnostics** dans le menu du compte. Le fichier contient les types de déchets, les nombres mensuels, le mois des derniers événements, le nombre de factures par an et la forme de leur période (« 9999 - 9er semestre »), ainsi que les quantités et les montants des passages en déchèterie récents (20 au plus).

Il ne contient ni le nom du portail, ni l'adresse e-mail, ni le mot de passe, ni les numéros de badge, ni les lieux, ni les dates exactes, ni les numéros et montants des factures.

## Confidentialité

L'intégration ne contacte que `https://<portail>.ecocito.com`. Les identifiants sont stockés par Home Assistant dans sa configuration locale et ne sont envoyés à aucun autre service.

Si vous ouvrez un ticket, joignez l'export de diagnostics, mais ni identifiants, ni export HAR, ni capture contenant votre adresse ou vos numéros de badge.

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
