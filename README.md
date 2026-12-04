# Cocoyico

Cocoyico est un bot Discord personnalisé qui permet d'enregistrer et gérer des notes (appelées "tags" dans le bot).

## Fonctionnalités principales

- Tags **propres à chaque serveur**, stockés en SQLite (`tags.sqlite3`)
- Création, affichage, modification, renommage et suppression de tags
- **Permissions** : un tag ne peut être modifié, renommé ou supprimé que par son
  auteur ou par un modérateur (permission *Gérer les messages*)
- Aucun tag ne peut notifier `@everyone`, un rôle ou un membre
- Liste paginée, quel que soit le nombre de tags

## Installation

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

Le token du bot est lu dans la variable d'environnement `COCOYICO_TOKEN`, ou à
défaut dans `secrets.json` à la racine du projet :

```json
{ "cocoyico_token": "Votre_Token_Ici" }
```

Dans le portail développeur Discord, seul l'intent privilégié
**Message Content** est nécessaire.

**Migration** : au premier lancement, un ancien `tags.json` est importé
automatiquement (renommé ensuite en `tags.json.imported`). Ces tags historiques
restent visibles sur tous les serveurs ; un serveur peut les remplacer par sa
propre version avec `;tagedit` (modérateurs).

## Lancement

```bash
python cocoyico.py
```

## Commandes

| Commande | Effet |
|---|---|
| `;tag <titre>` | Affiche le contenu d'un tag |
| `;taglist` | Liste les tags du serveur |
| `;addtag <titre>` | Crée un tag (le bot demande ensuite le contenu) |
| `;tagedit <titre>` | Modifie un tag (auteur ou modérateur) |
| `;tagrename <ancien> <nouveau>` | Renomme un tag sans jamais en écraser un autre |
| `;removetag <titre>` | Supprime un tag (auteur ou modérateur) |
| `;help` | Affiche l'aide |
| `;server_list` | Liste des serveurs (propriétaire du bot uniquement) |

## Tests

```bash
pip install -r requirements-dev.txt
flake8 cocoyico.py tags_store.py tests/ && pytest -q
```

## État du projet

Version 1.0.1 — les fonctionnalités décrites ci-dessus sont livrées.
Aucun ticket fonctionnel ouvert ; les mises à jour de dépendances sont automatisées par Renovate.

