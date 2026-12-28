# SMUC Handball : suivi des matchs

Site : **https://smuc-handball.github.io/suivi-matchs/**

« Carnet de saison » : calendrier, résultats, classement et récits des 13 équipes du SMUC Handball (U9 et U11 en plateaux, U11 Standard, U13, U15, U18, seniors), mis à jour automatiquement chaque jour à 18h à partir du site de la FFHandball. Les équipes en plateaux (`"mode": "plateau"` dans config/teams.json) affichent dates, lieux, adversaires et scores publiés, sans classement.

## Ce que propose le site

- **Une page par équipe**, toutes construites sur le même modèle :
  - le prochain match, avec un compte à rebours, la salle, un bouton « Itinéraire » vers Google Maps et un bouton « Ajouter à l'agenda » ;
  - le bilan (rang, points, V-N-D, différence de buts, forme sur les 5 derniers matchs) ;
  - les matchs à venir, les résultats et le classement complet ;
  - les matchs du brassage de début de saison, repliés par défaut ;
  - un **calendrier auquel on peut s'abonner** (`<équipe>/calendrier.ics`) : Google Agenda le relit tout seul.
- **Accueil = choix de l'équipe** : l'équipe choisie est mémorisée sur le téléphone ; les fois suivantes, le site s'ouvre directement dessus (lien « Équipes » pour revenir).
- **Partager** : envoie le prochain match (date, adversaire, salle, lien) via WhatsApp, SMS…
- **Bannière « Match en direct sur Twitch »** (U15 Pré-Excellence, chaîne `rodsmuc13008`) : la page vérifie la chaîne uniquement pendant la fenêtre d'un match (30 min avant à 3h après), via decapi.me, sans clé ni crédit.
- Mode sombre automatique, installable comme une appli (ajouter à l'écran d'accueil).

- **Récits de match** (`<équipe>/matchs/`) : fil du score, 3 lignes par mi-temps et chiffres d'équipe, générés automatiquement à partir de la feuille de match officielle (`scripts/fdme.py`, `scripts/recit.py`). Aucun nom de joueur n'est enregistré.
- **La course au classement** : les 2 équipes devant et derrière, leur dernier résultat, leur prochain match, l'écart de points et le choc direct.
- **Espace coachs** (`coachs-k7q2m9xv4t/`, non relié au site, non référencé) : toutes les équipes sur une page, avec les stats d'équipe.
- **Mise à jour en fin de match** (`.github/workflows/fin-de-match.yml`) : vérification de 1h15 à 6h après le coup d'envoi, collecte uniquement pour l'équipe dont le match vient de finir et tant que le score n'est pas publié. GitHub la planifie toutes les 15 min mais ne la lance en pratique que 4 à 5 fois par jour ; le week-end, une tâche planifiée Claude la déclenche en plus à 12h52, 15h52, 18h52 et 21h52.

## Comment ça marche

```
FFHandball ──(1x/jour à 18h, GitHub Actions)──> scripts/fetch.py ──> data/*.json
                                                                        │
                                              scripts/build.py <────────┘
                                                     │
                                      pages HTML + .ics ──> GitHub Pages
```

| Élément | Rôle |
|---|---|
| `config/teams.json` | Liste des équipes suivies (compétition, poule, identifiant FFHandball) |
| `scripts/fetch.py` | Collecte les données FFHandball → `data/` |
| `scripts/build.py` | Génère le site à partir de `data/` et `templates/` |
| `templates/base.html`, `assets/` | Gabarit, styles et petits scripts du site |
| `data/` | Données collectées (une fiche par équipe, salles en cache, `meta.json`) |
| `.github/workflows/update.yml` | La tâche planifiée quotidienne |

**Frugalité** : une trentaine de requêtes par jour vers la FFHandball (1 page par compétition, qui contient tous les matchs du club, et 1 page de classement par équipe), plus les feuilles de match des matchs tout juste joués. Les adresses des salles sont mises en cache. Il n'y a aucun appel à une IA : la tâche ne consomme aucun crédit API, et GitHub Actions est gratuit pour un dépôt public.

**Fiabilité** :
- si la FFHandball ne répond pas pour une équipe, ses dernières données sont conservées et les autres équipes sont quand même mises à jour ;
- le passage est alors marqué en échec dans l'onglet *Actions*, et GitHub envoie un e-mail au propriétaire du dépôt ;
- si un match passe entre deux mises à jour, la page affiche tout seule le match suivant comme « prochain match ».

## Opérations courantes

**Lancer une mise à jour à la main** : onglet *Actions* → « Mise à jour quotidienne » → *Run workflow*.

**Nouvelle phase ou nouvelle saison** : la FFHandball change les identifiants de poule. Il faut mettre à jour `config/teams.json` :
1. Sur ffhandball.fr, ouvrir la page de la poule de l'équipe.
2. L'URL a la forme `…/<competition>-<id>/poule-<poule>/…`. Reporter `<competition>-<id>` dans `competitions` et `<poule>` dans l'équipe.
3. L'identifiant `equipe` est dans le lien de l'équipe sur cette même page (`equipe-<id>`).

**Ajouter ou retirer une équipe** : ajouter ou supprimer une ligne dans `teams` de `config/teams.json`.

**Tester en local** :
```bash
python3 scripts/fetch.py && python3 scripts/build.py
python3 -m http.server   # puis ouvrir http://localhost:8000
```

## Feuille de route

Voir [CHANGELOG.md](CHANGELOG.md) pour l'historique. À évaluer mi-janvier 2027 : le délai réel de publication des scores par la FFHandball après les matchs, pour ajuster la mise à jour en fin de match.

Données issues de ffhandball.fr. Compilation non officielle.
