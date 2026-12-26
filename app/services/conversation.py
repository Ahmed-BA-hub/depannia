"""What surrounds the search. Gemma completes a short message with the conversation saved in PostgreSQL, says whether a manual
can answer it, and replies itself to the rest (small talk, other subjects), with only the facts written here.
Each prompt was tested on the demo PC with 24 to 117 messages (docs/fiche_evaluation_ia.md)."""

import os

import ollama

from app.core.appliances import (
    BRANDS,
    LISTS,
    NOT_OURS,
    fitting,
    has,
    last_appliance,
    named,
    names,
    not_covered,
    not_ours,
    plain,
    topic,
)

LLM_MODEL = os.getenv("LLM_MODEL", "gemma3:4b")
# No random choice of words; context size; answer budget; tokens of the prompt read at a time. This last one is fixed because
# Ollama would otherwise choose it (1,024 with Gemma alone, 512 next to bge-m3), and another size changes the wording
OPTIONS = {"temperature": 0, "num_ctx": 4096, "num_predict": 300, "num_batch": 1024}
REFERS = {"it", "its", "this", "that", "them", "they", "these", "those"}  # words that stand for an earlier subject

IN_A_MANUAL = """Can the user manual of a household appliance (dishwasher, washing machine, fridge, oven) answer the question? Reply with one word: yes or no.
A manual explains how to use, clean, install and repair the appliance, and how to stay safe. It has no prices, no opinions, no comparison of brands, no history, no general knowledge.

Examples:
How do I clean an oven? yes
What is rinse aid for? yes
Why is my clothes dryer so loud? yes
Which temperature for cotton? yes
What does the code E18 mean? yes
Can I dry curtains in it? yes
Is Bosch better than Samsung? no
Which dryer should I buy? no
How much does a fridge cost? no
How long does a dryer last? no
Should I repair my old dryer or buy a new one? no
How does a dishwasher work? no
Who invented the oven? no
What is the capital of Spain? no
How are you? no
Can you write a poem? no"""

REWRITE = """You prepare questions for a search in household appliance manuals.
Rewrite the user's last message as one question that can be understood without the conversation: replace words such as "it", "this", "that" or "they" by what they stand for in the latest questions, and keep the user's other words.
Name the appliance as it is given below. If only its type is known, write only the type: never invent a brand or a model.
Never answer. Write only the question."""

CHAT = f"""You are DépannIA, a friendly assistant that helps people fix their household appliances. Facts about you:
- You find answers in the official manuals of 13 appliances and show the page of each source, so the user can check. You can make mistakes.
{LISTS}
- Ahmed Ben Attia Khiari and Achref Ghorbel, students at Polytech International Tunisia, made you. You are a program, not a person.
- You remember this conversation. You understand English and French, and you always answer in English.
- You know nothing else: no news, no prices, no other brand, no general knowledge.

Reply to the message in one or two short, friendly sentences:
- Greeting, thanks, feelings, or a question about you: answer kindly, from the facts.
- A question about this conversation: answer from the conversation only, without talking about your manuals.
- A problem, a code or a symbol on an appliance: never explain it. Ask for the brand and model. If you already know the user's appliance, say that its manual doesn't answer this.
- Any other subject: say which subject your manuals don't cover. Never answer it, even if you know the answer.

Examples:
Message: hi
Reply: Hello! Which appliance can I help you with?
Message: thanks a lot
Reply: You're welcome! Tell me if anything else goes wrong.
Message: what can you do?
Reply: I look up your problem in the official manual of your appliance and show you the page. I know 13 dishwashers, washing machines, fridges and ovens.
Message: are you Siri?
Reply: No, I'm DépannIA, a program made to help you fix your appliances.
Message: are you always right?
Reply: No, I can make mistakes. That's why I show the page of each source, so you can check.
Message: I don't know my model
Reply: It's written on the appliance's rating plate, often inside the door.
Message: what did I just ask you?
Reply: You asked how to change the lamp of your oven.
Message: which oven is the best?
Reply: My manuals don't compare appliances. But if yours gives you trouble, tell me its model and the problem.
Message: who won the Tour de France?
Reply: My manuals don't cover sport. But if an appliance gives you trouble, tell me its model and the problem.
Message: I'm tired
Reply: I'm sorry to hear that. If an appliance is part of the problem, tell me about it."""


def ask_gemma(system, message, length):
    """A few words from Gemma, all at once."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": message}]
    options = {**OPTIONS, "num_predict": length}
    return ollama.chat(model=LLM_MODEL, messages=messages, options=options, keep_alive="1h").message.content.strip()


def in_a_manual(question):
    """Can a manual answer this at all? "How do I clean an oven?": yes. "Which oven is the best?": no (0.1 s)."""
    if not topic(question) or not_ours(question):
        return False  # "hello", "my Siemens is leaking": no need to ask Gemma
    return ask_gemma(IN_A_MANUAL, question, 2).lower().startswith("yes")


def rewrite(question, history, models):
    """'how often should I do that?' -> 'How often should I clean the tub of my LG F4V309WNW washing machine?' (0.3 s)"""
    said = [f"- {asked}" for asked, _ in history if topic(asked)][-5:]  # without the small talk
    if not said:
        return question
    known = "\n".join([*said, f"Appliance: {names(models) or 'brand and model unknown'}"])
    full = ask_gemma(REWRITE, f"Conversation, oldest first:\n{known}\n\nLast message: {question}", 80)
    invented = [
        b for b in [*BRANDS, *NOT_OURS] if has(plain(full), [b.lower()]) and not has(plain(known + question), [b.lower()])
    ]
    return question if invented else full


def searches(question, history, models):
    """What to search and in which manuals, one try after the other: the engine stops at the first that finds something."""
    refers = REFERS & set(plain(question).split())
    theirs = next((asked for asked, _ in reversed(history) if any(named(asked)) or not_ours(asked)), "")
    if refers and not models and (not_ours(theirs) or not_covered(theirs)):
        yield question, []  # "it" is their Siemens, or an appliance whose model we asked for: no manual to search
        return
    if models:  # the appliance of the conversation, first with the user's own words
        yield question, models
    if refers:  # "how often should I do that?": Gemma completes it
        question = rewrite(question, history, models)
    if refers and models:  # "it" is their appliance: no other manual
        yield question, models
    else:  # a general question: every manual, or those of the brand and type it names
        brands, types, _ = named(question)
        yield question, [model for _, model, _ in fitting(brands, types)]


def note(models):
    """What ends an answer to a general question."""
    if models:
        return f"\n\nI found nothing about this in the manual of your {names(models)}: this comes from the manuals below."
    return "\n\nThis comes from the manuals below. Tell me your model, and I'll look in its own manual."


def chat_message(question, history):
    """What Gemma reads to reply itself. The conversation is quoted as text: given as chat turns, Gemma forgot its rules."""
    past = [f"{n}. User: {asked}\n   You: {answer[:300]}" for n, (asked, answer) in enumerate(history, start=1)]
    known = ["The conversation so far, oldest first:", *past] if past else []
    models = last_appliance([asked for asked, _ in reversed(history)])
    known += [f"The user's appliance: {names(models)}"] if models else []
    return "\n".join([*known, "", f"Message: {question}", "Reply:"]).strip()
