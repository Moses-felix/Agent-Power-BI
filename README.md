# Agent Power BI : interrogez des tableaux de bord en langage naturel

![Power BI](https://img.shields.io/badge/Power%20BI-8%20tableaux-F2C811?logo=data%3Aimage%2Fsvg%2Bxml%3Bbase64%2CPHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHJlY3QgeD0iMyIgeT0iMTIiIHdpZHRoPSI0IiBoZWlnaHQ9IjkiIHJ4PSIxIiBmaWxsPSIjMDAwIi8%2BPHJlY3QgeD0iMTAiIHk9IjciIHdpZHRoPSI0IiBoZWlnaHQ9IjE0IiByeD0iMSIgZmlsbD0iIzAwMCIvPjxyZWN0IHg9IjE3IiB5PSIzIiB3aWR0aD0iNCIgaGVpZ2h0PSIxOCIgcng9IjEiIGZpbGw9IiMwMDAiLz48L3N2Zz4%3D&logoColor=black) ![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-agent%20IA-1C3C3C?logo=langchain&logoColor=white) ![DuckDB](https://img.shields.io/badge/DuckDB-SQL-FFF000?logo=duckdb&logoColor=black) ![pandas](https://img.shields.io/badge/pandas-donn%C3%A9es-150458?logo=pandas&logoColor=white) ![Plotly](https://img.shields.io/badge/Plotly-graphiques-3F4F75?logo=plotly&logoColor=white) ![statsmodels](https://img.shields.io/badge/statsmodels-pr%C3%A9visions-4051B5?logo=scipy&logoColor=white) ![JavaScript](https://img.shields.io/badge/JavaScript-interface-F7DF1E?logo=javascript&logoColor=black) ![Docker](https://img.shields.io/badge/Docker-Render-2496ED?logo=docker&logoColor=white) ![Licence](https://img.shields.io/badge/Licence-MIT-green)

Agent IA (LangGraph + Groq) qui répond aux questions sur 8 tableaux de bord Power BI : actions IA du NASDAQ,
ventes Superstore, cryptomonnaies, analyse boursière, listes de suivi, actualités des marchés, incidence des
cancers en France, CRM d'une entreprise d'électronique.

- Tapez `/` pour choisir un tableau de bord : ses KPI s'affichent, puis posez vos questions.
- L'agent choisit lui-même ses outils : requêtes SQL (DuckDB) sur les données, lecture des mesures DAX du
  modèle Power BI, graphiques Plotly, analyses statistiques.
- Chaque réponse montre les étapes suivies (requêtes SQL comprises).

Démo publique : données figées au 08/12/2026, nombre de questions limité par heure.

Licence : [MIT](LICENSE).
