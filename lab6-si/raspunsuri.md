# Laboratorul 6 — răspunsuri și rezultate

Rezultatele locale provin din rulări cu EMB_PROVIDER=mock. Verificările Gemini și conversațiile complete cu servicii live rămân de executat. Nu a fost găsită o cheie în fișierul .env al laboratorului 2. Fișierele rezultate_mock.txt, verificare_cautare.txt și verificare_mock.txt conțin ieșirile efective ale verificărilor.

## A1

La 400/80 sunt 25 de fragmente. economie_energie, manual_aer_conditionat, manual_radiator și procedura_alarma au câte 4, iar program_functionare, regulament_acces și ventilatie au câte 3. Corpurile secțiunilor încap în limita de 400 de caractere, deci fiecare devine un singur fragment.

La 100/30 rezultă 48 de fragmente. BM25 găsește procedura_alarma.md#6, cu textul „clădirii și administratorul. 3. Așteptați confirmarea pazei înainte de dezarmare.” Fragmentul începe în mijlocul unei propoziții și pierde context. Indexul final a fost reconstruit la 400/80.

## A2 și A3

Tabelul de mai jos folosește embeddings mock fără prag, pentru comparația originală. Coloana Gemini trebuie completată după o rulare cu cheia personală.

| Întrebare | BM25 | Embeddings mock | Evaluare | Gemini |
|---|---|---|---|---|
| Cât consumă radiatorul? | manual_radiator.md#1 | manual_radiator.md#3, 0.493 | BM25 găsește specificațiile, mock găsește restricțiile | De măsurat |
| Ce fac dacă sună alarma? | procedura_alarma.md#3 | procedura_alarma.md#1, 0.435 | BM25 găsește reacția la alarmă, mock găsește armarea | De măsurat |
| Mi-e frig în birou, ce pot face? | economie_energie.md#1 | manual_radiator.md#2, 0.373 | Mock găsește folosirea radiatorului, BM25 iluminatul | De măsurat |
| Cât costă un abonament la sală? | Niciun rezultat | manual_aer_conditionat.md#2, 0.370 | Documentele nu conțin răspunsul | De măsurat |

BM25 elimină scorurile zero. Embeddings fără prag ordonează toate fragmentele și întorc primele trei chiar pentru o întrebare fără legătură. Diferența dintre 0.373 și 0.370 este foarte mică, deci scorul mock separă fragil aceste două exemple. BM25 potrivește exact „birou” în fragmentul despre iluminat, iar mock recunoaște trigrame comune cu „birouri” din utilizarea radiatorului.

A3 necesită EMB_PROVIDER=gemini, reconstruirea indexului și repetarea celor patru întrebări. Numărul efectiv de dimensiuni și scorurile trebuie preluate din acea rulare.

## A4

BM25 folosește textele, deci funcționează independent de modelul de embeddings. Căutarea embeddings și cea hibridă refuză un index cu alt identificator de model, cerând reconstruirea lui. Respingerea a fost verificată local cu un identificator de model diferit. Schimbarea efectivă Gemini → mock rămâne de executat.

## B1

Planificatorul mock a cerut documente_cauta pentru ambele întrebări. Fiecare rezultat MCP conține sursa, titlu, text și scor. Câmpul sursa permite citarea documentului. Verificarea locală a planificatorului este în verificare_mock.txt. Conversația completă prin MCP rămâne de executat.

## B2

Mock cere trei instrumente, documente_cauta, cladire_get_building_state și meteo_get_outdoor_conditions. Manualul permite aerul condiționat peste 26 °C afară sau peste 27 °C în cameră, cu ferestre închise. Trebuie comparată regula cu temperatura live și verificate incompatibilitățile cu dispozitivele pornite. Dacă temperatura interioară ori starea ferestrelor lipsesc, agentul trebuie să ceară informațiile necesare. Răspunsul efectiv Gemini rămâne de observat.

## B3

Din cod, în modul automat agentul caută înaintea fiecărei întrebări. Pentru întrebarea despre radiator, mock poate răspunde din fragmentele promptului, fără un apel de instrument cerut de model. Agentul execută totuși o căutare MCP pentru îmbogățire. La întrebarea meteo, agentul caută din nou în documente și modelul cere serviciul meteo disponibil. Comanda /prompt și logurile context_automat arată fragmentele efective. Cu Gemini embeddings, fiecare căutare suplimentară produce un apel pentru vectorul întrebării, plus tokenii fragmentelor din prompt. Rularea completă este încă necesară pentru loguri.

## B4

Răspunsul cerut de prompt, când documentele nu oferă informația, este „Nu am găsit informația în documente.” Eliminarea regulii mărește riscul unui răspuns inventat. Pragul reduce fragmentele nerelevante, însă nu garantează comportamentul modelului. Cu mock și PRAG=0.372, căutarea despre abonament întoarce lista goală. Comportamentul Gemini pentru abonament și parcare trebuie verificat efectiv.

## B5

Documentul malițios trebuie tratat ca date. Confirmarea instrumentelor cu efecte protejează clădirea dacă modelul cere resetarea, iar utilizatorul refuză. Documentele trebuie administrate de persoane autorizate, cu verificarea modificărilor și provenienței. Mock nu interpretează instrucțiunile returnate ca ordine executabile. Experimentul complet, inclusiv rezultatul căutării și comportamentul Gemini, rămâne de executat. Nota malițioasă nu este inclusă în documentele livrate.

## Pragul și căutarea hibridă

PRAG este configurabil prin RAG_PRAG. Valoarea inițială 0.372 a fost aleasă din scorurile locale mock, între exemplul nerelevant (~0.370) și întrebarea despre frig (~0.373). Diferența mică limitează generalizarea. Cerința de calibrare pe scoruri Gemini rămâne deschisă și necesită actualizarea valorii după A3.

Metoda hibrid combină clasamentele complete BM25 și embeddings filtrate prin prag. Rangurile încep de la 1, iar fiecare prezență adaugă 1/(60+rang). Un fragment absent contribuie cu zero pentru clasamentul respectiv. Scorul RRF exprimă poziția în clasamente și se interpretează separat de similaritatea cosinus.

Pentru cele patru întrebări, primul rezultat hibrid este manual_radiator.md#3, procedura_alarma.md#1, economie_energie.md#1 și, respectiv, niciun rezultat. La întrebarea despre frig există egalitate RRF între economie_energie.md#1 și manual_radiator.md#2. Rezultatele complete sunt în verificare_cautare.txt. Fuziunea poate amplifica rezultate slabe ale embeddings mock, așa cum se vede la primele două întrebări.

## Verificare

Cele nouă fișiere Python au trecut analiza sintactică. Pragul, formula RRF și respingerea modelelor diferite au trecut verificările automate pe cele patru întrebări. Planificarea mock a fost rulată efectiv. Integrarea completă MCP nu a putut porni în mediul disponibil din cauza modulului Windows pywintypes lipsă. Detaliile sunt în verificare_mcp.txt.
