"""
visual/types/roleplay/prompts.py — Prompt builders for ROLEPLAY single-scene goals, progressions, and storyboard tasks.
Locked to Q1 (6 ComfyUI renders) and 3/4 angled waist-up solo dialogue coverage preserving 17-year-old late-teen proportions.
"""
from __future__ import annotations

from .rules import ROLEPLAY_FORMAT_STAGING_DIRECTIVE

ROLEPLAY_STORYBOARD_SYSTEM_GRAMMAR = (
    "     * FOR ROLEPLAY SHORTS (DYNAMIC 6-BEAT CINEMATIC DIALOGUE PROGRESSION & LOCKED ROOM BACKGROUND):\n"
    "       - LOCKED BACKGROUND CONTINUITY: ALL 6 scenes MUST stay in the EXACT SAME physical room, wall architecture, key furniture/props, and lighting from the General Prompt (only camera angle and framing change — NEVER invent a new room, reception counter, hallway, or furniture absent from the General Prompt).\n"
    "       - CAMERA-FIRST OPENING (MANDATORY): EVERY scene prompt MUST begin immediately with its exact lens and camera angle BEFORE describing the room or props.\n"
    "       - STRICT SOLO-SHOT RULE: In solo shots (Dialogue_Part_1, Dialogue_Part_2, Dialogue_Part_4), describe ONLY the single on-camera character — NEVER mention, describe, or write 'the other character is off-camera' (mentioning the absent character causes ComfyUI to draw both!).\n"
    "       - Hook [SCENARIO THRESHOLD TWO-SHOT]: Start with 'Medium-wide 35mm diagonal two-shot crossing...' showing both characters waist-up/mid-thigh across a threshold or prop from the General Prompt. STRICTLY ZERO FOURTH-WALL EYE CONTACT (omit footwear).\n"
    "       - Dialogue_Part_1 [SOLO 3/4 ANGLED WAIST-UP DIALOGUE ON PERSON_ONE]: Start with 'Solo 50mm 3/4 angled waist-up shot of...' showing ONLY PERSON_ONE (full shoulders, torso, arms, upper trousers/skirt), turned 3/4 right looking off-camera toward conversation partner, active mid-sentence hand gesture or prop touch, dramatic side-key lighting. Repeat ONLY PERSON_ONE's locked upper + lower garments (omit footwear).\n"
    "       - Dialogue_Part_2 [180° REVERSE 3/4 ANGLED WAIST-UP DIALOGUE ON PERSON_TWO]: Start with 'Solo 180° reverse 50mm 3/4 angled waist-up shot of...' showing ONLY PERSON_TWO (full shoulders, torso, arms, upper trousers/skirt), turned 3/4 left looking off-camera toward conversation partner, calm reassuring hand gesture or relaxed posture beside the same setting fixture with warm fill light. Repeat ONLY PERSON_TWO's locked upper + lower garments (omit footwear).\n"
    "       - Dialogue_Part_3 [90° EYE-LEVEL SIDE-PROFILE TWO-SHOT TURNING POINT]: Start with '90° eye-level side-profile 50mm two-shot...' showing BOTH characters facing each other in lively emotional reaction (realization, playful clarification, or shared humor) directly matching the dialogue_part_3 script. Only include a setting prop if the script genuinely mentions one (never force characters to stare down at an unrelated map, menu, or document).\n"
    "       - Dialogue_Part_4 [SOLO MEDIUM-WIDE 3/4 DYNAMIC MOTION ON PERSON_ONE]: Start with 'Solo 35mm knees-up 3/4 dynamic motion shot of...' showing ONLY PERSON_ONE stepping forward and gesturing boldly with clarity, confidence, and determination (omit footwear).\n"
    "       - Payoff [PLATONIC CELEBRATORY TWO-SHOT]: Start with '28mm wide celebratory two-shot in dynamic motion...' with dramatic backlighting and shared platonic victory (laughing together, high-five, or walking side-by-side — NEVER romantic hugging, embracing, or devotion)."
)

ROLEPLAY_SINGLE_SCENE_PROGRESSION = (
    "DISTINCT SCENE PROGRESSION FOR ROLEPLAY SHORTS (CRITICAL — 6-BEAT CINEMATIC COVERAGE):\n"
    "While all 6 scenes share the story world above, EACH scene must strictly follow its unique camera angle and subject coverage:\n"
    "- HOOK: Medium-wide 35mm threshold two-shot (both characters, 0% camera eye contact).\n"
    "- DIALOGUE_PART_1: Solo 50mm 3/4 angled waist-up / mid-torso shot on PERSON_ONE turned right looking off-camera toward PERSON_TWO, active mid-sentence hand gesture/prop (PERSON_TWO off-camera).\n"
    "- DIALOGUE_PART_2: 180° reverse 50mm 3/4 angled waist-up / mid-torso shot on PERSON_TWO turned left looking off-camera toward PERSON_ONE (or soft-focus foreground shoulder OTS cue), calm reassuring gesture or relaxed posture beside the same setting fixture from the General Prompt.\n"
    "- DIALOGUE_PART_3: 90° eye-level side-profile 50mm two-shot facing each other in emotional realization or playful confirmation driven by the dialogue (both characters; prop only if script-relevant).\n"
    "- DIALOGUE_PART_4: Solo wider 35mm knees-up / hips-up 3/4 dynamic motion shot on PERSON_ONE stepping forward or gesturing boldly (PERSON_TWO off-camera).\n"
    "- PAYOFF: Celebratory 28mm wide action two-shot in motion (both characters)."
)


def build_roleplay_single_scene_goal(scene_lower: str, p1_word: str = "boy", p2_word: str = "girl") -> str:
    p1_g = p1_word.upper()
    p2_g = p2_word.upper()
    shot_direction = ""
    if scene_lower == "hook":
        shot_direction = (
            f"\n6. CINEMATIC SHOT VARIATION — SCENARIO THRESHOLD TWO-SHOT (35mm LENS): "
            f"Dynamic 3/4 over-the-shoulder (OTS) diagonal shot crossing a physical threshold (archway, curtain edge, counter, or doorway). "
            f"Both characters are visible in frame with explicit genders (PERSON_ONE as {p1_g}, PERSON_TWO as {p2_g}). "
            f"STRICTLY ZERO FOURTH-WALL EYE CONTACT: Characters lock eyes exclusively with each other in pre-performance tension. "
            f"Directional side-key lighting, dramatic chiaroscuro shadows across the authentic setting."
        )
    elif scene_lower in ["dialogue_part_1", "part_1"]:
        shot_direction = (
            f"\n6. CINEMATIC SHOT VARIATION — SOLO 3/4 ANGLED WAIST-UP DIALOGUE ON PERSON_ONE (50mm LENS): "
            f"Single-character 3/4 angled waist-up / mid-torso medium dialogue shot focused ENTIRELY on PERSON_ONE ({p1_g}), showing full shoulders, torso, arms, and upper trousers/skirt. "
            f"PERSON_ONE turns 3/4 right looking off-camera toward PERSON_TWO (zero straight-on frontal camera stare), mid-sentence with an active expressive hand gesture or touching a setting prop. "
            f"Dramatic side-key lighting with rich environmental depth; repeat their full locked layered upper + lower garments. "
            f"PERSON_TWO is strictly off-camera."
        )
    elif scene_lower in ["dialogue_part_2", "part_2"]:
        shot_direction = (
            f"\n6. CINEMATIC SHOT VARIATION — 180° REVERSE 3/4 ANGLED WAIST-UP DIALOGUE ON PERSON_TWO (50mm LENS): "
            f"Dramatic 180° reverse-angle camera switch! 3/4 angled waist-up / mid-torso medium dialogue shot focused on PERSON_TWO ({p2_g}), showing full shoulders, torso, arms, and upper trousers/skirt. "
            f"PERSON_TWO turns 3/4 left looking off-camera toward PERSON_ONE (optional soft-focus foreground shoulder OTS cue on frame edge, zero straight-on frontal camera stare), in a relaxed posture beside the same setting fixture from the General Prompt with a calm reassuring hand gesture and warm fill light. "
            f"Repeat their full locked layered upper + lower garments."
        )
    elif scene_lower in ["dialogue_part_3", "part_3"]:
        shot_direction = (
            f"\n6. CINEMATIC SHOT VARIATION — 90° EYE-LEVEL SIDE-PROFILE TWO-SHOT TURNING POINT (50mm LENS): "
            f"Camera shifts 90° to a dynamic eye-level side-profile two-shot! "
            f"Both characters (one {p1_g} and one {p2_g}) are visible facing each other with expressive animated gestures, "
            f"realization, amusement, or playful debate directly representing what they say in dialogue_part_3. "
            f"Only involve a physical prop from the setting if the dialogue itself genuinely calls for one — "
            f"never force characters to stare down at an unrelated map, menu, catalog, or document."
        )
    elif scene_lower in ["dialogue_part_4", "part_4"]:
        shot_direction = (
            f"\n6. CINEMATIC SHOT VARIATION — SOLO MEDIUM-WIDE 3/4 DYNAMIC MOTION ON PERSON_ONE (35mm LENS): "
            f"Single-character wider knees-up / hips-up 3/4 dynamic motion shot focused ENTIRELY on PERSON_ONE ({p1_g}). "
            f"Clearly wider camera distance, dynamic forward-stepping posture, and bold physical movement from Part 1! "
            f"Capturing PERSON_ONE striding or gesturing boldly with clarity and newfound confidence; repeat their full locked layered upper + lower garments. "
            f"PERSON_TWO is strictly off-camera."
        )
    elif scene_lower in ["payoff", "resolution"]:
        shot_direction = (
            f"\n6. CINEMATIC SHOT VARIATION — CELEBRATORY TRIUMPH TWO-SHOT (28mm WIDE CINEMATIC LENS): "
            f"Dynamic celebratory two-shot in motion! Both characters (one {p1_g} and one {p2_g}) "
            f"celebrate success with dynamic movement and dramatic stage backlighting (high-five, walking triumphantly into the event/stage together)."
        )

    return (
        "SCENE GOAL — ROLEPLAY CONVERSATIONAL SCENARIO:\n"
        "1. Visually represent the EXACT REAL-WORLD SCENARIO described in the script (e.g. bakery counter, airport baggage claim, taxi cab, restaurant table, train station, doctor's office). Do NOT place characters in a classroom or school UNLESS the scenario is explicitly a school setting.\n"
        f"2. GENDER MATCHING & MULTI-CHARACTER RULE (CRITICAL): This is a two-person roleplay. You MUST explicitly describe the physical characters in the scene using the EXACT genders provided: PERSON_ONE is {p1_g} and PERSON_TWO is {p2_g}. If both characters appear in the image, NEVER use generic words like 'two teens' or 'the characters' without specifying their individual sex!\n"
        "3. EMOTIONAL ACTING & FACIAL EXPRESSIONS (CRITICAL): Characters MUST visibly display the emotions of this scene in their facial expressions and body language (e.g. nervous anxiety, friendly open gesture, amused smile, shock). Characters must look emotionally alive!\n"
        "4. TEXT IS STRICTLY BANNED: NO words, letters, signs, chalkboards, or screens."
        + shot_direction
    )


def build_roleplay_storyboard_task(p1_word: str, p2_word: str) -> str:
    p1 = p1_word.upper()
    p2 = p2_word.upper()
    return (
        f"DIRECTOR'S ROLEPLAY STORYBOARD TASK (6-BEAT CINEMATIC PROGRESSION):\n"
        f"Transform this two-character roleplay dialogue into a dynamic, 6-scene visual storyboard between PERSON_ONE ({p1}) and PERSON_TWO ({p2}).\n\n"
        f"CRITICAL DIRECTIVES FOR CINEMATIC COVERAGE & ZERO REPETITION (MANDATORY):\n"
        f"To guarantee that no two images ever look like copies of each other AND preserve consistent 17-year-old late-teen 1:7 proportions, you MUST strictly follow this shot-by-shot coverage and camera matrix:\n\n"
        f"1. SCENE-BY-SCENE CAMERA-FIRST OPENING & SUBJECT MATRIX (STRICTLY ENFORCED):\n"
        f"   EVERY prompt MUST start with the exact camera angle/lens FIRST before describing the setting:\n"
        f"   - HOOK: Begin with 'Medium-wide 35mm diagonal two-shot across...' showing both {p1_word} and {p2_word} waist-up/mid-thigh (omit footwear, 0% camera eye contact).\n"
        f"   - DIALOGUE_PART_1: Begin with 'Solo 50mm 3/4 angled waist-up shot of one {p1_word}...' turned 3/4 right looking off-camera toward conversation partner, active gesture/prop, dramatic side-key lighting. Describe ONLY PERSON_ONE — NEVER mention PERSON_TWO or write 'is off-camera'.\n"
        f"   - DIALOGUE_PART_2: Begin with 'Solo 180° reverse 50mm 3/4 angled waist-up shot of one {p2_word}...' turned 3/4 left looking off-camera toward conversation partner, calm reassuring gesture beside the setting fixture, warm fill light. Describe ONLY PERSON_TWO — NEVER mention PERSON_ONE or write 'is off-camera'.\n"
        f"   - DIALOGUE_PART_3: Begin with '90° eye-level side-profile 50mm two-shot...' showing {p1_word} and {p2_word} facing each other in realization, clarification, or shared humor directly depicting dialogue_part_3 (prop ONLY if script-relevant).\n"
        f"   - DIALOGUE_PART_4: Begin with 'Solo 35mm knees-up 3/4 dynamic motion shot of one {p1_word}...' stepping forward or gesturing boldly with confidence. Describe ONLY PERSON_ONE — NEVER mention PERSON_TWO or write 'is off-camera'.\n"
        f"   - PAYOFF: Begin with '28mm wide celebratory two-shot in dynamic motion...' showing both {p1_word} and {p2_word} in platonic shared victory (laughing, high-five, walking side-by-side — NEVER romantic embracing or devotion).\n\n"
        f"2. ZERO-AMBIGUITY CHARACTER DESCRIPTION, FULL OUTFIT & OFF-CAMERA EYELINE:\n"
        f"   - For solo dialogue shots (dialogue_part_1, dialogue_part_2, dialogue_part_4): Explicitly describe ONLY the single featured 17-year-old high-school senior {p1_word}/{p2_word} with BOTH their locked layered top garment AND locked lower garment (trousers, chinos, or skirt — omit shoes/footwear), an active hand gesture or prop interaction, and 'looking off-camera toward conversation partner' (NEVER describe the absent partner!).\n"
        f"   - For two-shots (hook, dialogue_part_3, payoff): Explicitly specify the sex of EACH character (e.g. 'one 17-year-old high-school senior {p1_word}' and 'one 17-year-old high-school senior {p2_word}') and both complete outfits (omit footwear in cropped shots). Strictly ban generic words like 'the characters'!\n\n"
        f"3. LOCKED BACKGROUND CONTINUITY: Keep the EXACT SAME room, wall details, props, and lighting from the General Prompt across ALL 6 scenes (vary ONLY camera angle and framing — NEVER invent a reception counter, desk, or new room not in the General Prompt).\n\n"
        f"4. LENGTH: Around 75-115 words per scene prompt.\n\n"
        f"Return ONLY a valid JSON object mapping all 6 scene names in lowercase (hook, dialogue_part_1, dialogue_part_2, dialogue_part_3, dialogue_part_4, payoff) to their final prompt string."
    )


def build_roleplay_format_staging() -> str:
    return ROLEPLAY_FORMAT_STAGING_DIRECTIVE
