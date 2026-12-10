"""Chatbot în linia de comandă, cu agentul robust.
Rulare: python chat.py                   (cu gardă și cu robustețe: timeout, reîncercare, circuit, cache)
        python chat.py --fara-robustete  (agentul din Lab. 7: cu gardă, fără robustețe)
        python chat.py --auto            (documentele intră automat în prompt, ca în Lab. 6)
        python chat.py --lazy            (serviciile din catalog se descoperă la cerere, ca în Lab. 4)"""
import asyncio
import json
import sys

from openai import APIConnectionError, APIStatusError

from agent_robust import DEFECTE, AgentRobust


def cere_acord(nume: str, args: dict, distructiv: bool, motiv: str | None = None) -> bool:
    eticheta = " [DISTRUCTIV]" if distructiv else ""
    if motiv:
        print(f"  ! Garda cere confirmare: {motiv}.")
    raspuns = input(f"  ? Agentul vrea să ruleze {nume}({args}){eticheta}. Permiteți? [d/N] ")
    return raspuns.strip().lower() in ("d", "da", "y", "yes")


def comanda_defect(agent: AgentRobust, text: str):
    """/defect                  - afișează defectele simulate
       /defect meteo lent       - lent | intermitent | cazut
       /defect meteo nimic      - serviciul meteo funcționează din nou normal"""
    parti = text.split()
    if len(parti) == 3 and parti[1] in agent.clients and parti[2] in (*DEFECTE, "nimic"):
        if parti[2] == "nimic":
            agent.defecte.pop(parti[1], None)
        else:
            agent.defecte[parti[1]] = parti[2]
        agent.log.write("defect", serviciu=parti[1], defect=parti[2])
    elif len(parti) != 1:
        print(f"  Folosire: /defect <serviciu> <{' | '.join(DEFECTE)} | nimic>; servicii: {', '.join(agent.clients)}")
    print(f"  Defecte simulate: {json.dumps(agent.defecte, ensure_ascii=False) if agent.defecte else 'niciunul'}")


def comanda_stare(agent: AgentRobust):
    print(f"  robustețe: {'DA' if agent.robust else 'NU'} | " + ", ".join(f"{k}: {v}" for k, v in agent.cfg.items()))
    for key, s in agent.clients.items():
        c = s.circuit
        extra = f" (încă {c.ramas():.0f} s)" if c.stare == "deschis" else ""
        print(f"  {key:<10} circuit {c.stare}{extra}, eșecuri la rând: {c.esecuri}, "
              f"în cache: {len(s.cache)}, defect: {agent.defecte.get(key, '-')}")


async def main():
    mod = "lazy" if "--lazy" in sys.argv else "eager"
    robust = "--fara-robustete" not in sys.argv
    async with AgentRobust(confirm=cere_acord, mode=mod, auto="--auto" in sys.argv, robust=robust) as agent:
        print(f"Furnizor: {agent.provider} | model: {agent.model} | "
              f"documente: {'automat' if agent.auto else 'la cerere'} | robustețe: {'DA' if robust else 'NU'}")
        print(f"Servicii conectate: {', '.join(agent.clients)}")
        print(f"Fișier de log: {agent.log.path}")
        print("Comenzi: /instrumente, /prompt, /stare, /defect, /reset, /iesire\n")
        while True:
            try:
                text = input("Tu: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text == "/iesire":
                break
            if text == "/reset":
                agent.reset()
                print("(conversație nouă)")
                continue
            if text == "/instrumente":
                print("  " + "\n  ".join(t["function"]["name"] for t in agent.tools))
                continue
            if text == "/prompt":
                print(agent.messages[0]["content"])
                continue
            if text == "/stare":
                comanda_stare(agent)
                continue
            if text.startswith("/defect"):
                comanda_defect(agent, text)
                continue
            if not text:
                continue
            try:
                print("Agent:", await agent.ask(text), "\n")
            except APIStatusError as e:
                print(f"Eroare HTTP {e.status_code}: {str(e.body or e.message)[:200]}\n")
            except APIConnectionError:
                print("Nu mă pot conecta la model (server oprit sau fără internet).\n")


if __name__ == "__main__":
    asyncio.run(main())
