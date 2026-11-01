"""Prints the value for the SEASON_SECRETS variable (Railway) and secret (GitHub Actions).

    cd backend && python pack_secrets.py

It bundles every answer key in private/ into one compressed line.
"""
from app.config import Settings
from app.seasons import pack_secrets

if __name__ == "__main__":
    print(pack_secrets(Settings().secrets_dir))
