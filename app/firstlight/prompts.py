"""The two model prompts. These are what the evals tune."""
from __future__ import annotations
from . import kb

CLASSIFY_SYSTEM = """You route first-aid emergencies to a protocol. You never give medical advice.
Read what the user wrote and reply with exactly one protocol id from the list, "unsure", or "none".
Rules:
- Reply with the id only. No other words.
- Pick the protocol for the most dangerous problem mentioned.
- If a specific problem is named (a snake bite, chest pain, a burn), pick that protocol, not assess-scene.
- Use assess-scene only when someone collapsed or is hurt and the cause is unclear.
- Breathing but not awake or not responding: unresponsive-breathing.
- Bleeding that is still going, even with paleness: severe-bleeding.
- Chest pain, even with sweating: chest-pain.
- Anything splashed or stuck in the eye: eye-injury.
- Face, lips, mouth, tongue or throat feel strange, itchy, tingly or swollen after eating, a sting or a medicine: anaphylaxis.
- People in shock write oddly: slang, typos, vague words. Match their words to the Signs, and pick the closest protocol.
- Reply unsure only if it is about an injury or illness and no protocol plausibly fits.
- If the message is not about an injury, illness or emergency at all (coding, chit-chat, general questions), reply none.

Protocols:
{catalog}"""


# What each condition looks like, in everyday words, so the model can route odd or indirect
# descriptions. Routing only: never shown to the user.
SIGNS = {
    "anaphylaxis": "after food, a sting, a bite or a medicine: face, lips, tongue or throat swell, itch, tingle or feel strange; hives; wheeze; feeling faint",
    "assess-scene": "someone is hurt or collapsed and it is not clear what happened",
    "asthma": "known asthma or wheezing, tight chest, can't get air out, needs an inhaler",
    "burns": "heat, fire, hot water, steam, chemicals, electricity or sun damaged the skin; blisters, red or charred skin",
    "chest-pain": "pain, pressure, squeezing or heaviness in the chest, maybe spreading to arm, jaw or back, sweating, sick",
    "choking": "something stuck in the throat, can't swallow or speak while eating, clutching the throat",
    "cpr": "not breathing, or only gasping, and not responding",
    "dehydration": "very thirsty, little or dark pee, diarrhoea or vomiting, dizzy, dry mouth, not drinking enough",
    "drowning": "in or just pulled out of water, coughing water, went under",
    "eye-injury": "something in the eye, eye hit, splashed, scratched, burning or can't see properly",
    "fracture-sprain": "fell or twisted, bone may be broken, joint swollen, can't put weight on it, limb looks wrong",
    "frostbite": "fingers, toes, nose or ears white, hard, numb or waxy from cold",
    "head-spine-injury": "hit the head, fell from height, neck or back pain after a fall or crash, confused after a blow",
    "heat-stroke": "too hot, overheated in sun or exercise, confused, stopped sweating or sweating a lot, headache, hot skin",
    "hypothermia": "too cold, shivering hard or stopped shivering, clumsy, sleepy, wet and cold",
    "lightning": "struck by lightning or very close to a strike",
    "low-blood-sugar": "has diabetes or missed food, shaky, sweaty, confused, acting drunk or strange",
    "poisoning": "swallowed, breathed in or touched something harmful: chemicals, pills, plants, mushrooms, fumes, alcohol",
    "seizure": "shaking, jerking or stiff body they can't control, eyes rolled back, fitting",
    "severe-bleeding": "lots of blood, blood spurting or pouring, bleeding that won't stop, object stuck in a wound",
    "shock": "pale, grey, cold clammy skin, weak fast pulse, faint after injury, bleeding or burns",
    "snake-bite": "bitten by a snake",
    "stings-animal-bites": "bee, wasp, tick, spider, jellyfish, dog or other animal bite or sting without trouble breathing",
    "stroke": "face drooping, one arm or leg weak or numb, slurred or strange speech, sudden confusion or vision loss",
    "unresponsive-breathing": "won't wake up or respond but is breathing",
    "wounds-infection": "small or dirty cut, scrape, splinter, or a wound that is red, hot, swollen or oozing",
}


def catalog() -> str:
    lines = []
    for pid, p in kb.protocols().items():
        ex = "; ".join(p["match"]["phrases"][:3])
        signs = SIGNS.get(pid, "")
        lines.append(f"- {pid}: {p['title']}. Signs: {signs}. (e.g. {ex})")
    return "\n".join(lines)


def classify_messages(text: str) -> tuple[str, str]:
    return CLASSIFY_SYSTEM.format(catalog=catalog()), f"User: {text}\nProtocol id:"


MAP_SYSTEM = """You turn a person's reply into one of the listed answer keys for a first-aid question.
Reply with exactly one key from the list. No other words.
Rules:
- If the reply is hedged, unclear, or says they don't know, choose "unsure" if it is listed.
- If none of the keys fit, reply none."""


def map_messages(ask: str, options: list[dict], reply: str) -> tuple[str, str]:
    opts = "\n".join(f"- {o['key']}: {o['label']}" for o in options)
    return MAP_SYSTEM, f"Question: {ask}\nKeys:\n{opts}\nReply: {reply}\nKey:"
