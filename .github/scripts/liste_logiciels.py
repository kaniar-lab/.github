"""Tient à jour le tableau des logiciels de profile/README.md.

- un dépôt devient public : une ligne est ajoutée (titre de son README, description GitHub) ;
- un dépôt redevient privé, est archivé ou supprimé : sa ligne est retirée ;
- les textes des lignes déjà présentes ne sont jamais réécrits ;
- le lien « Télécharger » suit la présence d'une version publiée.

Pour garder un dépôt public hors du tableau, lui donner le sujet « hors-liste ».
"""
import base64
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ORGA = "kaniar-lab"
README = Path("profile/README.md")
DEBUT, FIN = "<!-- logiciels:debut -->", "<!-- logiciels:fin -->"
ENTETE = ["| Logiciel | Ce qu'il fait | |", "|---|---|---|"]
LIGNE = re.compile(
    r"^\| \*\*\[(?P<nom>.*?)\]\(https://github\.com/" + ORGA + r"/(?P<depot>[\w.-]+)\)\*\* \| (?P<texte>.*) \| .*\|$"
)


def api(chemin):
    """Réponse JSON de l'API GitHub, ou None si la ressource n'existe pas."""
    requete = urllib.request.Request("https://api.github.com/" + chemin)
    requete.add_header("Accept", "application/vnd.github+json")
    if os.environ.get("GITHUB_TOKEN"):
        requete.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    try:
        with urllib.request.urlopen(requete, timeout=30) as reponse:
            return json.load(reponse)
    except urllib.error.HTTPError as erreur:
        if erreur.code == 404:
            return None
        raise


def depots_publics():
    depots, page = [], 1
    while True:
        lot = api(f"orgs/{ORGA}/repos?type=public&per_page=100&page={page}")
        if lot is None:
            sys.exit("Organisation introuvable : README laissé tel quel.")
        depots += lot
        if len(lot) < 100:
            break
        page += 1
    return [
        d for d in depots
        if not (d["private"] or d["archived"] or d["fork"])
        and d["name"] != ".github"
        and "hors-liste" not in d.get("topics", [])
    ]


def cellule(texte):
    return " ".join(texte.split()).replace("|", "\\|")


def titre(depot):
    """Premier titre du README du dépôt, sinon son nom."""
    fiche = api(f"repos/{ORGA}/{depot}/readme")
    if fiche:
        texte = base64.b64decode(fiche["content"]).decode("utf-8", "replace")
        trouve = re.search(r"^#[ \t]+([^\n]+)$|<h1[^>]*>(.*?)</h1>", texte, re.M | re.S | re.I)
        if trouve:
            brut = trouve.group(1) or trouve.group(2)
            propre = html.unescape(re.sub(r"<[^>]+>|!?\[[^\]]*\]\([^)]*\)|[*_`\[\]]", "", brut)).strip()
            if propre:
                return propre
    return depot


def description(depot, nom):
    texte = (depot["description"] or "").strip()
    # « Nom : ce qu'il fait » : le nom est déjà dans la première colonne
    texte = re.sub(r"^" + re.escape(nom) + r"\s*:\s*", "", texte, flags=re.I)
    return texte[:1].upper() + texte[1:]


def tableau(anciennes, depots):
    connus = {d["name"].lower(): d for d in depots}
    lignes = []
    for ancienne in anciennes:
        trouve = LIGNE.match(ancienne)
        if not trouve:
            sys.exit(f"Ligne de tableau non reconnue, README laissé tel quel : {ancienne}")
        depot = connus.pop(trouve["depot"].lower(), None)
        if depot:
            lignes.append((depot["name"], trouve["nom"], trouve["texte"]))
    for depot in sorted(connus.values(), key=lambda d: d["created_at"]):
        nom = titre(depot["name"])
        lignes.append((depot["name"], cellule(nom), cellule(description(depot, nom))))
    sortie = []
    for depot, nom, texte in lignes:
        url = f"https://github.com/{ORGA}/{depot}"
        lien = f"[Télécharger]({url}/releases/latest)" if api(f"repos/{ORGA}/{depot}/releases/latest") else ""
        sortie.append(f"| **[{nom}]({url})** | {texte} | {lien} |")
    return ENTETE + sortie


def main():
    contenu = README.read_text(encoding="utf-8")
    if contenu.count(DEBUT) != 1 or contenu.count(FIN) != 1:
        sys.exit("Repères du tableau introuvables dans profile/README.md.")
    avant, reste = contenu.split(DEBUT)
    milieu, apres = reste.split(FIN)
    anciennes = [l for l in milieu.strip().splitlines() if l.strip() and l not in ENTETE]
    nouveau = avant + DEBUT + "\n\n" + "\n".join(tableau(anciennes, depots_publics())) + "\n\n" + FIN + apres
    if nouveau == contenu:
        print("Déjà à jour.")
    else:
        README.write_text(nouveau, encoding="utf-8")
        print("Tableau mis à jour.")


if __name__ == "__main__":
    main()
