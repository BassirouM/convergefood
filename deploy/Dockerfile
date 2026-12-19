# Image de production de ConvergeFood.
# Non construite sur l'ordinateur de démonstration : à valider par l'équipe informatique.
# Construire depuis la racine du projet : docker build -f deploy/Dockerfile -t convergefood .
FROM python:3.14-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# postgresql-client fournit pg_dump, dont la commande « sauvegarder » a besoin (même version majeure que la base).
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --create-home --home-dir /srv/convergefood convergefood

WORKDIR /srv/convergefood/app
COPY requirements.lock.txt ./
RUN python -m pip install -r requirements.lock.txt

COPY . .
RUN mkdir -p instance staticfiles \
    && chown -R convergefood:convergefood /srv/convergefood

USER convergefood
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD ["python", "deploy/sante.py"]
ENTRYPOINT ["sh", "deploy/demarrer.sh"]
