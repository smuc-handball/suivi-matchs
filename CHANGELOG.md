# Historique

## V2.3 (28 déc. 2026)
- Accueil : les tuiles prennent la hauteur de leur contenu (plus de grands blancs sur les tuiles U9 et U11).
- Accueil : résultat du dernier match écrit en toutes lettres (Gagné, Perdu, Nul) devant le score.
- Mise à jour quotidienne : le passage automatique de GitHub (souvent en retard de plusieurs heures) sert de rattrapage s'il n'y a pas eu de collecte complète dans la journée.
- Fin de match : surveillance dès 1h15 après le coup d'envoi (au lieu de 1h45), et déclenchements supplémentaires le week-end (12h52, 15h52, 18h52, 21h52).
- Workflows GitHub : actions/checkout v5 et setup-python v6 (fin de Node.js 20).

## V2.2 (20 déc. 2026)
- Accueil : titre « Carnet de saison », en-tête compact, favori sur fond clair.
- Scores dans l'ordre officiel partout (l'équipe qui reçoit d'abord), gagnant en noir ou souligné.
- Retour des seniors (N3, Honneur Territorial, 1re Division) sur le site public : pages et récits.
- Nouvelles équipes : U11 Standard (championnat classé), U11 Confirmés, U11 Débutants et U9 (plateaux : date, lieu, adversaires, scores quand ils sont publiés).

## V2.1 (20 décembre 2026, après-midi)

- « Mon équipe » : cœur cliquable/décliquable sur chaque équipe (accueil et page équipe), choix explicite.
- Carte « Dernier match » le week-end, score à la mi-temps, partage du score en image.
- « La course au classement » : 2 équipes devant / 2 derrière, dernier résultat et prochain match, phrase « ce que ça change pour nous », choc direct.
- Récits de match automatiques pour toutes les équipes jeunes, tirés de la feuille de match officielle (fil du score, 3 lignes par mi-temps, chiffres d'équipe, archive). Aucun nom de joueur.
- Espace coachs (lien discret, non référencé) : 9 équipes dont les seniors, matchs par week-end, une carte de stats par équipe.
- Mise à jour en fin de match (vérification toutes les 15 min, collecte seulement si un score manque).

## V2.0 (20 décembre 2026)

- Refonte complète : un seul modèle de page pour les 6 équipes jeunes (U13 Pré-Excellence, U13 Standard, U15 Pré-Excellence, U15 Inter-Départemental, U18 Inter-Départemental, U18 Standard).
- Équipes seniors retirées.
- Nouveau design aux couleurs du blason : prochain match mis en avant, compte à rebours, itinéraire, ajout à l'agenda, calendrier .ics auquel on peut s'abonner, équipe favorite, mode sombre.
- Accueil « tous les matchs », trié par prochain match.
- Le moteur est maintenant dans le dépôt (`scripts/`) et tourne via GitHub Actions, une fois par jour à 18h (environ 9 requêtes FFHandball par jour, aucun appel à une IA).
- Source unique : FFHandball (données structurées).
- Fin des tâches planifiées sur la VM Hermes.
- L'ancienne URL `smuc-handball/` redirige vers l'accueil.

## V1 (sept. à déc. 2026)

- Page U15 Pré-Excellence générée par l'agent Hermes (VM), plus des mini-pages par équipe (source HandStats).
