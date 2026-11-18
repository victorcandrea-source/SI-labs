"""Chatbot în linia de comandă, cu memorie.
Rulare: python chat.py             (istoric cu fereastră glisantă)
        python chat.py --rezumat   (istoric cu rezumat)
        python chat.py --lazy      (serviciile se descoperă la cerere, ca în Lab. 4)"""
import asyncio
import sys

from openai import APIConnectionError, APIStatusError

from agent_mem import AgentMemorie


def cere_acord(nume: str, args: dict, distructiv: bool) -> bool:
    eticheta = " [DISTRUCTIV]" if distructiv else ""
    raspuns = input(f"  ? Agentul vrea să ruleze {nume}({args}){eticheta}. Permiteți? [d/N] ")
    return raspuns.strip().lower() in ("d", "da", "y", "yes")


def afiseaza_istoric(agent: AgentMemorie):
    ture = sum(1 for m in agent.messages if m["role"] == "user")
    print(f"  {len(agent.messages)} mesaje, {ture} ture | mod: {agent.istoric}")
    print(f"  rezumat: {agent.rezumat or '(gol)'}")


def afiseaza_memoria(agent: AgentMemorie):
    if not agent.memorie.amintiri:
        print("  (memoria pe termen lung este goală)")
    for a in agent.memorie.amintiri:
        print(f"  [{a['id']}] {a['text']}  ({a['creat']})")


async def main():
    mod = "lazy" if "--lazy" in sys.argv else "eager"
    istoric = "rezumat" if "--rezumat" in sys.argv else "fereastra"
    async with AgentMemorie(confirm=cere_acord, mode=mod, istoric=istoric) as agent:
        print(f"Furnizor: {agent.provider} | model: {agent.model} | istoric: {agent.istoric}")
        print(f"Servicii conectate: {', '.join(agent.clients) or '-'}")
        print(f"Amintiri în {agent.memorie.fisier.name}: {len(agent.memorie.amintiri)}")
        print(f"Fișier de log: {agent.log.path}")
        print("Comenzi: /istoric, /memorie, /uita <id>, /reset, /iesire\n")
        while True:
            try:
                text = input("Tu: ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if text == "/iesire":
                break
            if text == "/reset":
                agent.reset()
                print("(conversație nouă: istoricul și rezumatul s-au șters, memorie.json a rămas)")
                continue
            if text == "/istoric":
                afiseaza_istoric(agent)
                continue
            if text == "/memorie":
                afiseaza_memoria(agent)
                continue
            if text.startswith("/uita"):
                id_ = text.removeprefix("/uita").strip()
                print("  șters" if agent.memorie.sterge(id_) else f"  nu există amintirea {id_!r}")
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
