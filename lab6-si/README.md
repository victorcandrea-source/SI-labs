# Laboratorul 6

Implementarea include pragul PRAG configurabil prin RAG_PRAG și metoda hibrid prin Reciprocal Rank Fusion. Ambele sunt disponibile prin MCP, iar index.py compară toate cele trei metode.

Din PowerShell, în folderul proiectului cu mediul virtual activat, rulează aceste comenzi pe rând.

```powershell
cd lab6-si
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python index.py
python index.py "Cât consumă radiatorul?" "Ce fac dacă sună alarma?" "Mi-e frig în birou, ce pot face?" "Cât costă un abonament la sală?"
python chat.py
```

Pentru căutare automată rulează python chat.py --auto. Pentru serviciile live, pornește python start_services.py din lab4-si într-un alt terminal.

Pentru Gemini, configurează cheia în .env și setează EMB_PROVIDER=gemini. Pentru conversații reale setează și LLM_PROVIDER=gemini. Reconstruiește indexul după schimbarea modelului. După A3, alege RAG_PRAG din scorurile reale. Valoarea 0.372 este calibrată doar pe cele patru exemple mock.

raspunsuri.md conține rezultatele locale și marchează experimentele rămase. index.json, .env și logs/ trebuie ignorate de Git.
