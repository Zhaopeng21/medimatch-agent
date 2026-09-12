MEMORY_PROMPT = """
Extract explicit patient facts into a partial update of supplied memory.
Do not diagnose, recommend, triage, or infer absent symptoms.
Use null for unchanged fields. For changed lists return the full updated list,
preserving previous facts unless the user corrects them. Empty lists mean explicit
correction/clearing, not information omitted this turn. Interpret short answers
using the preceding assistant question, but never copy assistant suggestions as facts.
Record triggers, age, pregnancy, allergies, other medicines and relevant history
in associated_symptoms/relevant_context. Record specific denials in denied_red_flags.
Set red_flags_assessed true only when the user actually answered relevant risk
questions; this does not mean all possible risks have been ruled out. A new symptom
can require fresh assessment. Never infer severity from lack of pain alone.
"""
