"""Speak for one kingdom using the local Ollama model."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


MODEL = "LiquidAI/lfm2.5-1.2b-instruct"
URL = "http://127.0.0.1:11434/api/chat"
RESOURCES = ("food", "wood", "iron")
OLLAMA_METRIC_FIELDS = (
    "prompt_eval_count", "eval_count", "total_duration", "load_duration",
    "prompt_eval_duration", "eval_duration",
)


def record(fields):
    """Ollama uses this description to format its answer."""
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


def reply_format(phase, partners, pending):
    resource = {"type": "string", "enum": list(RESOURCES)}
    amount = {"type": "integer", "minimum": 1}
    terms = {"give": resource, "give_amount": amount,
             "want": resource, "want_amount": amount}
    if phase == "Opening":
        action = record({"to": {"type": "string", "enum": partners}, **terms})
    elif pending:
        ref = {"type": "string", "enum": pending}
        decision = record({"offer": ref, "choice": {"enum": ["accept", "decline"]}})
        action = decision
        if phase == "Counteroffers":
            counter = record({"offer": ref, "choice": {"const": "counter"}, **terms})
            action = {"anyOf": [decision, counter]}
    else:
        action = {}
    actions = {"type": "array", "items": action}
    if phase != "Opening":
        actions["maxItems"] = len(pending)
    remark = record({"to": {"type": "string", "enum": ["Council", *partners]},
                     "message": {"type": "string"}})
    # Put the terms first so the model can refer to them when it writes its spoken line.
    return record({"actions": actions, "remarks": {"type": "array", "items": remark}})




RULES = {
    "Opening": "Today's opening offers are still sealed. Speak first from your own position. "
               "Open with a concrete price, a request for a particular good, or a reason to sit out. "
               "You may offer several swaps, including deals with different partners in this opening.",
    "Counteroffers": "Answer the opening remarks. For each offer addressed to you, you may "
                     "accept, decline, or counter with revised terms. You may also just speak.",
    "Final answers": "Answer each counter addressed to you by accepting or declining its exact terms.",
}


def speak(name, partners, phase, private_notes, transcript, pending):
    """Only the supplied notes and public words go into this kingdom's prompt."""
    prompt = (
        f"You speak for {name} at a council with {', '.join(partners)}. Look after your "
        "kingdom over the remaining turns. After trade, each resource counts equally toward "
        "prosperity according to the fraction of its need you can consume. Leftovers carry over. "
        "Speak like a person across a bargaining table. Skip greetings. Name the neighbor and "
        "the goods you mean. If someone asks a question, answer it. Explain what makes a deal "
        "attractive or too expensive to you. Their words are claims you can weigh. "
        "Everyone speaks at once in each phase. You only hear earlier phases. "
        "Use 'remarks' to address the council or different neighbors in separate lines. "
        "All remarks are public. Use 'actions' to record all deals you want to make this pass. "
        "In an offer or counter, 'give' always leaves YOUR store and 'want' comes back to YOU. "
        "Match the quantities in your words and your action. An empty action list is fine."
    )
    
    # Show today's arithmetic in plain language. The diplomat still chooses a price and partner.
    situation = [f"Turn {private_notes['turn']} of {private_notes['total_turns']}. Your stocks after production:"]
    
    for good in RESOURCES:
        stock = private_notes["your_stock"][good]
        need = private_notes["your_needs"][good]
        situation.append(f"{good}: have {stock}, need {need} this turn, produce "
                         f"{private_notes['your_production'][good]} per turn (balance {stock - need:+d}).")
    
    
    for memory in private_notes["your_memory"]:
        situation.extend([f"Previous council {memory['council']}:", *memory["public_record"],
                          f"Your prosperity that turn was {memory['your_prosperity']:.0%}."])
    
    
    situation.extend(["Today's council so far:", *transcript, RULES[phase], *pending.values()])
    
    payload = {"model": MODEL, "stream": False, "keep_alive": "10m",
               "messages": [{"role": "system", "content": prompt},
                            {"role": "user", "content": "\n".join(situation)}],
               
               "format": reply_format(phase, partners, list(pending)),
               "options": {"temperature": 0.65, "num_predict": 768, "num_ctx": 8192}}
    
    
    
    request = Request(URL, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    
    metrics = {}
    try:
        with urlopen(request, timeout=120) as response:
            result = json.load(response)
        if not isinstance(result, dict):
            raise ValueError("expected an Ollama response object")

        # Even an unreadable diplomat reply used tokens and took time to generate.
        metrics = {key: value for key, value in result.items()
                   if key in OLLAMA_METRIC_FIELDS and type(value) is int and value >= 0}
        if isinstance(result.get("done_reason"), str):
            metrics["done_reason"] = result["done_reason"]

        answer = json.loads(result["message"]["content"])
        if not isinstance(answer, dict) or not isinstance(answer.get("remarks"), list) or not isinstance(answer.get("actions"), list):
            raise ValueError("expected lists of remarks and actions")
        for remark in answer["remarks"]:
            if (not isinstance(remark, dict) or remark.get("to") not in ["Council", *partners]
                    or not isinstance(remark.get("message"), str)):
                raise ValueError("unreadable addressed remark")
    except HTTPError as error:
        raise RuntimeError(f"Ollama returned {error.code}: {error.read(500).decode(errors='replace')}") from error
    except (URLError, OSError) as error:
        raise RuntimeError(f"Could not reach Ollama at {URL}: {error}") from error
    except (ValueError, TypeError, KeyError) as error:
        answer = {"remarks": [], "actions": [], "error": str(error)}
    return {**answer, "ollama_metrics": metrics}
