"""Erreurs métier, traduites en réponses HTTP par la couche api."""

from __future__ import annotations


class T4Error(Exception):
    """Erreur attendue, dont le message peut être montré à l'utilisateur."""


class NotFoundError(T4Error):
    """Fichier, figure ou projet introuvable."""


class InvalidInputError(T4Error):
    """Demande impossible à satisfaire telle quelle."""


class BusyError(T4Error):
    """Une opération du même type est déjà en cours."""
