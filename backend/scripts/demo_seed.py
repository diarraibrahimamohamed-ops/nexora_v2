#!/usr/bin/env python3
"""Démonstration N3XORA en une commande — passe de préparation idempotente.

Ce script ne touche jamais la base directement : il n'utilise que l'API HTTP
publique de la plateforme. Une réussite prouve donc que la pile complète
(nginx -> FastAPI -> PostgreSQL, schéma créé au démarrage) est réellement
opérationnelle, et pas seulement qu'un processus Python a démarré.

Ce qu'il fait, dans l'ordre :
  1. attend que /health réponde (l'API applique son schéma au démarrage) ;
  2. crée le compte de démonstration `demo@nexora.test` (ou se connecte s'il
     existe déjà) ;
  3. vérifie que les données de référence livrées par infra/postgres/init.sql
     sont visibles (ligands validés, profils de recherche) ;
  4. crée une étude de recherche de démonstration si le compte n'en a aucune ;
  5. affiche un récapitulatif avec les URL à ouvrir.

Aucune revendication scientifique n'est produite ici : le script ne génère ni
résultat de docking, ni score HSA, ni conclusion biologique.

Exécution (depuis la racine du dépôt) :
    make demo
ou directement :
    docker compose --env-file .env.demo -f docker-compose.yml \\
        -f docker-compose.demo.yml --profile demo run --rm demo-seed
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE_URL = os.environ.get("N3XORA_BASE_URL", "http://api:8000").rstrip("/")
PUBLIC_URL = os.environ.get("N3XORA_PUBLIC_URL", "http://localhost:8080")
EMAIL = os.environ.get("DEMO_USER_EMAIL", "demo@nexora.test")
USERNAME = os.environ.get("DEMO_USER_NAME", "demo")
PASSWORD = os.environ.get("DEMO_USER_PASSWORD", "")

STUDY_NAME = "Démonstration — criblage phytochimique Sahel (jeu de référence)"
STUDY_PROFILE = "plasmodium_falciparum_sahel_v1"


class SeedError(RuntimeError):
    """Échec explicite d'une étape de la démonstration."""


def _request(
    method: str,
    path: str,
    payload: dict | None = None,
    token: str | None = None,
    timeout: int = 20,
) -> tuple[int, dict]:
    """Appelle l'API et renvoie (code HTTP, corps JSON). Ne lève pas sur 4xx/5xx."""
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    request = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            return response.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(body) if body else {}
        except json.JSONDecodeError:
            parsed = {"raw": body[:500]}
        return exc.code, parsed
    except urllib.error.URLError as exc:
        raise SeedError(f"API injoignable sur {BASE_URL}{path} : {exc.reason}") from exc


def wait_for_health(attempts: int = 40, delay: float = 3.0) -> None:
    """Attend que l'API réponde. Le schéma est appliqué pendant le démarrage."""
    last_error = "aucune tentative"
    for attempt in range(1, attempts + 1):
        try:
            status, body = _request("GET", "/health", timeout=5)
            if status == 200 and body.get("status") == "ok":
                print(f"[1/5] API prête après {attempt} tentative(s) : {json.dumps(body)}")
                return
            last_error = f"HTTP {status} {body}"
        except SeedError as exc:
            last_error = str(exc)
        print(f"      … attente de /health ({attempt}/{attempts}) : {last_error}")
        time.sleep(delay)
    raise SeedError(f"/health n'a jamais répondu correctement. Dernier état : {last_error}")


def ensure_user() -> str:
    """Crée le compte de démonstration puis renvoie un jeton d'accès."""
    status, body = _request(
        "POST",
        "/api/v1/auth/register",
        {"username": USERNAME, "email": EMAIL, "password": PASSWORD},
    )
    if status == 201:
        print(f"[2/5] Compte de démonstration créé : {EMAIL}")
    elif status == 400:
        # Déjà présent : la démo doit rester rejouable sans nettoyage manuel.
        print(f"[2/5] Compte de démonstration déjà présent : {EMAIL}")
    else:
        raise SeedError(f"Création du compte impossible (HTTP {status}) : {body}")

    status, body = _request("POST", "/api/v1/auth/login", {"email": EMAIL, "password": PASSWORD})
    if status != 200 or not body.get("access_token"):
        raise SeedError(f"Connexion impossible (HTTP {status}) : {body}")
    print("[2/5] Connexion réussie, jeton JWT obtenu.")
    return body["access_token"]


def check_reference_data(token: str) -> dict:
    """Vérifie que les données livrées par init.sql sont bien chargées."""
    status, body = _request("GET", "/api/v1/ligands?limit=5", token=token)
    if status != 200:
        raise SeedError(f"Lecture des ligands impossible (HTTP {status}) : {body}")
    ligands_total = body.get("total", 0)

    status, profiles = _request("GET", "/api/v1/research/profiles", token=token)
    if status != 200:
        raise SeedError(f"Lecture des profils de recherche impossible (HTTP {status}) : {profiles}")
    profile_list = profiles.get("profiles") or []
    profile_ids = [p.get("id") for p in profile_list]

    if not ligands_total:
        raise SeedError(
            "Aucun ligand validé en base : infra/postgres/init.sql n'a pas été appliqué. "
            "Relancer avec un volume neuf : make demo-reset"
        )
    if not profile_list:
        raise SeedError("Aucun profil de recherche chargé : le jeu de fixtures est incomplet.")

    print(
        f"[3/5] Données de référence visibles : {ligands_total} ligands validés, "
        f"{len(profile_list)} profils de recherche."
    )
    return {"ligands_total": ligands_total, "profile_ids": profile_ids}


def ensure_study(token: str) -> tuple[int, bool]:
    """Crée une étude de démonstration si le compte n'en a aucune."""
    status, body = _request("GET", "/api/v1/research/studies", token=token)
    if status != 200:
        raise SeedError(f"Lecture des études impossible (HTTP {status}) : {body}")
    studies = body.get("studies") or []
    if studies:
        print(f"[4/5] Étude de démonstration déjà présente : #{studies[0].get('id')}")
        return int(studies[0]["id"]), False

    status, body = _request(
        "POST",
        "/api/v1/research/studies",
        {
            "name": STUDY_NAME,
            "disease": "malaria",
            "pathogen": "Plasmodium falciparum",
            "country_focus": "Mali",
            "region_scope": "Sahel",
            "objective": (
                "Démonstration technique : parcourir le cycle de vie d'une étude "
                "(création, profil de recherche figé, revue des preuves) sans lancer "
                "de calcul scientifique."
            ),
            "hypothesis": None,
            "profile_id": STUDY_PROFILE,
        },
        token=token,
    )
    if status not in (200, 201):
        raise SeedError(f"Création de l'étude impossible (HTTP {status}) : {body}")
    study = body.get("study") or {}
    print(f"[4/5] Étude de démonstration créée : #{study.get('id')} « {STUDY_NAME} »")
    return int(study["id"]), True


def main() -> int:
    if not PASSWORD:
        raise SeedError("DEMO_USER_PASSWORD manquant : exécuter backend/scripts/prepare_demo_env.py et charger .env.demo.local.")
    print("N3XORA — préparation de la démonstration")
    print(f"  API interne   : {BASE_URL}")
    print(f"  URL publique  : {PUBLIC_URL}")
    print()

    wait_for_health()
    token = ensure_user()
    reference = check_reference_data(token)
    study_id, created = ensure_study(token)

    status, me = _request("GET", "/api/v1/auth/me", token=token)
    if status != 200:
        raise SeedError(f"Le jeton obtenu ne peut pas lire /auth/me (HTTP {status}) : {me}")

    print("[5/5] Jeton validé sur /api/v1/auth/me.")
    print()
    print("Démonstration prête.")
    print(f"  Front + API      : {PUBLIC_URL}")
    print(f"  Swagger / OpenAPI: {PUBLIC_URL}/docs")
    print(f"  Santé            : {PUBLIC_URL}/api/v1/health")
    print()
    print("  Compte de démonstration")
    print(f"    e-mail   : {EMAIL}")
    print("    mot de passe : consulter DEMO_USER_PASSWORD dans .env.demo.local (non affiché dans les logs)")
    print()
    print(f"  Étude          : #{study_id}{' (créée)' if created else ' (existante)'}")
    print(f"  Ligands validés: {reference['ligands_total']}")
    print(f"  Profils dispo. : {', '.join(str(p) for p in reference['profile_ids'])}")
    print()
    print("  La démonstration ne calcule aucun score de docking, aucune analyse HSA et")
    print("  aucune annotation LC-MS/MS : elle prouve que la plateforme répond, pas")
    print("  qu'une hypothèse biologique est vérifiée.")
    print()
    print("  Arrêt : make demo-down")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SeedError as error:
        print(f"\nÉCHEC DE LA DÉMONSTRATION : {error}", file=sys.stderr)
        sys.exit(1)
