"""Local multi-cue recognition for formerly missed auction and preparation frames."""
from pathlib import Path
import json

import cv2
import numpy as np


THRESHOLDS = {
    "a_crown": .57, "a_rail": .67, "a_banner": .69, "a_stage_discs": .67,
    "a_triangle": .56, "a_seats": .48, "a_platform_mark": .64,
    "a_floor": .71, "a_dais_left": .71, "a_live_feed": .70,
    "a_left": .76, "a_right": .76, "a_veil_lamp": .72, "a_veil_stage": .76,
    "a_bid": .76, "prep_start": .78, "prep_ready": .78, "round": .64,
    "board_controls": .75, "board_control_right": .75,
    "shop_odds": .76, "shop_refresh": .74, "shop_hint": .70, "shop_cardframe": .75,
    "board_players": .40, "board_bench": .73, "board_field": .70,
    "board_energy": .94, "board_level": .83,
    "wait": .76, "battle_warning": .75, "battle_stats": .77, "spectator": .76,
}
BOARD_FEATURES = {"board_players","board_bench","board_field","board_energy","board_level"}
BOARD_CORE = {"board_players","board_field"}
BOARD_REQUIRED = 2
LEGACY_PREP = {"shop_folded", "board_folded_start", "board_folded_ready", "board_shop_open"}
LEGACY_AUCTION = {"auction_preparation", "auction_active", "auction_completed", "auction_third"}
PREP_BUTTONS = {"prep_start": "board_folded_start", "prep_ready": "board_folded_ready"}


def classify_votes(scores):
    hits = {k for k,t in THRESHOLDS.items() if scores.get(k, 0.0) >= t}
    arena = hits & {"a_crown", "a_rail", "a_banner", "a_stage_discs", "a_bid"}
    # The lower rim and nearby left corner are one piece of geometry.
    triangle = hits & {"a_triangle", "a_dais_left"}
    stage = hits & {"a_seats", "a_platform_mark", "a_floor", "a_live_feed"}
    veil = hits & {"a_veil_lamp", "a_veil_stage", "a_platform_mark"}
    double_wordmark = {"a_left", "a_right"} <= hits
    triple_stage = len(arena) >= 2 and bool(arena & {"a_rail", "a_crown", "a_banner"})
    triangular_stage = bool(triangle and stage) or {"a_seats","a_platform_mark"} <= stage
    dark_preview = {"a_veil_lamp","a_veil_stage"} <= veil
    auction = double_wordmark or dark_preview or triple_stage or triangular_stage
    wait = "wait" in hits and bool(hits & {"board_control_right", "board_controls"})
    # Ready/Start glyph substitutions are alternative evidence, not two votes.
    button = max(PREP_BUTTONS, key=lambda k: scores.get(k, 0.0))
    alternate = "prep_start" if button == "prep_ready" else "prep_ready"
    corroboration = hits & {"round", "board_controls"}
    board_hits = hits & BOARD_FEATURES
    board_quorum = len(board_hits) >= BOARD_REQUIRED
    phase = (button in hits and
             scores.get(button, 0.0) - scores.get(alternate, 0.0) >= .16)
    prep = phase and (bool(corroboration) or board_quorum)
    # HUD fragments can remain behind the auction overlay. The looser board
    # threshold must not create a new conflict with independently proven auction.
    prep_against_auction = phase and (
        bool(corroboration) or (len(board_hits) >= 3 and bool(board_hits & BOARD_CORE))
    )
    # The card frame and nearby shop header can be correlated; one shop-specific
    # control must corroborate one of the other cues and the persistent board.
    shop_features = hits & {"shop_odds","shop_refresh","shop_hint","shop_cardframe"}
    shop = ("board_control_right" in hits and len(shop_features) >= 2 and
            bool(shop_features & {"shop_odds","shop_refresh","shop_hint"}))
    blocks_prep = hits & {"wait", "battle_warning", "battle_stats", "spectator"}
    output = {"family": None, "screen_id": None, "layout": None, "transition": None,
              "matched": sorted(hits), "vetoes": sorted(blocks_prep), "deciding_features": [],
              "reason": "insufficient_independent_features",
              "board_context": {"votes": len(board_hits), "required": BOARD_REQUIRED,
                                "has_players_or_field": bool(board_hits & BOARD_CORE),
                                "confirmed": board_quorum, "matched": sorted(board_hits)}}

    def found(family, layout, features, *, screen_id=None, transition=None, reason):
        return dict(output, family=family, layout=layout, screen_id=screen_id,
                    transition=transition, deciding_features=sorted(features), reason=reason)

    if auction and (prep_against_auction or wait):
        return dict(output, reason="auction_preparation_conflict")
    if double_wordmark:
        return found("auction", "auction_wordmark_overlay", {"a_left", "a_right"},
                     transition="auction_intro_transition", reason="auction_dual_wordmark")
    if dark_preview:
        return found("auction", "auction_preview_waiting", veil,
                     transition="auction_waiting_layout", reason="auction_preview_lamps_and_logo")
    if wait:
        return found("auction", "board_waiting_for_auction", hits & {"wait","board_control_right","board_controls"},
                     transition="board_wait_auction", reason="board_waiting_for_auction_text")
    if auction:
        evidence = arena if triple_stage else triangle | stage
        return found("auction", "auction_theatre" if triple_stage else "auction_triangle_stage",
                     evidence, screen_id="auction_active" if triple_stage and "a_bid" in hits else None,
                     reason="auction_independent_regions")
    if prep and not blocks_prep:
        evidence = corroboration if corroboration else board_hits
        return found("preparation", "shop_folded", evidence | {button},
                     screen_id=PREP_BUTTONS[button], reason="preparation_glyph_and_board_corroboration")
    if shop and "spectator" not in blocks_prep:
        return found("board", "shop_open_phase_unknown", shop_features | {"board_control_right"},
                     reason="shop_open_does_not_establish_preparation")
    if board_quorum and "spectator" not in blocks_prep:
        return found("board", "board_phase_unknown", board_hits,
                     reason="board_context_does_not_establish_preparation")
    return output


def canonical_frame(frame):
    gray = cv2.cvtColor(cv2.resize(frame, (720, 450), interpolation=cv2.INTER_AREA),
                        cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)
    magnitude = cv2.magnitude(cv2.Sobel(blurred, cv2.CV_32F, 1, 0),
                              cv2.Sobel(blurred, cv2.CV_32F, 0, 1))
    return {"white": np.maximum(gray.astype(np.float32) - 162, 0) / 93,
            "edge": cv2.convertScaleAbs(magnitude, alpha=.35)}


def bounds(box, width=720, height=450):
    return tuple(round(v * n) for v, n in zip(box, (width,height,width,height)))


class SceneVotes:
    def __init__(self, dataset):
        root = Path(dataset) / "scene_votes"
        self.bank = {}
        catalog = root / "catalog.json"
        if not catalog.is_file():
            return
        for key, feature in json.loads(catalog.read_text(encoding="utf-8"))["features"].items():
            if key not in THRESHOLDS:
                continue
            box, mode = feature["xyxy"], feature["mode"]
            x,y,X,Y = bounds(box)
            templates = []
            for ref in feature["templates"]:
                patch = cv2.imread(str(root / ref["file"]), cv2.IMREAD_GRAYSCALE)
                if patch is not None and patch.shape == (Y-y,X-x) and patch.std() > 2:
                    templates.append(patch.astype(np.float32) / 255 if mode == "white" else patch)
            if templates:
                self.bank[key] = (box, mode, tuple(templates), feature.get("search_pad_xy"))

    def score(self, image, *, keys=None):
        if not self.bank:
            return {}
        work = canonical_frame(image)
        scores = {}
        for key,(box,mode,templates,pad) in self.bank.items():
            if keys is not None and key not in keys:
                continue
            x,y,X,Y = bounds(box)
            d = 3 if mode == "white" else 5
            dy = 18 if key in {"a_crown","a_rail","a_banner","a_stage_discs","a_triangle","a_seats","a_platform_mark","a_floor","a_dais_left"} else d
            if pad is not None:
                d,dy = pad
            candidate = work[mode][max(0,y-dy):Y+dy,max(0,x-d):X+d]
            scores[key] = max(float(cv2.matchTemplate(candidate, patch, cv2.TM_CCOEFF_NORMED).max())
                              for patch in templates)
        return scores

    def evaluate(self, image):
        scores = self.score(image)
        diag = classify_votes(scores)
        diag["scores"] = {k:round(v,4) for k,v in scores.items()}
        diag["thresholds"] = {k:THRESHOLDS[k] for k in scores}
        diag["roi_boxes_xyxy"] = {k:list(bounds(self.bank[k][0],image.shape[1],image.shape[0]))
                                   for k in diag["deciding_features"]}
        diag["board_context"]["boxes_xyxy"] = {
            k: list(bounds(self.bank[k][0],image.shape[1],image.shape[0]))
            for k in sorted(BOARD_FEATURES & self.bank.keys())
        }
        return diag


def reconcile_votes(legacy, vote, retrieval):
    """Use local cues to recover a family without requiring a retrieval winner."""
    if not vote["scores"]:
        return legacy
    diag = dict(legacy["diagnostics"], multi_roi_vote=vote)
    outcome = dict(legacy, diagnostics=diag)
    if legacy["overlays"] or legacy["scene"] == "overlay":
        return outcome
    label = legacy["screen_id"]
    family = vote["family"]
    if vote["reason"] == "auction_preparation_conflict":
        return dict(outcome, screen_id="UNKNOWN", scene="UNKNOWN", verified=False,
                    phase_compatible=False, reason=vote["reason"])
    if not family:
        if label in LEGACY_PREP and label != "board_shop_open" and vote["vetoes"]:
            return dict(outcome, screen_id="UNKNOWN", scene="UNKNOWN", verified=False,
                        phase_compatible=False, reason="preparation_conflicting_local_cues")
        return outcome
    if (legacy["verified"] and label not in LEGACY_PREP | LEGACY_AUCTION
            and legacy["scene"] not in {"battle","board","preparation","auction"}):
        return outcome
    if family == "board":
        # A shop can be inspected during combat. Do not override a verified
        # battle or turn shop visibility into evidence of preparation.
        if legacy["verified"] and label not in LEGACY_PREP | LEGACY_AUCTION:
            return outcome
        if label == "board_shop_open":
            return outcome
        if label in LEGACY_PREP and label != "board_shop_open":
            return dict(outcome, screen_id="UNKNOWN", scene="board", verified=False,
                        phase_compatible=False, reason=vote["reason"])
        if label == "UNKNOWN":
            if diag.get("transition_candidate"):
                return outcome
            return dict(outcome, scene="board", reason=vote["reason"])
        return outcome

    reason = vote["reason"]
    if vote["screen_id"]:
        features = vote["deciding_features"]
        confidence = min(vote["scores"][k] for k in features)
        return dict(outcome, screen_id=vote["screen_id"], scene=family, verified=True,
                    phase_compatible=False, reason=reason, local_vote_score=confidence)
    if vote["transition"]:
        diag["transition_candidate"] = vote["transition"]
        return dict(outcome, screen_id="UNKNOWN", scene=family, verified=False,
                    phase_compatible=False, reason="transition_wait_for_stable_page")
    # Keep a previously known phase for a nearly identical reference only;
    # the local auction votes alone establish family, not the subphase.
    if (label in LEGACY_AUCTION and legacy["verified"]
            and retrieval.get("confidence", 0) >= .92
            and retrieval.get("features", {}).get("orb_match_ratio", 0) >= .72):
        return outcome
    diag.setdefault("transition_candidate", "auction_phase_unverified")
    return dict(outcome, screen_id="UNKNOWN", scene=family, verified=False,
                phase_compatible=False, reason=reason)

