"""Laborator 8 SI - agentul robust.

Pornește de la agentul cu gardă din Laboratorul 7 (agent_sigur.py, neschimbat). Garda stă între
model și instrumente și decide CE are voie să se execute. Acum adăugăm un strat între agent și
fiecare serviciu (ServiciuRobust), care decide CUM tratăm un serviciu care nu răspunde:
  - timeout la fiecare apel;
  - reîncercare cu backoff, DOAR pentru instrumentele de citire (repetarea lor nu schimbă nimic);
  - reconectare, dacă legătura cu serverul s-a rupt;
  - întrerupător (circuit breaker) pe serviciu;
  - ultima valoare bună din cache, marcată ca veche (degradare controlată).
În agent:
  - argumentele propuse de model se validează după schema instrumentului, înaintea gărzii;
  - după prea multe eșecuri la o întrebare, agentul se oprește și predă situația omului (escaladare).
Pentru exerciții, defectele se pot simula din chat: /defect meteo lent | intermitent | cazut | nimic.
"""
import asyncio
import json
import time
from types import SimpleNamespace

from fastmcp import Client
from fastmcp.exceptions import ToolError

from agent_rag import SERVER_DOCUMENTE
from agent_sigur import AgentSigur
from robust import Intrerupator, citeste_config, reincearca, valideaza

SYSTEM_ROBUST = (
    " Dacă un serviciu nu răspunde, nu insista: răspunde cu datele pe care le ai și spune clar "
    "ce informație lipsește. Dacă un rezultat este marcat DIN CACHE, spune că valoarea poate fi veche."
)
DEFECTE = ("lent", "intermitent", "cazut")


class DefectSimulat(ConnectionError):
    """Eroare produsă intenționat de simulator (comanda /defect din chat)."""


class ServiciuIndisponibil(Exception):
    pass


def e_temporara(e: Exception) -> bool:
    """ToolError = serverul a răspuns, dar a refuzat apelul (de ex. argumente greșite): o eroare
    PERMANENTĂ, care s-ar repeta identic. Restul (timeout, conexiune) pot trece de la sine."""
    return not isinstance(e, ToolError)


class ServiciuRobust:
    """Înlocuiește clientul MCP al unui serviciu; agentul îl folosește la fel (call_tool, list_tools_mcp)."""

    def __init__(self, agent: "AgentRobust", key: str, client: Client):
        self.agent, self.key, self.client = agent, key, client
        cfg = agent.cfg
        self.circuit = Intrerupator(cfg["prag_circuit"], cfg["pauza_circuit_s"],
                                    la_schimbare=lambda s: agent.log.write("circuit", serviciu=key, stare=s))
        self.cache = {}             # (instrument, argumente) -> (rezultat, momentul)
        self.reconectare = False

    def __getattr__(self, nume):    # orice altceva (list_tools_mcp, __aexit__) merge la clientul real
        return getattr(self.client, nume)

    async def _reconecteaza(self):
        self.reconectare = False
        try:
            await self.client.__aexit__(None, None, None)
        except Exception:
            pass                    # legătura veche este deja ruptă
        url = self.agent.services[self.key].url if self.key in self.agent.services else SERVER_DOCUMENTE
        client = Client(url)
        await client.__aenter__()
        self.client = client
        self.agent.log.write("reconectare", serviciu=self.key)

    async def _o_incercare(self, original: str, args: dict):
        self.incercare += 1
        if self.reconectare:
            await self._reconecteaza()
        defect = self.agent.defecte.get(self.key)
        if defect == "lent":
            await asyncio.sleep(self.agent.cfg["intarziere_lent_s"])
        elif defect == "cazut":
            raise DefectSimulat("conexiune refuzată (defect simulat)")
        elif defect == "intermitent" and self.incercare <= self.agent.cfg["esecuri_intermitent"]:
            raise DefectSimulat(f"conexiune întreruptă la încercarea {self.incercare} (defect simulat)")
        return await self.client.call_tool(original, args)

    async def call_tool(self, original: str, args: dict):
        self.incercare = 0
        if not self.agent.robust:                      # fără robustețe: doar defectele simulate
            return await self._o_incercare(original, args)

        cfg, log, nume = self.agent.cfg, self.agent.log, f"{self.key}_{original}"
        citire = self.agent.flags.get(nume, {}).get("read_only", False)
        cheie = (original, json.dumps(args, sort_keys=True))
        if not self.circuit.permite():
            return self._degradare(nume, cheie, citire, f"circuit deschis încă {self.circuit.ramas():.0f} s")

        def la_reincercare(i, e, pauza):
            if not isinstance(e, (TimeoutError, DefectSimulat)):
                self.reconectare = True                # legătura s-a rupt: o refacem
            log.write("reincercare", serviciu=self.key, nume=nume, incercare=i,
                      eroare=self._text(e), pauza_s=round(pauza, 2))
            print(f"  (încercarea {i} pentru {nume} a eșuat: {self._text(e)}; reîncerc peste {pauza:.1f} s)")

        try:
            rezultat = await reincearca(
                lambda: asyncio.wait_for(self._o_incercare(original, args), cfg["timeout_s"]),
                cfg["incercari"] if citire else 1, cfg["pauza_initiala_s"], e_temporara, la_reincercare)
        except ToolError:
            self.circuit.succes()                      # serverul funcționează; problema e în apel
            raise
        except Exception as e:
            self.reconectare = self.reconectare or not isinstance(e, (TimeoutError, DefectSimulat))
            self.circuit.esec()
            incercari = f"{self.incercare} încercări" if citire else "fără reîncercare: instrument cu efecte"
            return self._degradare(nume, cheie, citire, f"{self._text(e)}; {incercari}")
        self.circuit.succes()
        if citire:
            self.cache[cheie] = (rezultat, time.monotonic())
        return rezultat

    def _text(self, e: Exception) -> str:
        if isinstance(e, TimeoutError):
            return f"timeout după {self.agent.cfg['timeout_s']} s"
        return (str(e) or type(e).__name__)[:120]

    def _degradare(self, nume, cheie, citire, motiv):
        """Serviciul nu a răspuns: ultima valoare bună din cache sau o eroare clară."""
        varsta = time.monotonic() - self.cache[cheie][1] if cheie in self.cache else None
        if citire and varsta is not None and varsta <= self.agent.cfg["cache_max_s"]:
            vechi = self.cache[cheie][0]
            text = "\n".join(b.text for b in vechi.content if hasattr(b, "text"))
            self.agent.log.write("degradare", serviciu=self.key, nume=nume, solutie="cache",
                                 varsta_s=round(varsta), motiv=motiv)
            return SimpleNamespace(structured_content=vechi.structured_content, content=[SimpleNamespace(
                text=f"[DIN CACHE, valoare veche de {varsta:.0f} s; serviciul {self.key} nu răspunde] {text}")])
        self.agent.log.write("degradare", serviciu=self.key, nume=nume, solutie="eroare", motiv=motiv)
        self.agent.ultimul_esec = (nume, motiv)
        raise ServiciuIndisponibil(f"serviciul {self.key} nu răspunde ({motiv}). Nu reîncerca acum; "
                                   "răspunde cu datele pe care le ai și spune ce lipsește")


class Escaladare(Exception):
    pass


class AgentRobust(AgentSigur):
    def __init__(self, confirm=None, mode="eager", auto: bool = False, robust: bool = True):
        self.cfg = citeste_config()
        self.robust = robust
        self.defecte = {}            # serviciu -> lent | intermitent | cazut (comanda /defect)
        self.ultimul_esec = None
        self._inceput_intrebare = time.monotonic()
        super().__init__(confirm=confirm, mode=mode, auto=auto)

    def reset(self):
        super().reset()
        if self.robust:
            self.prompt_baza += SYSTEM_ROBUST
            self.messages[0]["content"] = self.prompt_baza

    # ---------- Fiecare client MCP este înlocuit cu un ServiciuRobust ----------

    def _infasoara(self):
        for key, client in self.clients.items():
            if not isinstance(client, ServiciuRobust):
                self.clients[key] = ServiciuRobust(self, key, client)

    async def descopera(self):
        await super().descopera()
        self._infasoara()

    async def conecteaza(self, key: str) -> list[str]:
        noi = await super().conecteaza(key)
        self._infasoara()
        return noi

    # ---------- Validarea și numărarea eșecurilor ----------

    async def call_tool(self, call, pas: int) -> str:
        if self.robust:
            buget = self.cfg.get("buget_timp_s")
            durata = time.monotonic() - self._inceput_intrebare
            if buget is not None and durata >= buget:
                raise Escaladare(f"bugetul de timp de {buget} s a fost depășit ({durata:.1f} s)")
        nume = call.function.name
        try:
            args = json.loads(call.function.arguments or "{}")
        except json.JSONDecodeError:
            args = None
        if self.robust and isinstance(args, dict) and nume in self.defs:
            probleme = valideaza(args, self.defs[nume]["function"]["parameters"])
            if probleme:
                self.log.write("apel", pas=pas, nume=nume, argumente=args)
                self.log.write("validare", pas=pas, nume=nume, probleme=probleme)
                return self._rezultat(pas, nume, args, f"Argumente invalide pentru {nume}: "
                                      f"{'; '.join(probleme)}. Corectează argumentele și încearcă din nou.", True)

        self.ultimul_esec = None
        rezultat = await super().call_tool(call, pas)   # garda (Lab. 7) și execuția (Lab. 4)
        if self.ultimul_esec:
            self.esecuri.append(self.ultimul_esec)
            if self.robust and len(self.esecuri) >= self.cfg["max_esecuri_pe_intrebare"]:
                raise Escaladare()
        elif not self._ultima_eroare:
            self.reusite.append(nume)
        return rezultat

    def _rezultat(self, pas, nume, args, text, eroare) -> str:
        self._ultima_eroare = eroare     # de reținut pentru numărătoarea de mai sus
        return super()._rezultat(pas, nume, args, text, eroare)

    # ---------- Escaladarea la om ----------

    async def ask(self, text: str) -> str:
        self._inceput_intrebare = time.monotonic()
        self.esecuri, self.reusite = [], []
        try:
            return await super().ask(text)
        except Escaladare as e:
            while self.messages[-1]["role"] != "user":   # elimină pașii neterminați din istoric
                self.messages.pop()
            servicii = sorted({n.split("_")[0] for n, _ in self.esecuri})
            motiv = str(e) or f"{len(self.esecuri)} apeluri au eșuat la această întrebare"
            durata = time.monotonic() - self._inceput_intrebare
            self.log.write("escaladare", motiv=motiv, esecuri=[n for n, _ in self.esecuri],
                           reusite=self.reusite, durata_s=round(durata, 2),
                           buget_s=self.cfg.get("buget_timp_s"))
            linii = [f"(M-am oprit: {motiv}. Am nevoie de ajutor.)",
                     f"Am reușit: {', '.join(self.reusite) or 'nimic'}."]
            linii += [f"Nu am reușit: {n} - {detaliu}." for n, detaliu in self.esecuri]
            if servicii:
                linii.append(f"Ce puteți face: verificați serviciile {', '.join(servicii)} (/stare arată "
                             "circuitele) și repuneți întrebarea peste câteva momente.")
            else:
                linii.append("Ce puteți face: puneți o întrebare mai scurtă sau cereți doar datele esențiale.")
            return self._final("\n".join(linii))