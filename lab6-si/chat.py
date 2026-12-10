"""Chatbot în linia de comandă, cu acces la documentele clădirii.
Rulare: python chat.py           (documentele la cerere: modelul apelează documente_cauta)
        python chat.py --auto    (agentul pune singur fragmentele relevante în prompt)
        python chat.py --lazy    (serviciile din catalog se descoperă la cerere, ca în Lab. 4)"""
import asyncio
import sys

from openai import APIConnectionError, APIStatusError

from agent_rag import AgentRAG


def cere_acord(nume: str, args: dict, distructiv: bool) -> bool:
    eticheta = " [DISTRUCTIV]" if distructiv else ""
    raspuns = input(f"  ? Agentul vrea să ruleze {nume}({args}){eticheta}. Permiteți? [d/N] ")
    return raspuns.strip().lower() in ("d", "da", "y", "yes")


async def main():
    mod = "lazy" if "--lazy" in sys.argv else "eager"
    async with AgentRAG(confirm=cere_acord, mode=mod, auto="--auto" in sys.argv) as agent:
        print(f"Furnizor: {agent.provider} | model: {agent.model} | "
              f"documente: {'automat' if agent.auto else 'la cerere'}")
        print(f"Servicii conectate: {', '.join(agent.clients)}")
        print(f"Fișier de log: {agent.log.path}")
        print("Comenzi: /instrumente, /prompt, /reset, /iesire\n")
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
