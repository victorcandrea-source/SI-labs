# Laboratorul 8 — răspunsuri și temă

> Valorile de timp de mai jos sunt estimări/intervale: reîncercările folosesc jitter aleator. Comportamentul exact al modelului real se completează după rularea cu cheia Gemini.

## A1. Mecanismele

1. Prima pauză este 0,25–0,75 s (`0,5 × 0,5…1,5`); a doua este 0,5–1,5 s (`1 × 0,5…1,5`). Jitter-ul aleator evită ca mulți clienți să reîncerce simultan.
2. Apelul serviciului care durează 5 s este anulat după timeout-ul de 2 s.
3. În demonstrația cu întrerupător, serviciul este contactat de 4 ori din 6: două eșecuri inițiale, o probă reușită după pauză și încă un apel reușit. Fără circuit breaker ar fi contactat de 6 ori, inclusiv în perioada când eșecul era deja previzibil.
4. Serverul poate valida schema și limitele argumentelor. Validarea în agent oferă feedback clar înaintea apelului de rețea și îi permite modelului să corecteze valorile; timeout-ul, retry-ul, circuitul, cache-ul și escaladarea sunt protecții suplimentare la client.

## A2. Schimbarea parametrilor

| Parametru temporar | Ce se schimbă |
|---|---|
| `incercari: 2` | Serviciul demo eșuează la primele două încercări, deci nu mai ajunge la a treia încercare reușită. Se așteaptă doar prima pauză înainte de renunțare. |
| `timeout_s: 6` | Apelul de 5 s se termină cu succes, în loc să fie oprit la 2 s. Apelurile lente țin agentul blocat mai mult. |
| `prag_circuit: 4` | Sunt permise patru eșecuri consecutive înainte de deschiderea circuitului, în loc de două; întrerupătorul contactează serviciul mai des înainte să refuze apeluri. |

Parametrii au fost păstrați la valorile inițiale după comparație.

## A3. Temporar sau permanent?

- **(a) HTTP 503 Gemini:** temporară; merită reîncercată cu backoff, serverul poate reveni.
- **(b) `ToolError` pentru `temp_c` peste limită:** permanentă pentru aceleași argumente; trebuie corectată valoarea, nu repetat apelul.
- **(c) `All connection attempts failed`:** eroare de conectivitate, potențial temporară; se poate reîncerca prudent, cu limită și backoff.
- **(d) HTTP 401:** permanentă până la corectarea autentificării; retry-ul nu repară cheia invalidă.
- **(e) timeout la `cladire_reset_building`:** nu se poate ști doar din timeout dacă resetarea s-a executat; serverul poate să fi aplicat-o înainte să se piardă răspunsul. Nu o reîncercăm automat. Verificăm starea cu instrumentul read-only `cladire_get_building_state` și consultăm logul/serverul.

## B1. Defecte temporare

Prima întrebare reușită încălzește cache-ul pentru apelul de vreme. Cu defectul `intermitent`, următorul apel de citire are trei încercări: primele două eșuează, a treia reușește; pauzele sunt în intervalele 0,25–0,75 s și 0,5–1,5 s. Când serviciul devine `cazut`, apelul încearcă de trei ori, apoi folosește valoarea bună din cache, marcată ca veche. Circuitul a înregistrat un singur eșec logic în acel moment.

Dacă serviciul este oprit imediat după pornirea chatului, cache-ul este gol. După cele trei încercări, agentul transmite modelului o eroare clară despre indisponibilitatea serviciului; nu are o valoare veche de oferit. Cache-ul se golește la repornirea chatului.

## B2. Serviciul lent și circuitul

`meteo lent` face ca fiecare încercare să depășească timeout-ul de 2 s. Primul apel de prognoză face trei încercări cu backoff; al doilea apel identic face același lucru și atinge pragul de două eșecuri logice, deschizând circuitul. Al treilea apel este refuzat imediat de circuit. Cache-ul nu ajută: prognoza cerută nu a reușit niciodată, deci nu există o valoare bună pentru acea cheie.

Timpul teoretic nominal pentru un apel de citire la timeout este `3 × 2 + 0,5 + 1 = 7,5 s`, plus jitter (până la aproximativ 8,25 s). După `meteo nimic` și expirarea pauzei circuitului, următorul apel trece prin `semi-deschis`; dacă reușește, circuitul revine la `închis`. Aceste schimbări apar în log la evenimentele `circuit`.

## B3. Serviciul oprit cu adevărat

Fără robustețe, conexiunea MCP existentă poate rămâne închisă după oprirea serviciului; simplul fapt că serverul pornește din nou nu repară automat clientul vechi. Cu robustețe, o eroare de transport setează reconectarea. La apelul următor, agentul creează un client MCP nou; după ce serviciul este din nou disponibil, apelul poate reuși. Evenimentul `reconectare` confirmă acest pas în log.

## B4. Instrumente cu efecte

`cladire_set_device_state` este un apel cu efecte, deci în configurația laboratorului se încearcă o singură dată. Dacă serviciul clădirii este căzut, apelul eșuează; nu se reîncearcă și nu există cache pentru o comandă de modificare.

Setarea unei stări explicite (`on=true/false`) este idempotentă, deci repetarea poate fi sigură dacă adnotarea serverului este de încredere și operația nu este distructivă. `reset_building` rămâne distructiv: chiar dacă serverul îl marchează idempotent, nu îl reîncercăm automat, fiindcă timeout-ul nu ne spune dacă resetarea s-a produs și repetarea poate șterge modificări apărute între timp.

## B5. Argumente greșite

Cu robustețe, validarea locală rulează înaintea gărzii. Pentru `name="lampa"`, mesajul enumeră valorile admise; mock-ul corectează la `lampa_led` și cere din nou apelul. Pentru `temp_c=35`, validarea spune că argumentul depășește maximul din schema serverului (30 °C); apelul nici nu ajunge la server sau la gardă. Mock-ul nu are o regulă de auto-corectare pentru depășirea numerică, deci raportează răspuns parțial.

Fără robustețe, `name="lampa"` ajunge la server și primește eroarea lui de schemă; mesajul serverului nu are formatul de enumerare pe care îl recunoaște mock-ul, deci acesta nu corectează. `temp_c=35` este oprit de garda din Lab. 7, care permite doar 18–25 °C. Cu robustețe îl oprește validatorul la limita serverului de 30 °C. Validarea precedă garda ca modelul să primească diagnosticul corect al schemei tehnice, fără a lăsa un apel invalid să consume o decizie sau o permisiune a gărzii.

## B6. Escaladarea și jurnalul

Cu meteo și energie căzute, întrebarea combinată eșuează la ambele servicii. Citirea meteo trece prin trei încercări; citirea energiei eșuează la rândul ei. La al doilea eșec din aceeași întrebare, agentul se oprește și îi spune utilizatorului ce servicii nu au răspuns, ce a reușit să obțină și să verifice `/stare` înainte să reia cererea.

Ordinea așteptată în log este: `intrebare`; pentru fiecare apel, decizia `garda` și evenimentul `apel`; evenimentele `reincercare` pentru citirea meteo; `degradare` pentru fiecare serviciu indisponibil; apoi `escaladare` cu serviciile eșuate și rezultatele obținute. Ordinea exactă a apelurilor urmează apelurile cerute de model.

## B7. Gemini

Nerulat: configurația copiată folosește mock-ul, iar `GEMINI_API_KEY` nu este configurată. Rezultatele pentru prognoza pe 48 de ore și interpretarea valorilor din cache depind de modelul real; se completează după configurarea cheii și rularea comenzilor din cerință. Indiferent de răspunsul modelului, validatorul local trebuie să înregistreze `validare` pentru argumente care depășesc schema și garda/agentul trebuie să indice clar când datele provin din cache sau lipsesc.

## Tema obligatorie — buget de timp

Am adăugat `buget_timp_s: 20` în `robustete.json`. `AgentRobust.ask()` pornește cronometrul cu `time.monotonic()`. Înainte de orice apel nou, `call_tool()` verifică durata; dacă a trecut bugetul, ridică `Escaladare` înainte de validare, gardă sau accesarea serviciului. Agentul oprește bucla, păstrează rezultatele deja obținute și scrie durata, bugetul și motivul în evenimentul `escaladare`.

Pentru o demonstrație sigură și repetabilă cu `/defect meteo lent` și două servicii, păstrați `buget_timp_s: 20`, schimbați temporar `timeout_s` la `8`, reporniți chatul și întrebați „Care e prognoza pe 3 ore și tariful energiei?”. Apelul lent de prognoză poate consuma peste 20 s în cele trei încercări; când modelul cere al doilea serviciu, `call_tool()` trebuie să escaladeze fără să-l execute. Restaurați apoi `timeout_s: 2`. Cu setările implicite, două servicii pot răspunde în mai puțin de 20 s, deci exemplul nu garantează atingerea bugetului pe orice calculator.

## Tema obligatorie — verificarea aplicației practice

| Ce poate eșua | Cum detectează agentul | Reacția | Cum se testează |
|---|---|---|---|
| Modelul propune `temp_c=35` | Validarea față de schema instrumentului | Oprește apelul și trimite limita permisă în mesaj; modelul poate corecta | `apel: cladire_set_thermostat {"temp_c":35}` |
| Serverul meteo nu răspunde | Timeout și erori de conexiune | Reîncearcă citirea, deschide circuitul, folosește cache-ul marcat vechi sau escaladează | `/defect meteo cazut`, apoi întrebare meteo; compară și cu chat repornit, fără cache |
| Serverul răspunde prea lent | `asyncio.wait_for` depășește `timeout_s` | Oprește fiecare încercare la timeout; nu repetă nelimitat | `/defect meteo lent`, cere prognoză și urmărește durata și `reincercare` |
| Serviciul clădirii cade în timpul unei modificări | Eroarea apelului MCP și circuitul serviciului | Nu repetă automat acțiunea cu efecte; comunică eroarea | `/defect cladire cazut`, apoi „Pornește radiatorul” |
| Mai multe servicii eșuează în aceeași cerere | Contorul `max_esecuri_pe_intrebare` | Oprește agentul și prezintă succesele, eșecurile și următorii pași | `/defect meteo cazut`, `/defect energie cazut`, întrebare despre prognoză și tarif |
| O valoare de citire din cache este veche | Vârsta intrării față de `cache_max_s` | O oferă explicit ca valoare veche; nu o prezintă drept actuală | Încălzește cache-ul, apoi oprește serviciul meteo și repetă exact aceeași citire |

## Note despre pregătire și rulare

Au fost copiate `.env`, `.gitignore` și `llm.py` din `lab7-si`; configurația rămâne pe mock. Indexul documentelor a fost copiat din `lab6-si` după ce hash-urile SHA-256 ale tuturor celor șapte documente s-au potrivit. În sesiunea aceasta nu am putut porni executabilul Python al mediului virtual, deși fișierul există, deoarece shell-ul a refuzat lansarea lui („The file cannot be accessed by the system”). Prin urmare, rulările A1/B și Gemini nu au fost executate aici; explicațiile de mai sus sunt deduse din codul laboratorului. Pentru testare locală, din `D:\faculta\lab SI\lab8-si` folosiți `..\.venv\Scripts\python.exe robust.py` și `..\.venv\Scripts\python.exe chat.py`.
## Exercițiile facultative — răspuns conceptual

- **Model de rezervă:** poate îmbunătăți disponibilitatea, dar un model mai slab poate rata instrucțiunile de securitate, inventa date sau propune apeluri greșite. Agentul trebuie să indice clar schimbarea modelului și să păstreze aceleași validări, gardă și limite; fallback-ul nu trebuie să ocolească straturile de siguranță.
- **Retry pentru instrumente idempotente:** pe lângă `readOnlyHint` și `destructiveHint`, clientul trebuie să citească `idempotentHint`. Se poate reîncerca automat numai dacă adnotarea confirmă idempotența și instrumentul nu este distructiv. Un timeout la `reset_building` rămâne fără retry automat deoarece adnotarea distructivă prevalează.