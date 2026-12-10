"""Laborator 8 SI - mecanismele de robustețe, fără agent și fără MCP.

    reincearca()   - reîncearcă o operație care a eșuat temporar, cu pauze tot mai lungi
                     (exponential backoff) și o parte aleatoare (jitter);
    cu_timeout()   - nu așteaptă la nesfârșit: după N secunde renunță (TimeoutError);
    Intrerupator   - circuit breaker: după mai multe eșecuri la rând nu mai apelează serviciul
                     o vreme, ca să nu piardă timp (și să nu-l încarce) cu apeluri sortite eșecului;
    valideaza()    - verifică argumentele propuse de model după schema JSON a instrumentului,
                     ÎNAINTE de a le trimite serverului.
Valorile implicite stau în robustete.json.

Test fără servicii și fără model: python robust.py
"""
import asyncio
import json
import random
import time
from pathlib import Path

CONFIG = Path(__file__).parent / "robustete.json"


def citeste_config(cale: Path = CONFIG) -> dict:
    return json.loads(Path(cale).read_text(encoding="utf-8"))


# ---------- 1. Reîncercarea cu backoff ----------

async def reincearca(operatie, incercari: int = 3, pauza_initiala: float = 0.5,
                     e_temporara=lambda e: True, la_reincercare=None):
    """Rulează `operatie()` (o funcție async) de cel mult `incercari` ori.
    Reîncearcă DOAR erorile temporare (e_temporara(e) == True); o eroare permanentă
    (de exemplu argumente greșite) s-ar repeta identic, deci iese imediat.
    Pauza: pauza_initiala * 2^k, înmulțită cu un factor aleator între 0,5 și 1,5 (jitter),
    ca o mulțime de clienți să nu reîncerce toți în aceeași clipă."""
    for incercare in range(1, incercari + 1):
        try:
            return await operatie()
        except Exception as e:
            if not e_temporara(e) or incercare == incercari:
                raise
            pauza = pauza_initiala * 2 ** (incercare - 1) * random.uniform(0.5, 1.5)
            if la_reincercare:
                la_reincercare(incercare, e, pauza)
            await asyncio.sleep(pauza)


# ---------- 2. Timeout ----------

async def cu_timeout(operatie, secunde: float):
    """Așteaptă cel mult `secunde`; altfel ridică TimeoutError (și anulează operația)."""
    return await asyncio.wait_for(operatie(), timeout=secunde)


# ---------- 3. Întrerupătorul (circuit breaker) ----------

class Intrerupator:
    """Trei stări:
        închis        - apelurile trec normal; numărăm eșecurile la rând;
        deschis       - după `prag` eșecuri la rând: refuzăm imediat, fără să apelăm serviciul;
        semi-deschis  - după `pauza` secunde lăsăm UN apel de probă: reușit -> închis, eșuat -> deschis.
    """

    def __init__(self, prag: int = 2, pauza: float = 30, la_schimbare=None):
        self.prag, self.pauza, self.la_schimbare = prag, pauza, la_schimbare
        self.stare, self.esecuri, self.deschis_la = "închis", 0, 0.0

    def _schimba(self, stare: str):
        if stare != self.stare:
            self.stare = stare
            if self.la_schimbare:
                self.la_schimbare(stare)

    def permite(self) -> bool:
        if self.stare == "deschis" and time.monotonic() - self.deschis_la >= self.pauza:
            self._schimba("semi-deschis")
        return self.stare != "deschis"

    def ramas(self) -> float:
        """Câte secunde mai stă deschis."""
        return max(0.0, self.pauza - (time.monotonic() - self.deschis_la))

    def succes(self):
        self.esecuri = 0
        self._schimba("închis")

    def esec(self):
        self.esecuri += 1
        if self.stare == "semi-deschis" or self.esecuri >= self.prag:
            self.deschis_la = time.monotonic()
            self._schimba("deschis")


# ---------- 4. Validarea argumentelor ----------

TIPURI = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict,
          "array": list, "null": type(None)}


def _valoare(camp: str, v, schema: dict) -> str | None:
    """Prima problemă a unei valori față de schema ei (subsetul JSON Schema folosit de serverele noastre)."""
    if "anyOf" in schema:   # de exemplu „întreg sau null”
        if all(_valoare(camp, v, s) for s in schema["anyOf"]):
            return _valoare(camp, v, schema["anyOf"][0])
        return None
    tip = schema.get("type")
    if tip == "integer" and isinstance(v, float) and v.is_integer():
        v = int(v)                          # 3.0 este acceptat ca întreg (ca pe server)
    if tip and (not isinstance(v, TIPURI[tip]) or (isinstance(v, bool) and tip in ("integer", "number"))):
        return f"{camp}={json.dumps(v, ensure_ascii=False)} trebuie să fie de tipul {tip}"
    if "enum" in schema and v not in schema["enum"]:
        return f"{camp}='{v}' nu este o valoare permisă (valori posibile: {', '.join(map(str, schema['enum']))})"
    if "minimum" in schema and v < schema["minimum"]:
        return f"{camp}={v} este sub minimul {schema['minimum']}"
    if "maximum" in schema and v > schema["maximum"]:
        return f"{camp}={v} depășește maximul {schema['maximum']}"
    if "exclusiveMinimum" in schema and v <= schema["exclusiveMinimum"]:
        return f"{camp}={v} trebuie să fie mai mare decât {schema['exclusiveMinimum']}"
    return None


def valideaza(args: dict, schema: dict) -> list[str]:
    """Lista problemelor (goală = argumente valide)."""
    probleme = [f"lipsește argumentul obligatoriu '{c}'" for c in schema.get("required", []) if c not in args]
    proprietati = schema.get("properties", {})
    for camp, v in args.items():
        if camp not in proprietati:
            if schema.get("additionalProperties") is False:
                probleme.append(f"argument necunoscut '{camp}' (permise: {', '.join(proprietati) or 'niciunul'})")
            continue
        p = _valoare(camp, v, proprietati[camp])
        if p:
            probleme.append(p)
    return probleme


# ---------- Demonstrație: python robust.py ----------

class ServiciuFals:
    """Un „serviciu” care eșuează de `esecuri` ori, apoi răspunde; durata fiecărui apel: `durata` s."""

    def __init__(self, esecuri: int = 0, durata: float = 0.0):
        self.esecuri, self.durata, self.apeluri = esecuri, durata, 0

    async def __call__(self):
        self.apeluri += 1
        await asyncio.sleep(self.durata)
        if self.apeluri <= self.esecuri:
            raise ConnectionError(f"apelul {self.apeluri}: conexiune întreruptă")
        return f"răspuns la apelul {self.apeluri}"


SCHEMA_TERMOSTAT = {"type": "object", "additionalProperties": False, "required": ["temp_c"],
                    "properties": {"temp_c": {"type": "number", "minimum": 10, "maximum": 30}}}
SCHEMA_DISPOZITIV = {"type": "object", "additionalProperties": False, "required": ["name", "on"],
                     "properties": {"name": {"type": "string", "enum": ["lampa_led", "radiator", "ventilatie"]},
                                    "on": {"type": "boolean"}}}


async def demo():
    cfg = citeste_config()
    random.seed(8)   # pauzele aleatoare sunt aceleași la fiecare rulare
    t0 = time.monotonic()
    ceas = lambda: f"{time.monotonic() - t0:5.2f} s"
    afis = lambda i, e, p: print(f"  {ceas()}  încercarea {i} a eșuat ({e}); aștept {p:.2f} s")

    print(f"1. Reîncercare: serviciul pică de 2 ori (incercari={cfg['incercari']}, "
          f"pauza_initiala_s={cfg['pauza_initiala_s']})")
    try:
        r = await reincearca(ServiciuFals(esecuri=2), cfg["incercari"], cfg["pauza_initiala_s"], la_reincercare=afis)
        print(f"  {ceas()}  reușit: {r}")
    except ConnectionError as e:
        print(f"  {ceas()}  renunț: {e}")

    print(f"\n2. Timeout (timeout_s={cfg['timeout_s']})")
    for durata in (0.5, 5):
        t0 = time.monotonic()
        try:
            r = await cu_timeout(ServiciuFals(durata=durata), cfg["timeout_s"])
            print(f"  serviciu de {durata} s: {r} după {ceas()}")
        except TimeoutError:
            print(f"  serviciu de {durata} s: TimeoutError după {ceas()}")

    print(f"\n3. Întrerupătorul: serviciu căzut (prag_circuit={cfg['prag_circuit']}, pauză scurtată la 1 s)")
    cazut = ServiciuFals(esecuri=10**6)
    c = Intrerupator(cfg["prag_circuit"], pauza=1, la_schimbare=lambda s: print(f"          -> circuitul devine {s}"))
    for i in range(1, 7):
        if i == 5:
            print("          (așteptăm 1,1 s; între timp serviciul își revine)")
            await asyncio.sleep(1.1)
            cazut.esecuri = 0
        if not c.permite():
            print(f"  apel {i}: refuzat imediat, fără să contactăm serviciul (circuit {c.stare})")
            continue
        try:
            await cazut()
            print(f"  apel {i}: reușit")
            c.succes()
        except ConnectionError:
            print(f"  apel {i}: eșuat ({c.esecuri + 1} la rând)")
            c.esec()
    print(f"  serviciul a fost contactat de {cazut.apeluri} ori din 6")

    print("\n4. Validarea argumentelor propuse de model")
    for schema, args in [(SCHEMA_TERMOSTAT, {"temp_c": 22}), (SCHEMA_TERMOSTAT, {"temp_c": "douăzeci"}),
                         (SCHEMA_TERMOSTAT, {"temp_c": 35}), (SCHEMA_TERMOSTAT, {"grade": 22}),
                         (SCHEMA_DISPOZITIV, {"name": "lampa", "on": True}),
                         (SCHEMA_DISPOZITIV, {"name": "radiator", "on": "da"})]:
        print(f"  {json.dumps(args, ensure_ascii=False):<32} -> {valideaza(args, schema) or 'valid'}")


if __name__ == "__main__":
    asyncio.run(demo())
