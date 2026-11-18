"""Laborator 5 SI - memoria pe termen lung a agentului: un fișier JSON.

Nu știe nimic despre agent sau despre model: doar păstrează și caută amintiri.

Fiecare amintire are un identificator (m1, m2, ...), un text și data la care a fost creată.
Identificatorii nu se refolosesc: după ștergerea lui m2, următoarea amintire este m3, nu m2.
Căutarea este simplă, lexicală: compară cuvintele întrebării cu cuvintele amintirii.
Rulare de test: python memorie.py
"""
import json
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path

FISIER = Path(__file__).parent / "memorie.json"


def norm(text: str) -> str:
    """Litere mici, fără diacritice (ca în Laboratorul 4)."""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def radacini(text: str) -> set[str]:
    """Primele 5 litere ale fiecărui cuvânt de cel puțin 4 litere.
    Așa, „temperatura", „temperaturii" și „temperatură" se potrivesc între ele."""
    return {c[:5] for c in re.findall(r"[a-z0-9]+", norm(text)) if len(c) >= 4}


def scor(intrebare: str, text: str) -> int:
    """Cât de relevantă este o amintire pentru întrebare: numărul de cuvinte comune.
    Pentru o căutare mai bună (BM25, embeddings) se înlocuiește doar această funcție."""
    return len(radacini(intrebare) & radacini(text))


class Memorie:
    def __init__(self, fisier: Path = FISIER):
        self.fisier = fisier
        self.amintiri: list[dict] = []
        self.ultimul_id = 0   # crește mereu: un id șters nu se refolosește
        if fisier.exists():
            date = json.loads(fisier.read_text(encoding="utf-8"))
            self.amintiri, self.ultimul_id = date["amintiri"], date["ultimul_id"]

    def _salveaza(self):
        # Scriem întâi într-un fișier temporar, apoi îl redenumim: dacă programul se oprește
        # în timpul scrierii, fișierul vechi rămâne întreg.
        tmp = self.fisier.with_suffix(".tmp")
        date = {"ultimul_id": self.ultimul_id, "amintiri": self.amintiri}
        tmp.write_text(json.dumps(date, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, self.fisier)

    def adauga(self, text: str) -> dict:
        text = text.strip()
        for a in self.amintiri:            # nu memorăm de două ori același lucru
            if norm(a["text"]) == norm(text):
                return a
        for amintire in self.amintiri:
            if scor(text, amintire["text"]) >= 3:
                amintire["text"] = text
                self._salveaza()
                return amintire
        self.ultimul_id += 1
        a = {"id": f"m{self.ultimul_id}", "text": text, "creat": datetime.now().isoformat(timespec="seconds")}
        self.amintiri.append(a)
        self._salveaza()
        return a

    def sterge(self, id_: str) -> bool:
        inainte = len(self.amintiri)
        self.amintiri = [a for a in self.amintiri if a["id"] != id_]
        if len(self.amintiri) == inainte:
            return False
        self._salveaza()
        return True

    def cauta(self, intrebare: str, k: int = 3) -> list[dict]:
        """Cele mai relevante k amintiri: cele cu cele mai multe cuvinte comune cu întrebarea."""
        scoruri = [(scor(intrebare, a["text"]), a) for a in self.amintiri]
        scoruri = [(s, a) for s, a in scoruri if s > 0]
        scoruri.sort(key=lambda x: x[0], reverse=True)  # sortarea este stabilă: la egalitate, cele mai vechi
        return [a for _, a in scoruri[:k]]


if __name__ == "__main__":
    m = Memorie(Path(__file__).parent / "memorie-test.json")
    m.adauga("Temperatura mea preferată este 22 de grade.")
    m.adauga("Lucrez în biroul 2.")
    m.sterge("m2")
    m.adauga("Prefer jaluzelele pe jumătate deschise.")  # primește m3, nu m2
    print("Toate:", [(a["id"], a["text"]) for a in m.amintiri])
    print("Caut 'Ce temperatură prefer?':", [a["id"] for a in m.cauta("Ce temperatură prefer?")])
    print("Caut 'Cum e vremea?':", [a["id"] for a in m.cauta("Cum e vremea?")])
    m.fisier.unlink()
