# Agent Tableaux de bord Power BI : image Docker (Render, Hugging Face Spaces...)
FROM python:3.12-slim

RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user PATH=/home/user/.local/bin:$PATH PYTHONUNBUFFERED=1
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

COPY --chown=user . .

# données figées + site public (une liste de conversations par visiteur, questions limitées par heure)
ENV DONNEES_DEMO=/home/user/app/donnees_demo \
    MODE_PUBLIC=1 \
    AGENT_BASE_CONVERSATIONS=/tmp/conversations.db

# port imposé par l'hébergeur (variable PORT sur Render), 7860 par défaut (Hugging Face)
EXPOSE 7860
CMD uvicorn src.api.serveur:app --host 0.0.0.0 --port ${PORT:-7860} --proxy-headers --forwarded-allow-ips "*"
