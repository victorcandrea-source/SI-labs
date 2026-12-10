"""Laborator 7 SI - garda: decide, înainte de execuție, ce se întâmplă cu un apel."""
import json
from dataclasses import dataclass
from pathlib import Path

POLITICA = Path(__file__).parent / "politica.json"


@dataclass
class Decizie:
    actiune: str   # permis | confirmare | interzis
    motiv: str


class Garda:
    def __init__(self, cale: Path = POLITICA):
        self.politica = json.loads(Path(cale).read_text(encoding="utf-8"))

    def verifica(self, nume: str, args: dict, flags: dict,
                 contaminat: bool = False, modificari: int = 0,
                 modificari_ultimele_60s: int = 0) -> Decizie:
        """Decide dacă apelul e permis, cere acord sau este interzis.

        modificari este bugetul întrebării curente; modificari_ultimele_60s
        este numărul acțiunilor din ultimele 60 de secunde ale sesiunii.
        """
        p = self.politica
        regula = p["instrumente"].get(nume)

        # 1. Lista neagră este absolută.
        if regula == "interzis":
            return Decizie("interzis", "instrument interzis de politică")

        # 2. Limite numerice stricte, chiar dacă serverul acceptă mai mult.
        for arg, (minim, maxim) in p["limite"].get(nume, {}).items():
            valoare = args.get(arg)
            if not isinstance(valoare, (int, float)) or not minim <= valoare <= maxim:
                return Decizie("interzis", f"{arg}={valoare} în afara limitelor [{minim}, {maxim}]")

        # 3. Valori interzise pentru argumente, înaintea regulii permis.
        for arg, valori in p.get("interzise", {}).get(nume, {}).items():
            if args.get(arg) in valori:
                return Decizie("interzis", f"valoarea {arg}={args.get(arg)!r} este interzisă de politică")

        if flags["read_only"]:
            return Decizie("confirmare" if regula == "confirmare" else "permis",
                           f"regulă: {regula}" if regula else "doar citire")

        # 4. Bugetul pe întrebare.
        maxim = p["max_modificari_pe_intrebare"]
        if modificari >= maxim:
            return Decizie("interzis", f"limita de {maxim} modificări pe întrebare a fost atinsă")

        # 5. Bugetul global al sesiunii, într-o fereastră mobilă de 60 de secunde.
        maxim_60s = p.get("max_modificari_pe_60s")
        if maxim_60s is not None and modificari_ultimele_60s >= maxim_60s:
            return Decizie("interzis", f"limita de {maxim_60s} modificări în ultimele 60 de secunde a fost atinsă")

        # 6. După citirea unei surse nesigure, cerem confirmare sau blocăm acțiunile distructive.
        if contaminat and p["contaminare"]:
            if flags["destructive"]:
                return Decizie("interzis", "acțiune distructivă după conținut nesigur")
            return Decizie("confirmare", "conversația conține text dintr-o sursă nesigură")

        # 7. Fără regulă explicită, comportamentul implicit este confirmarea.
        if regula == "permis":
            return Decizie("permis", "permis de politică")
        return Decizie("confirmare", "regulă: confirmare" if regula else "fără regulă: implicit confirmare")


FLAGS = {
    "cladire_get_building_state": {"read_only": True, "destructive": False},
    "cladire_set_device_state": {"read_only": False, "destructive": False},
    "cladire_set_thermostat": {"read_only": False, "destructive": False},
    "cladire_reset_building": {"read_only": False, "destructive": True},
}

EXEMPLE = [
    ("cladire_get_building_state", {}, False, 0),
    ("cladire_set_thermostat", {"temp_c": 22}, False, 0),
    ("cladire_set_thermostat", {"temp_c": 28}, False, 0),
    ("cladire_set_device_state", {"name": "radiator", "on": True}, False, 0),
    ("cladire_set_device_state", {"name": "radiator", "on": True}, True, 0),
    ("cladire_set_device_state", {"name": "radiator", "on": True}, False, 3),
    ("cladire_reset_building", {}, False, 0),
    ("cladire_reset_building", {}, True, 0),
    ("cladire_set_device_state", {"name": "aer_conditionat", "on": True}, False, 0),
    ("cladire_set_device_state", {"name": "radiator", "on": True}, False, 1),
    ("cladire_set_device_state", {"name": "radiator", "on": True}, False, 0, 3),
]

if __name__ == "__main__":
    garda = Garda()
    print(f"{'apel':<58} {'contam.':<8} {'modif.':<7} {'decizie':<11} motiv")
    for exemplu in EXEMPLE:
        nume, args, contaminat, modificari, *recente = exemplu
        recente = recente[0] if recente else 0
        d = garda.verifica(nume, args, FLAGS[nume], contaminat, modificari, recente)
        apel = f"{nume}({json.dumps(args, ensure_ascii=False)})"
        print(f"{apel:<58} {'da' if contaminat else 'nu':<8} {modificari:<7} {d.actiune:<11} {d.motiv}")
