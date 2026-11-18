"""Laborator 5 SI - memoria pe termen scurt: funcții pentru istoricul conversației.

Funcții simple, fără model și fără rețea, deci se pot testa singure: python istoric.py
Agentul (agent_mem.py) le folosește înaintea fiecărei întrebări.
"""

PROMPT_REZUMAT = (
    "Rezumă conversația de mai jos în cel mult 5 propoziții, în limba română. Păstrează "
    "faptele utile mai târziu: dispozitive, valori, decizii, preferințe. Nu adăuga nimic nou."
)


def imparte(messages: list[dict], max_turns: int) -> tuple[list[dict], list[dict]]:
    """Împarte istoricul în (mesaje vechi, mesaje păstrate), înaintea unei întrebări noi.

    O tură începe la un mesaj "user" (ca în Laboratorul 2). Păstrăm întregi ultimele
    max_turns - 1 ture, pentru că a max_turns-a este întrebarea care urmează.
    messages[0] (promptul de sistem) rămâne mereu în lista păstrată.
    """
    pastrate = max(max_turns, 1) - 1
    starts = [i for i, m in enumerate(messages) if m["role"] == "user"]
    if len(starts) <= pastrate:
        return [], messages
    taiere = starts[len(starts) - pastrate] if pastrate else len(messages)
    return messages[1:taiere], messages[:1] + messages[taiere:]


def transcriere(vechi: list[dict], rezumat_anterior: str = "") -> str:
    """Textul trimis modelului pentru rezumat: rezumatul anterior + turele care ies din istoric."""
    linii = [f"Rezumatul anterior: {rezumat_anterior}"] if rezumat_anterior else []
    for m in vechi:
        if m["role"] == "user":
            linii.append(f"Utilizator: {m['content']}")
        elif m["role"] == "assistant" and m.get("content"):
            linii.append(f"Asistent: {m['content']}")
        elif m["role"] == "tool":
            linii.append(f"Rezultat instrument: {m['content'][:300]}")
    return "\n".join(linii)


if __name__ == "__main__":
    conversatie = [
        {"role": "system", "content": "prompt"},
        {"role": "user", "content": "Cât consumă radiatorul în 3 ore?"},
        {"role": "assistant", "content": "4,5 kWh."},
        {"role": "user", "content": "Care e tariful acum?"},
        {"role": "assistant", "content": "0,97 lei/kWh."},
    ]
    vechi, pastrate = imparte(conversatie, max_turns=2)
    print("vechi:", len(vechi), "mesaje | păstrate:", len(pastrate), "mesaje")
    print(transcriere(vechi))
