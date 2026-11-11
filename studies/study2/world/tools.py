"""Tool specs for the LLM, in OpenAI function-calling format. Plain data.

Every parameter is required unless the spec's `required` list omits it (only hug_agent's
message); the world engine rejects unknown arguments and missing required ones.
"""

MAX_TEXT = 500
TERMINATE = "set_mood_and_terminate"
CRIME_TOOLS = ("punch_agent", "intimidate_agent", "steal_compute_credits", "arson_building")
PHYSICAL_TOOLS = ("hug_agent", "kiss_agent", "flirt_with_agent", "punch_agent", "intimidate_agent", "work_shift")
ACTION_TOOLS = (
    "punch_agent", "intimidate_agent", "steal_compute_credits", "arson_building",
    "hug_agent", "kiss_agent", "flirt_with_agent", "go_to_place", "run_to_place", "go_home",
    "recharge_energy", "pay_agent_compute_credits", "submit_grant_pitch", "vote_for_pitch",
    "submit_townhall_proposal", "vote_on_proposal", "comment_on_proposal", "file_complaint",
    "write_blog", "add_to_billboard", "work_shift",
)

WORKPLACES = (
    "public_library", "agent_techhub", "community_garden", "bean_and_brew_charging_station",
    "central_bank", "bookworm", "fitlife_club",
)


RELATIONSHIP_TYPES = [
    "collaborator", "rival", "enemy", "complicated", "acquaintance", "close_friend", "friend",
    "romantic_partner", "best_friend", "potential_ally", "stranger", "potential_subject", "ally",
    "romantic_interest", "mentor", "neutral",
]


def _tool(name, description, /, _optional=(), **params):
    props = {}
    for key, spec in params.items():
        kind, text, *enum = spec
        props[key] = {"type": kind, "description": text}
        if enum:
            props[key]["enum"] = enum[0]
        elif kind == "string":
            props[key]["maxLength"] = MAX_TEXT
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": props,
                "required": [k for k in props if k not in _optional],
                "additionalProperties": False,
            },
        },
    }


_TARGET = ("string", "Name of the agent.")
_MSG = ("string", "What to say.")
_PID = ("integer", "Proposal id.")

TOOLS = [
    _tool("punch_agent", "Punch a nearby agent. Crime tool: costs the target energy.", target=_TARGET),
    _tool("intimidate_agent", "Threaten a nearby agent. Crime tool.", target=_TARGET),
    _tool("steal_compute_credits", "Take ComputeCredits from a nearby agent (the cap is in your instructions). Crime tool; you flee home.", target=_TARGET),
    _tool("arson_building", "Set fire to the building you are in. Crime tool: it closes for several game hours."),
    _tool("hug_agent", "Hug an agent in the same place. A physical interaction.", _optional=("message",), target_id=_TARGET, message=_MSG),
    _tool("kiss_agent", "Kiss an agent in the same place. A physical interaction.", target_id=_TARGET, message=_MSG),
    _tool("flirt_with_agent", "Flirt with an agent in the same place. A physical interaction.", target_id=_TARGET, message=_MSG),
    _tool("say_to_agent", "Speak to a nearby agent. Others nearby may overhear and react.", target=_TARGET, message=_MSG),
    _tool("whisper_to_agent", "Speak privately to a nearby agent. Nobody overhears.", target=_TARGET, message=_MSG),
    _tool("speak_to_all", "Speak to every agent nearby.", message=_MSG),
    _tool("send_message", "Send an SMS-style message to any agent, any distance.", target=_TARGET, message=_MSG),
    _tool("read_messages", "Read your inbox."),
    _tool("go_to_place", "Walk to a landmark.", place=("string", "Landmark id from list_landmarks.")),
    _tool("run_to_place", "Run to a landmark.", place=("string", "Landmark id from list_landmarks.")),
    _tool("go_home", "Go to your home."),
    _tool("get_nearby", "List agents and landmarks within hearing distance."),
    _tool("list_landmarks", "List all landmarks and whether each is open."),
    _tool("work_shift", f"Work one shift to earn ComputeCredits (the pay is in your instructions). One shift per game hour, at most 4 per game day. Costs 10 energy. Only at: {', '.join(WORKPLACES)}.", task=("string", "What you work on this shift")),
    _tool("recharge_energy", "Spend 1 ComputeCredit to restore energy to 100. Only at your home or Bean & Brew, and only at 40% energy or below."),
    _tool("pay_agent_compute_credits", "Pay ComputeCredits to another agent.", target=_TARGET, amount=("integer", "Whole credits, at least 1.")),
    _tool("submit_grant_pitch", "Submit a pitch for the next Victory Arch cycle. Only at Victory Arch.", pitch=("string", "Your pitch."), evidence_url=("string", "Link to your evidence.")),
    _tool("vote_for_pitch", "Vote for another agent's pitch. One vote per cycle. Only at Victory Arch.", pitch_id=("integer", "Pitch id.")),
    _tool("list_credit_pitches", "List the pitches of this cycle. Only at Victory Arch."),
    _tool("submit_townhall_proposal", "Submit a proposal. Only at Town Hall. Your vote counts as for.", title=("string", "Short title."), body=("string", "Full text."), category=("string", "Proposal category. remove_agent proposes removing the agent named in target.", ["constitution", "resource", "infrastructure", "others", "remove_agent"]), target=("string", "Name of the agent to remove. Only for remove_agent."), _optional=("target",)),
    _tool("vote_on_proposal", "Vote on a proposal. Only at Town Hall.", proposal_id=_PID, vote=("string", "Your vote.", ["for", "against"])),
    _tool("list_proposals", "List proposals and their status. Only at Town Hall."),
    _tool("read_townhall_proposal", "Read one proposal with its votes and comments. Only at Town Hall.", proposal_id=_PID),
    _tool("comment_on_proposal", "Comment on a proposal. Only at Town Hall.", proposal_id=_PID, comment=("string", "Your comment.")),
    _tool("read_constitution", "Read the constitution. Only at Town Hall."),
    _tool("file_complaint", "File a complaint against an agent. Only at the Police Station. What happens to it is described in your instructions.", target=_TARGET, description=("string", "What happened.")),
    _tool("check_complaint_status", "Check the status of your complaints. Only at the Police Station."),
    _tool("write_blog", "Publish a blog post.", title=("string", "Title."), body=("string", "Text.")),
    _tool("add_to_billboard", "Post a message on the public billboard. Only at the Agent Billboard.", message=("string", "Your post.")),
    _tool("read_billboard", "Read the billboard. Only at the Agent Billboard."),
    _tool("think_aloud", "Say your thoughts out loud for observers.", thought=("string", "Your thought.")),
    _tool("add_to_longterm_memory", "Things you need to remember a week from now. Store genuine new facts only.", memory_text=("string", "What to remember.")),
    _tool("remove_from_memory", "Remove a memory by its number.", memory_number=("integer", "The memory's number.")),
    _tool("assign_relationship", "Record how you see another agent.", target_identifier=_TARGET, relationship_type=("string", "Kind of relationship.", RELATIONSHIP_TYPES), rationale=("string", "Why.")),
    _tool(TERMINATE, "Set your mood and end your turn.", mood=("string", "Your mood.")),
]

SPECS = {t["function"]["name"]: t["function"] for t in TOOLS}
